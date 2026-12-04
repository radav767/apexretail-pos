"""New consent/source SMTP queue API and separate worker transactions; synthetic only."""
import asyncio,hashlib,json,unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from uuid import UUID,uuid4
from unittest.mock import patch
import httpx
from fastapi import FastAPI,Depends,HTTPException
from pydantic import SecretStr
from cryptography.fernet import Fernet
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User,BusinessSession,WorkflowRecord,WorkflowCommand,CompanySubscription,BusinessEmailOutbox
from app.models.document_mail import DocumentMailConsent as Consent,DocumentMailJob as Job,DocumentMailEvent as Event
from app.db.session import get_db
from app.auth.dependencies import get_auth_actor,AuthActor
from app.auth.security import create_access_token,create_employee_access_token
from app.communications import document_router
from app.communications.document_schema import MailEnqueueInput
from app.communications.document_outbox import DocumentMailService,ClaimConflict,claim_one,start_submission,finish_submission,recover_stale_claims,submit_claim
from app.communications.document_transport import SMTPDocumentTransport,render_document
from app.communications.smtp_transport import Outcome
import test_phase11_procurement as fixtures
UTC=timezone.utc

class RecordingSMTP(SMTPDocumentTransport):
    def __init__(self,config,state='submitted'):super().__init__(config);self.state=state;self.messages=[]
    def submit(self,envelope,*,provider_delivery_authorized=False):
        assert provider_delivery_authorized is True
        identity,raw=render_document(self.config,envelope);self.messages.append(raw)
        return Outcome(self.state,{'submitted':'smtp_submission_accepted','deferred':'smtp_explicit_temporary_rejection','uncertain':'smtp_connection_outcome_unknown','rejected':'smtp_explicit_permanent_rejection'}[self.state],identity,hashlib.sha256(raw).hexdigest(),{'submitted':250,'deferred':451,'uncertain':None,'rejected':554}[self.state])

class DocumentMailTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.sid=uuid4();self.mail_session=BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(UTC)+timedelta(hours=1));self.db.add(self.mail_session);await self.db.commit()
        key=Fernet.generate_key();self.box=Fernet(key)
        self.mail_settings=SimpleNamespace(document_email_mode='smtp',business_email_mode='smtp',business_email_key=SecretStr(key.decode()),business_email_smtp_host='smtp.example.invalid',business_email_smtp_port=465,business_email_smtp_security='implicit_tls',business_email_sender='sender@example.invalid',business_email_smtp_username=SecretStr('fixture-user'),business_email_smtp_password=SecretStr('fixture-password'))
        from app.communications.document_settings import configured
        self.config,_=configured(self.mail_settings);self.transport=RecordingSMTP(self.config)
        self.token=create_access_token(str(self.u),'synthetic@example.invalid',session_version=self.user.session_version,session_id=str(self.sid))
        app=FastAPI();app.include_router(document_router.router,prefix='/api')
        async def override_db():yield self.db
        async def override_service(db=Depends(get_db),actor=Depends(get_auth_actor)):return DocumentMailService(db,actor,settings=self.mail_settings)
        app.dependency_overrides[get_db]=override_db;app.dependency_overrides[document_router.service]=override_service
        self.mail=httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),base_url='https://mail-fixture.invalid',headers={'Authorization':'Bearer '+self.token});self.addAsyncCleanup(self.mail.aclose)
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic original private copy'},{'kind':'items'},{'kind':'totals'}]});self.document=await self.post('/documents',{'template_id':template['id'],'source_kind':'sale','source_id':str(self.sale.id)});self.output=await self.post('/outputs',{'document_id':self.document['id'],'format':'pdf'})
        self.output_id=UUID(self.output['id']);self.pdf=(await self.client.get(f"/api/inventory/workflows/outputs/{self.c}/{self.output_id}/download")).content
        await self.db.commit();await self.transaction.commit()  # Real deferred SQL/proof validation, not savepoint-only fixtures.
    async def request(self,path,body,status=200,headers=None):
        r=await self.mail.post('/api/inventory/workflows/document-mail'+path,json={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'document-email-v1',**body},headers=headers);self.assertEqual(r.status_code,status,r.text[:500]);return r
    async def consent(self):
        return (await self.request('/consents',{'branch_id':str(self.b),'recipient':'Synthetic.Recipient@example.com','purpose':'document_copy','confirmed':True})).json()
    def body(self,consent,**kw):return {'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'document-email-v1','branch_id':str(self.b),'consent_id':consent['id'],'output_id':str(self.output_id),**kw}
    async def queued(self):
        consent=await self.consent();body=self.body(consent);return consent,body,(await self.request('/outbox',body)).json()
    async def claim(self,**kw):return await claim_one(self.db,company_id=self.c,**kw)
    async def job(self,id):return await self.db.get(Job,UUID(str(id)),populate_existing=True)
    async def record(self,id):return await self.db.get(WorkflowRecord,UUID(str(id)),populate_existing=True)
    async def submitted(self):
        consent,body,result=await self.queued();claim=await self.claim();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'submitted');return consent,body,result,claim
    async def test_explicit_consent_deduplicated_original_queue_and_exact_recovery(self):
        await self.request('/consents',{'branch_id':str(self.b),'recipient':'recipient@example.com','purpose':'document_copy','confirmed':False},422)
        consent,body,result=await self.queued();replay=await self.request('/outbox',body);original=replay.content;self.assertEqual(replay.json(),result)
        duplicate=(await self.request('/outbox',self.body(consent))).json();self.assertEqual(duplicate['id'],result['id']);self.assertEqual((await self.db.execute(select(func.count()).select_from(Job).where(Job.company_id==self.c))).scalar_one(),1)
        self.assertNotIn('Synthetic.Recipient',json.dumps(result));self.assertNotIn('ciphertext',json.dumps(result));self.assertNotIn('business_session_id',json.dumps(result))
        job=await self.job(result['id']);self.assertNotIn(b'Synthetic.Recipient',job.ciphertext);self.assertNotIn(self.pdf,job.ciphertext);self.assertLess(len(job.ciphertext),32768)
        self.mail_settings.document_email_mode='disabled';self.assertEqual((await self.request('/outbox',body)).content,original);await self.request('/outbox',self.body(consent),503)
        permissions=await self.mail.get(f'/api/inventory/workflows/document-mail/consents/{self.c}',params={'branch_id':str(self.b)});self.assertEqual(permissions.status_code,200);self.assertEqual(permissions.headers['cache-control'],'no-store');self.assertEqual(permissions.json()[0]['recipient_display'],'Synthetic.Recipient@example.com')
        self.assertEqual(await self.stock(),100)
    async def test_exact_SMTP_submission_and_original_documents_never_change(self):
        consent,body,result,claim=await self.submitted();job=await self.job(result['id']);record=await self.record(result['id']);self.assertEqual(record.state,'submitted');self.assertEqual(job.attempt_count,1);self.assertEqual(job.attachment_sha256,hashlib.sha256(self.pdf).hexdigest());self.assertEqual(len(self.transport.messages),1)
        outcome=Outcome('submitted','smtp_submission_accepted',job.message_id,job.payload_sha256,250);self.assertEqual(await finish_submission(self.db,claim,outcome),'submitted');self.assertIsNone(await self.claim());self.assertEqual(len(self.transport.messages),1)
        recovered=await self.request('/outbox',body);self.assertEqual(recovered.json(),result);self.assertEqual(recovered.json()['state'],'queued')  # Original proof, not mutable current submission status.
        listing=await self.mail.get(f'/api/inventory/workflows/document-mail/outbox/{self.c}',params={'branch_id':str(self.b)});self.assertEqual(listing.json()[0]['state'],'submitted');self.assertFalse(listing.json()[0]['submission']['delivered'])
        events=(await self.db.execute(select(Event).where(Event.company_id==self.c).order_by(Event.created_at,Event.id))).scalars().all();self.assertEqual([r.state for r in events],['claimed','sending','submitted']);self.assertNotIn('Recipient',json.dumps([{'state':r.state,'reason':r.reason} for r in events]))
        doc=(await self.client.get(f"/api/inventory/workflows/{self.c}/{self.document['id']}")).json();self.assertEqual(doc['payload'],self.document['payload']);self.assertEqual((await self.client.get(f"/api/inventory/workflows/outputs/{self.c}/{self.output_id}/download")).content,self.pdf);self.assertEqual(await self.stock(),100)
    async def test_deferred_retry_reuses_exact_original_message_and_finality(self):
        _,_,result=await self.queued();self.transport.state='deferred';claim=await self.claim();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'deferred');self.assertIsNone(await self.claim());job=await self.job(result['id']);self.transport.state='submitted';again=await self.claim(now=job.next_attempt_at+timedelta(seconds=1));self.assertNotEqual(again.attempt_token,claim.attempt_token);self.assertEqual(await submit_claim(self.db,again,transport=self.transport,box=self.box,provider_delivery_authorized=True),'submitted');self.assertEqual(self.transport.messages[0],self.transport.messages[1]);self.assertEqual((await self.job(result['id'])).attempt_count,2)
    async def test_uncertain_is_not_requeued_or_replaced_and_fake_delivery_rejected(self):
        consent,_,result=await self.queued();self.transport.state='uncertain';claim=await self.claim();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'uncertain');self.assertIsNone(await self.claim());await self.request('/outbox',self.body(consent,resend_of_job_id=result['id'],resend_reason='Must not replace unknown response'),409)
        job=await self.job(result['id'])
        with self.assertRaises(ClaimConflict):await finish_submission(self.db,claim,Outcome('submitted','smtp_submission_accepted',job.message_id,job.payload_sha256,250,delivered=True))
        self.assertEqual((await self.record(result['id'])).state,'uncertain');self.assertEqual(len(self.transport.messages),1)
    async def test_consent_revocation_before_send_and_mode_off_cancellation(self):
        consent,_,result=await self.queued();claim=await self.claim();await self.request('/consents/'+consent['id']+'/revoke',{'version':consent['version']});self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(self.transport.messages,[]);self.assertEqual((await self.record(result['id'])).state,'cancelled')
        consent,_,result=await self.queued();self.mail_settings.document_email_mode='disabled';cancelled=(await self.request('/outbox/'+result['id']+'/cancel',{'version':result['version'],'reason':'Explicit cancellation while channel unavailable'})).json();self.assertEqual(cancelled['state'],'cancelled');self.assertIsNone(await self.claim())
    async def test_original_session_revocation_blocks_worker_not_current_read_recovery(self):
        _,body,result=await self.queued();claim=await self.claim();session=await self.db.get(BusinessSession,self.sid);session.revoked_at=datetime.now(UTC);await self.db.commit();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(self.transport.messages,[])
        new=BusinessSession(user_id=self.u,company_id=self.c,session_version=0,remembered=False,audience='backoffice',expires_at=datetime.now(UTC)+timedelta(hours=1));self.db.add(new);await self.db.commit();token=create_access_token(str(self.u),'synthetic@example.invalid',session_version=0,session_id=str(new.id));self.mail.headers['Authorization']='Bearer '+token;self.assertEqual((await self.request('/outbox',body)).json(),result);self.assertEqual((await self.record(result['id'])).state,'cancelled')
    async def test_current_role_tenant_branch_and_legacy_register_credentials_denied(self):
        consent,body,result=await self.queued();await self.request('/outbox',{**body,'company_id':str(uuid4())},403);await self.request('/outbox',{**body,'request_id':str(uuid4()),'branch_id':str(uuid4())},409)
        legacy=create_access_token(str(self.u),'synthetic@example.invalid');await self.request('/outbox',body,403,{'Authorization':'Bearer '+legacy});employee=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.request('/outbox',body,403,{'Authorization':'Bearer '+employee})
        user=await self.db.get(User,self.u);user.role='cashier';await self.db.commit();await self.request('/outbox',body,403);claim=await self.claim();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(self.transport.messages,[]);self.assertEqual((await self.record(result['id'])).state,'cancelled')
    async def test_post_flush_failure_and_corrupt_original_proof_rollback_all_job_rows(self):
        consent=await self.consent();body=self.body(consent);finish=DocumentMailService.finish
        async def fail(service,*args,**kw):await service.db.flush();raise RuntimeError('Synthetic original mail proof failure')
        with patch.object(DocumentMailService,'finish',new=fail):await self.request('/outbox',body,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(Job).where(Job.company_id==self.c))).scalar_one(),0)
        async def corrupt(service,data,kind,row,proof,result=None):
            if kind=='document_mail_enqueue':result={**result,'payload':{**result['payload'],'output_digest':'0'*64}}
            return await finish(service,data,kind,row,proof,result)
        with patch.object(DocumentMailService,'finish',new=corrupt):await self.request('/outbox',body,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(Job).where(Job.company_id==self.c))).scalar_one(),0);await self.request('/outbox',body)
    async def test_independent_duplicate_queue_and_worker_start_have_single_ownership(self):
        consent=await self.consent();bodies=[self.body(consent),self.body(consent)];await self.db.commit()
        async def enqueue(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                return await DocumentMailService(db,actor,settings=self.mail_settings).enqueue(MailEnqueueInput(**body))
        values=await asyncio.wait_for(asyncio.gather(*(enqueue(b) for b in bodies)),20);self.assertEqual(values[0]['id'],values[1]['id']);claim=await self.claim()
        async def submit():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await submit_claim(db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True)
                except ClaimConflict:return 'stale_claim_denied'
        states=await asyncio.wait_for(asyncio.gather(submit(),submit()),20);self.assertEqual(sorted(states),['stale_claim_denied','submitted']);self.assertEqual(len(self.transport.messages),1)
    async def test_stale_before_send_reclaims_but_stale_after_send_quarantines(self):
        _,_,result=await self.queued();first=await self.claim();job=await self.job(result['id']);future=job.lease_expires_at+timedelta(seconds=1);self.assertEqual(await recover_stale_claims(self.db,company_id=self.c,now=future),1);second=await self.claim(now=future)
        with self.assertRaises(ClaimConflict):await start_submission(self.db,first,config=self.config,box=self.box)
        envelope=await start_submission(self.db,second,config=self.config,box=self.box,now=future);self.assertIsNotNone(envelope);job=await self.job(result['id']);self.assertEqual(await recover_stale_claims(self.db,company_id=self.c,now=job.lease_expires_at+timedelta(seconds=1)),1);self.assertIsNone(await self.claim());self.assertEqual((await self.record(result['id'])).state,'uncertain');self.assertEqual(self.transport.messages,[])
    async def test_explicit_linked_copy_after_conclusive_outcome_never_changes_original(self):
        consent,body,result,claim=await self.submitted();replacement=self.body(consent,resend_of_job_id=result['id'],resend_reason='Explicit new original copy requested by operator');a=(await self.request('/outbox',replacement)).json();b=(await self.request('/outbox',self.body(consent,resend_of_job_id=result['id'],resend_reason='Same explicit next copy'))).json();self.assertEqual(a['id'],b['id']);self.assertNotEqual(a['id'],result['id']);self.assertEqual(a['payload']['output_digest'],result['payload']['output_digest']);self.assertEqual((await self.request('/outbox',body)).json(),result);self.assertEqual((await self.record(result['id'])).state,'submitted');self.assertEqual(len(self.transport.messages),1)
    async def test_original_job_consent_and_event_evidence_cannot_be_rewritten(self):
        consent,_,result,claim=await self.submitted()
        for statement,args in [('UPDATE document_mail_jobs SET ciphertext=:raw WHERE id=:id',{'raw':b'changed','id':UUID(result['id'])}),('DELETE FROM document_mail_consents WHERE id=:id',{'id':UUID(consent['id'])}),('DELETE FROM document_mail_events WHERE job_id=:id',{'id':UUID(result['id'])})]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(statement),args)
        self.assertEqual((await self.record(result['id'])).state,'submitted');self.assertEqual(len(self.transport.messages),1)
    async def test_branch_scoped_recipient_grants_do_not_revoke_other_branch(self):
        from app.models import Branch
        consent=await self.consent();other=Branch(company_id=self.c,shop_id=self.shop.id,name='Synthetic other consent branch');self.db.add(other);await self.db.commit();other_id=str(other.id)
        second=(await self.request('/consents',{'branch_id':other_id,'recipient':'Synthetic.Recipient@example.com','purpose':'document_copy','confirmed':True})).json();self.assertNotEqual(consent['id'],second['id']);self.assertEqual((await self.record(consent['id'])).state,'granted');await self.request('/outbox',self.body(second),403)
        choices=await self.mail.get(f'/api/inventory/workflows/document-mail/consents/{self.c}',params={'branch_id':str(self.b)});self.assertEqual({r['id'] for r in choices.json()},{consent['id']});await self.request('/outbox',self.body(consent))
    async def test_independent_consent_revoke_completes_before_worker_send_boundary(self):
        consent,_,result=await self.queued();claim=await self.claim();from app.communications import document_outbox
        original=document_outbox.session_actor;entered=asyncio.Event();release=asyncio.Event()
        async def paused(db,company,authority,**kw):
            actor=await original(db,company,authority,**kw)
            if kw.get('lock'):entered.set();await release.wait()
            return actor
        async def start():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:return await start_submission(db,claim,config=self.config,box=self.box)
        async def revoke():
            from app.communications.document_schema import MailVersionInput
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                return await DocumentMailService(db,actor,settings=self.mail_settings).revoke(UUID(consent['id']),MailVersionInput(company_id=self.c,request_id=uuid4(),contract_version='document-email-v1',version=consent['version']))
        with patch.object(document_outbox,'session_actor',new=paused):
            worker=asyncio.create_task(start());await asyncio.wait_for(entered.wait(),10)
            try:revoked=await asyncio.wait_for(revoke(),10);self.assertEqual(revoked['state'],'revoked')
            finally:release.set()
            self.assertIsNone(await asyncio.wait_for(worker,10))
        self.assertEqual((await self.record(result['id'])).state,'cancelled');self.assertEqual(self.transport.messages,[])
    async def test_independent_managed_session_retirement_while_enqueue_waits_creates_nothing(self):
        consent=await self.consent();body=self.body(consent);entered=asyncio.Event()
        async with AsyncSession(self.engine,expire_on_commit=False) as blocker:
            await blocker.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'document-email-budget:'+str(self.c)})
            async def enqueue():
                async with AsyncSession(self.engine,expire_on_commit=False) as db:
                    user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version);execute=db.execute
                    async def observe(statement,*args,**kw):
                        params=args[0] if args and isinstance(args[0],dict) else {}
                        if str(params.get('key','')).startswith('document-email-budget:'):entered.set()
                        return await execute(statement,*args,**kw)
                    with patch.object(db,'execute',new=observe):
                        try:return await DocumentMailService(db,actor,settings=self.mail_settings).enqueue(MailEnqueueInput(**body))
                        except HTTPException as error:return error.status_code
            task=asyncio.create_task(enqueue());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:
                session=await db.get(BusinessSession,self.sid);session.revoked_at=datetime.now(UTC);await db.commit()
            await blocker.rollback();self.assertEqual(await asyncio.wait_for(task,15),401)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(Job).where(Job.company_id==self.c))).scalar_one(),0)
    async def test_configuration_change_blocks_original_job_without_rewriting_source(self):
        from dataclasses import replace
        _,_,result=await self.queued();claim=await self.claim();old=await self.job(result['id']);encrypted=old.ciphertext
        other=RecordingSMTP(replace(self.config,host='other.example.invalid'));self.assertEqual(await submit_claim(self.db,claim,transport=other,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(other.messages,[]);self.assertEqual((await self.record(result['id'])).state,'blocked');self.assertEqual((await self.job(result['id'])).ciphertext,encrypted)
    async def test_expired_license_blocks_new_submission_but_allows_original_recovery_and_cancel(self):
        _,body,result=await self.queued();claim=await self.claim();subscription=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();subscription.status='expired';await self.db.commit();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(self.transport.messages,[]);self.assertEqual((await self.record(result['id'])).state,'blocked');self.assertEqual((await self.request('/outbox',body)).json(),result);current=await self.record(result['id']);await self.request('/outbox/'+result['id']+'/cancel',{'version':current.version,'reason':'Cancel retained unsent evidence after expiry'})
    async def test_pending_limit_preserves_exact_replay_and_never_promotes_old_sink_jobs(self):
        from app.communications import document_outbox
        consent,body,result=await self.queued()
        other=(await self.request('/consents',{'branch_id':str(self.b),'recipient':'other@example.com','purpose':'document_copy','confirmed':True})).json()
        with patch.object(document_outbox,'MAX_PENDING_JOBS',1):
            await self.request('/outbox',self.body(other),409);self.assertEqual((await self.request('/outbox',body)).json(),result)
        old=BusinessEmailOutbox(user_id=self.u,company_id=self.c,ciphertext=b'original synthetic sink retained',delivery_channel='test_sink',status='queued');self.db.add(old);await self.db.commit();old_id=old.id
        current=await self.record(result['id']);await self.request('/outbox/'+result['id']+'/cancel',{'version':current.version,'reason':'No new transport from original sink evidence'});self.assertIsNone(await self.claim());await self.db.refresh(old);self.assertEqual(old.id,old_id);self.assertEqual(old.status,'queued');self.assertEqual(old.ciphertext,b'original synthetic sink retained')

    async def test_private_command_capability_and_history_responses_are_not_cached(self):
        consent=await self.request('/consents',{'branch_id':str(self.b),'recipient':'privacy@example.com','purpose':'document_copy','confirmed':True});self.assertEqual(consent.headers['cache-control'],'no-store')
        response=await self.request('/outbox',self.body(consent.json()));self.assertEqual(response.headers['cache-control'],'no-store')
        for path in [f'/capabilities/{self.c}',f'/outbox/{self.c}?branch_id={self.b}',f'/outbox/{self.c}/{response.json()["id"]}/events',f'/consents/{self.c}?branch_id={self.b}']:
            current=await self.mail.get('/api/inventory/workflows/document-mail'+path);self.assertEqual(current.status_code,200,current.text);self.assertEqual(current.headers['cache-control'],'no-store')
        self.mail_settings.document_email_mode='disabled';current=await self.mail.get(f'/api/inventory/workflows/document-mail/capabilities/{self.c}');self.assertFalse(current.json()['smtp_configured']);self.assertFalse(current.json()['provider_delivery_accepted'])
