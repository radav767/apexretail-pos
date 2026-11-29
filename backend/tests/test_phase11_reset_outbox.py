"""Dedicated-session synthetic worker/lease tests, no real SMTP provider calls."""
import asyncio,hashlib,json,os,unittest
from datetime import datetime,timedelta,timezone
from dataclasses import replace
from unittest.mock import patch
from cryptography.fernet import Fernet
from sqlalchemy import select,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.models import BusinessEmailOutbox,PasswordResetGrant,AuditEvent,User
from app.auth.security import hash_session_token
from app.communications.smtp_transport import SMTPConfig,Outcome,render
from app.communications.reset_outbox import claim_one,start_submission,submit_claim,finish_submission,recover_stale_claims,ClaimConflict
import test_phase11_user_sessions as fixtures
UTC=timezone.utc

class RecordingTransport:
    def __init__(self,config,state='submitted'):self.config=config;self.state=state;self.messages=[]
    def submit(self,envelope,*,provider_delivery_authorized):
        assert provider_delivery_authorized is True
        identity,raw=render(self.config,envelope);self.messages.append(raw)
        reason={'submitted':'smtp_submission_accepted','deferred':'smtp_explicit_temporary_rejection','uncertain':'smtp_connection_outcome_unknown','rejected':'smtp_explicit_permanent_rejection'}[self.state]
        return Outcome(self.state,reason,identity,hashlib.sha256(raw).hexdigest(),{'submitted':250,'deferred':451,'uncertain':None,'rejected':554}[self.state])

class ResetOutboxTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.UserSessionTests.cleanup
    async def asyncSetUp(self):
        key=Fernet.generate_key();self.box=Fernet(key)
        self.mode=patch.dict(os.environ,{'BUSINESS_EMAIL_MODE':'smtp','BUSINESS_EMAIL_KEY':key.decode(),
            'BUSINESS_EMAIL_SMTP_HOST':'smtp.example.invalid','BUSINESS_EMAIL_SMTP_PORT':'465',
            'BUSINESS_EMAIL_SMTP_USERNAME':'fixture-user','BUSINESS_EMAIL_SMTP_PASSWORD':'fixture-password',
            'BUSINESS_EMAIL_SENDER':'sender@example.invalid'})
        self.mode.start();get_settings.cache_clear();self.addCleanup(lambda:(self.mode.stop(),get_settings.cache_clear()))
        await fixtures.UserSessionTests.asyncSetUp(self)
        self.company_key=self.company.id
        self.config=SMTPConfig('smtp.example.invalid',465,'implicit_tls','sender@example.invalid','fixture-user','fixture-password')
        self.origin='https://backoffice.apexpos.cloud';self.transport=RecordingTransport(self.config)
    async def enqueue(self):
        response=await self.client.post('/api/auth/forgot-password',json={'email':self.user.email});self.assertEqual(response.status_code,202)
        return (await self.db.execute(select(BusinessEmailOutbox).where(BusinessEmailOutbox.user_id==self.user.id,BusinessEmailOutbox.status=='queued').order_by(BusinessEmailOutbox.created_at.desc()))).scalars().first()
    async def claim(self,db=None,**kw):return await claim_one(db or self.db,config=self.config,box=self.box,origin=self.origin,company_id=self.company_key,**kw)
    async def submit(self,claim,db=None,**kw):return await submit_claim(db or self.db,claim,transport=self.transport,box=self.box,origin=self.origin,provider_delivery_authorized=True,**kw)
    async def row(self,identity):return await self.db.get(BusinessEmailOutbox,identity,populate_existing=True)
    async def test_original_submission_once_local_ack_recovery_and_redacted_audit(self):
        row=await self.enqueue();claim=await self.claim();self.assertEqual(claim.job_id,row.id)
        self.assertEqual(await self.submit(claim),'submitted');row=await self.row(row.id)
        self.assertEqual(row.ciphertext,b'');self.assertEqual(row.attempt_count,1);self.assertIsNotNone(row.submitted_at)
        self.assertEqual(hashlib.sha256(self.transport.messages[0]).hexdigest(),row.payload_sha256)
        outcome=Outcome('submitted','smtp_submission_accepted',row.message_id,row.payload_sha256,250)
        self.assertEqual(await finish_submission(self.db,claim,outcome),'submitted');self.assertEqual(len(self.transport.messages),1)
        self.assertIsNone(await self.claim())
        events=(await self.db.execute(select(AuditEvent).where(AuditEvent.company_id==self.company.id,AuditEvent.action=='business_email_attempt'))).scalars().all()
        data=json.dumps([e.details for e in events]);self.assertNotIn(self.user.email,data);self.assertNotIn('reset_url',data)
    async def test_actual_loopback_tls_submission_and_received_reset_revokes_old_token(self):
        import re
        from email import policy
        from email.parser import BytesParser
        from app.auth.security import create_access_token
        from app.communications.smtp_transport import SMTPTransport
        from test_phase11_smtp_tls import LoopbackSMTPTests
        fixture=LoopbackSMTPTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        old=create_access_token(str(self.user.id),self.user.email)
        await self.enqueue();claim=await self.claim()
        transport=SMTPTransport(replace(self.config,host='127.0.0.1',port=fixture.server.server_address[1]))
        with patch('app.communications.smtp_transport.ssl.create_default_context',fixture.context_factory):
            self.assertEqual(await submit_claim(self.db,claim,transport=transport,box=self.box,origin=self.origin,provider_delivery_authorized=True),'submitted')
        message=BytesParser(policy=policy.default).parsebytes(fixture.server.messages[0])
        token=re.search(r'#reset=([A-Za-z0-9_-]+)',message.get_content()).group(1)
        response=await self.client.post('/api/auth/reset-password',json={'token':token,'password':'new-synthetic-password','confirm_password':'new-synthetic-password'})
        self.assertEqual(response.status_code,200)
        again=await self.client.post('/api/auth/reset-password',json={'token':token,'password':'new-synthetic-password','confirm_password':'new-synthetic-password'})
        self.assertEqual(again.status_code,400)
        self.assertEqual((await self.client.get('/api/fiscal/'+str(self.company_key)+'/configuration',headers={'Authorization':'Bearer '+old})).status_code,401)
    async def test_authorization_required_before_sending_boundary(self):
        row=await self.enqueue();claim=await self.claim()
        with self.assertRaises(PermissionError):await submit_claim(self.db,claim,transport=self.transport,box=self.box,origin=self.origin)
        self.assertEqual((await self.row(row.id)).status,'claimed');self.assertEqual(self.transport.messages,[])
    async def test_revoked_claim_cancels_without_network(self):
        row=await self.enqueue();claim=await self.claim();self.user.session_version+=1;await self.db.commit()
        self.assertEqual(await self.submit(claim),'not_submitted');self.assertEqual((await self.row(row.id)).status,'cancelled');self.assertEqual(self.transport.messages,[])
    async def test_expired_and_consumed_grants_never_submit(self):
        for changed in ['expired','consumed']:
            row=await self.enqueue();value=json.loads(self.box.decrypt(row.ciphertext));token=value['reset_url'].split('#reset=')[1]
            grant=await self.db.get(PasswordResetGrant,hash_session_token(token))
            if changed=='expired':grant.expires_at=datetime.now(UTC)-timedelta(seconds=1)
            else:grant.consumed_at=datetime.now(UTC)
            await self.db.commit();self.assertIsNone(await self.claim());self.assertEqual((await self.row(row.id)).status,'cancelled')
        self.assertEqual(self.transport.messages,[])
    async def test_uncertain_is_not_automatically_requeued(self):
        row=await self.enqueue();self.transport.state='uncertain';claim=await self.claim()
        self.assertEqual(await self.submit(claim),'uncertain');self.assertIsNone(await self.claim())
        self.assertEqual(len(self.transport.messages),1);self.assertEqual((await self.row(row.id)).status,'uncertain')
    async def test_sink_job_never_promoted_by_smtp_configuration(self):
        with patch.dict(os.environ,{'BUSINESS_EMAIL_MODE':'sink'}):
            get_settings.cache_clear();row=await self.enqueue()
        get_settings.cache_clear()
        self.assertEqual(row.delivery_channel,'test_sink');self.assertIsNone(await self.claim());self.assertEqual(self.transport.messages,[])
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text("UPDATE business_email_outbox SET delivery_channel='smtp' WHERE id=:id"),{'id':row.id})
    async def test_smtp_job_not_captured_by_test_sink(self):
        from tempfile import TemporaryDirectory
        from app.auth.recovery import drain_sink
        row=await self.enqueue();identity=row.id
        with TemporaryDirectory(prefix='apex-phase11-smtp-isolation-') as directory,patch.dict(os.environ,{'BUSINESS_EMAIL_MODE':'sink'}):
            get_settings.cache_clear();self.assertEqual(await drain_sink(self.db,directory),[])
        get_settings.cache_clear();self.assertEqual((await self.row(identity)).delivery_channel,'smtp');self.assertEqual((await self.row(identity)).status,'queued')
    async def test_retry_budget_is_bounded_without_changing_original_bytes(self):
        row=await self.enqueue();identity=row.id;self.transport.state='deferred'
        for _ in range(3):
            claim=await self.claim();self.assertIsNotNone(claim);self.assertEqual(await self.submit(claim),'deferred')
            row=await self.row(identity);row.next_attempt_at=datetime.now(UTC)-timedelta(seconds=1);await self.db.commit()
        self.assertIsNone(await self.claim());self.assertEqual((await self.row(identity)).last_outcome,'retry_limit')
        self.assertEqual(len(self.transport.messages),3);self.assertEqual(len(set(self.transport.messages)),1)
    async def test_explicit_deferral_retries_exact_original_bytes(self):
        row=await self.enqueue();self.transport.state='deferred';first=await self.claim();self.assertEqual(await self.submit(first),'deferred')
        self.assertIsNone(await self.claim());row=await self.row(row.id);row.next_attempt_at=datetime.now(UTC)-timedelta(seconds=1);await self.db.commit()
        second=await self.claim();self.assertNotEqual(first.attempt_token,second.attempt_token);self.transport.state='submitted'
        self.assertEqual(await self.submit(second),'submitted');self.assertEqual(self.transport.messages[0],self.transport.messages[1])
    async def test_claim_expiry_reclaims_before_send_but_crashed_sending_is_uncertain(self):
        company=self.company.id;row=await self.enqueue();old=await self.claim();row=await self.row(row.id);row.lease_expires_at=datetime.now(UTC)-timedelta(seconds=1);await self.db.commit()
        self.assertEqual(await recover_stale_claims(self.db,company_id=company),1);new=await self.claim()
        with self.assertRaises(ClaimConflict):await start_submission(self.db,old,config=self.config,box=self.box,origin=self.origin)
        await start_submission(self.db,new,config=self.config,box=self.box,origin=self.origin)
        row=await self.row(new.job_id);row.lease_expires_at=datetime.now(UTC)-timedelta(seconds=1);await self.db.commit()
        self.assertEqual(await recover_stale_claims(self.db,company_id=company),1);self.assertIsNone(await self.claim());self.assertEqual(self.transport.messages,[])
    async def test_targeted_stale_recovery_never_touches_another_job(self):
        await self.enqueue();one=await self.claim();await self.enqueue();two=await self.claim()
        for claim in [one,two]:
            row=await self.row(claim.job_id);row.lease_expires_at=datetime.now(UTC)-timedelta(seconds=1)
        await self.db.commit();self.assertEqual(await recover_stale_claims(self.db,job_id=one.job_id),1)
        self.assertEqual((await self.row(one.job_id)).status,'deferred');self.assertEqual((await self.row(two.job_id)).status,'claimed')
    async def test_lost_local_result_after_submission_is_not_retried(self):
        await self.enqueue();claim=await self.claim()
        async def lost_result(*args,**kwargs):raise ConnectionError('synthetic lost local acknowledgment')
        with patch('app.communications.reset_outbox.finish_submission',lost_result),self.assertRaises(ConnectionError):await self.submit(claim)
        self.assertEqual(len(self.transport.messages),1);row=await self.row(claim.job_id);self.assertEqual(row.status,'sending')
        row.lease_expires_at=datetime.now(UTC)-timedelta(seconds=1);await self.db.commit()
        await recover_stale_claims(self.db,job_id=claim.job_id);self.assertEqual((await self.row(claim.job_id)).status,'uncertain');self.assertIsNone(await self.claim());self.assertEqual(len(self.transport.messages),1)
    async def test_changed_sender_requires_review_without_rewriting_original(self):
        row=await self.enqueue();claim=await self.claim();before=(await self.row(row.id)).payload_sha256
        other=replace(self.config,sender='other@example.invalid')
        self.assertIsNone(await start_submission(self.db,claim,config=other,box=self.box,origin=self.origin))
        row=await self.row(row.id);self.assertEqual(row.status,'blocked');self.assertEqual(row.payload_sha256,before);self.assertEqual(self.transport.messages,[])
    async def test_unreadable_ciphertext_retained_for_review(self):
        row=await self.enqueue();row.ciphertext=b'synthetic-invalid-ciphertext';await self.db.commit()
        self.assertIsNone(await self.claim());row=await self.row(row.id);self.assertEqual(row.status,'blocked');self.assertEqual(row.ciphertext,b'synthetic-invalid-ciphertext')
    async def test_database_rejects_original_identity_hash_and_sender_rewrites(self):
        row=await self.enqueue();job=row.id;await self.claim()
        for field,value in [('payload_sha256','x'*64),('message_id','changed'),('sender_snapshot','other@example.invalid')]:
            with self.subTest(field=field),self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text('UPDATE business_email_outbox SET '+field+'=:value WHERE id=:id'),{'value':value,'id':job})
    async def test_bad_outcome_identity_rejected_no_submission_overwrite(self):
        row=await self.enqueue();claim=await self.claim();await start_submission(self.db,claim,config=self.config,box=self.box,origin=self.origin)
        row=await self.row(row.id)
        with self.assertRaises(ClaimConflict):await finish_submission(self.db,claim,Outcome('submitted','smtp_submission_accepted',row.message_id,'f'*64,250))
        row=await self.row(claim.job_id);self.assertEqual(row.status,'sending');self.assertIsNone(row.submitted_at)
    async def test_acknowledged_submission_is_terminal_in_database(self):
        await self.enqueue();claim=await self.claim();self.assertEqual(await self.submit(claim),'submitted')
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text("UPDATE business_email_outbox SET status='deferred' WHERE id=:id"),{'id':claim.job_id})
    async def test_separate_worker_connections_claim_and_submit_only_once(self):
        row=await self.enqueue();job=row.id;company=self.company.id
        await self.db.commit();await self.transaction.commit()
        async with AsyncSession(self.engine,expire_on_commit=False) as a,AsyncSession(self.engine,expire_on_commit=False) as b:
            one,two=await asyncio.gather(claim_one(a,config=self.config,box=self.box,origin=self.origin,company_id=company),claim_one(b,config=self.config,box=self.box,origin=self.origin,company_id=company))
            claims=[c for c in [one,two] if c];self.assertEqual(len(claims),1);self.assertEqual(claims[0].job_id,job)
            result=await asyncio.gather(submit_claim(a,claims[0],transport=self.transport,box=self.box,origin=self.origin,provider_delivery_authorized=True),submit_claim(b,claims[0],transport=self.transport,box=self.box,origin=self.origin,provider_delivery_authorized=True),return_exceptions=True)
            self.assertEqual(sum(v=='submitted' for v in result),1);self.assertEqual(sum(isinstance(v,ClaimConflict) for v in result),1);self.assertEqual(len(self.transport.messages),1)
    async def test_concurrent_revocation_serializes_before_sending_boundary(self):
        await self.enqueue();claim=await self.claim();identity=self.user.id
        await self.db.commit();await self.transaction.commit()
        async with AsyncSession(self.engine,expire_on_commit=False) as revoker,AsyncSession(self.engine,expire_on_commit=False) as worker:
            current=(await revoker.execute(select(User).where(User.id==identity).with_for_update())).scalar_one()
            current.session_version+=1;await revoker.flush()
            pid=(await worker.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            pending=asyncio.create_task(start_submission(worker,claim,config=self.config,box=self.box,origin=self.origin))
            try:
                for _ in range(200):
                    self.assertFalse(pending.done(),'Sending boundary must wait for the in-progress revocation')
                    waiting=(await revoker.execute(text('SELECT wait_event_type FROM pg_stat_activity WHERE pid=:pid'),{'pid':pid})).scalar_one()
                    if waiting=='Lock':break
                    await asyncio.sleep(.01)
                else:self.fail('Worker never reached the revocation lock')
                await revoker.commit();self.assertIsNone(await pending)
            finally:
                if not pending.done():pending.cancel();await asyncio.gather(pending,return_exceptions=True)
            self.assertEqual((await worker.get(BusinessEmailOutbox,claim.job_id,populate_existing=True)).status,'cancelled');self.assertEqual(self.transport.messages,[])

if __name__=='__main__':unittest.main()
