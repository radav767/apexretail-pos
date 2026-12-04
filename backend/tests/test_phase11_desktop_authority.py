"""Real synthetic API/persistence/independent transactions, no OS/provider call."""
import asyncio,hashlib,unittest
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.main import app
from app.models import User,Device,PrinterStation,PrintJob,BusinessSession,CompanySubscription
from app.models.desktop_print_grant import DesktopPrintGrant
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.printing.service import PrintingService
from app.printing.schema import JobInput,ClaimInput
from app.printing.desktop_authority import router,settings,Authority,IssueInput,RedeemInput
import test_phase11_procurement as fixtures
app.include_router(router,prefix='/api')
ORIGIN='https://pos.apexpos.cloud';UTC=timezone.utc
class DesktopAuthorityTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        mode=patch.object(settings(),'mode','grant');mode.start();self.addCleanup(mode.stop)
        self.did,self.revision=self.device.id,self.device.assignment_revision
        self.owner.authenticated_session_version=self.user.session_version
        station=await self.db.get(PrinterStation,self.station_id);station.address='desktop:'+'a'*64;await self.db.commit()
        svc=PrintingService(self.db,self.owner)
        self.job=await svc.enqueue(self.station_id,JobInput(sale_id=self.sale.id,request_key=str(uuid4())))
        self.job=jsonable_encoder(self.job)
        self.claim='C'*40;await svc.claim(UUID(self.job['id']),ClaimInput(token=self.claim));self.pair=uuid4()
    def body(self,purpose='print'):
        body={'contract_version':'desktop-print-grant-v1','request_id':str(uuid4()),'company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.did),'assignment_revision':self.revision,'pairing_id':str(self.pair),'purpose':purpose}
        if purpose in ['print','status']:body['job_id']=self.job['id']
        if purpose=='print':body.update(claim_token=self.claim,payload_hash=self.job['payload_hash'],output_sha256=hashlib.sha256(b'synthetic-original').hexdigest(),output_bytes=18,printer_id='a'*64)
        return body
    async def call(self,path,body,status=200,**kwargs):
        response=await self.client.post('/api/printing/desktop'+path,json=body,headers={'Origin':ORIGIN,**kwargs});self.assertEqual(response.status_code,status,response.text);return response
    def redeem(self,grant,**kw):return {'contract_version':'desktop-print-redeem-v1','grant_id':grant['grant_id'],'token':grant['token'],'pairing_id':str(self.pair),'origin':ORIGIN,'attempt_id':str(uuid4()),**kw}
    async def test_exact_issue_and_redemption_recovery_preserve_one_attempt_no_raw_credential(self):
        body=self.body();first=await self.call('/grants',body);self.assertEqual(first.content,(await self.call('/grants',body)).content)
        command=self.redeem(first.json());first_redeem=await self.call('/redeem',command,Authorization='');self.assertEqual(first_redeem.content,(await self.call('/redeem',command)).content)
        self.assertFalse(first_redeem.json()['physical_output_confirmed']);self.assertEqual(first_redeem.json()['payload_hash'],self.job['payload_hash'])
        await self.call('/redeem',{**command,'attempt_id':str(uuid4())},409)
        await self.call('/grants',{**body,'request_id':str(uuid4())},409)
        row=await self.db.get(DesktopPrintGrant,UUID(first.json()['grant_id']));self.assertNotIn(first.json()['token'],repr(row.actor_snapshot));self.assertEqual(len(row.token_hash),64)
        original=await self.db.get(PrintJob,UUID(self.job['id']));self.assertEqual(original.payload,self.job['payload']);self.assertEqual(original.attempts,1)
    async def test_scope_claim_origin_pair_permission_and_disabled_are_enforced(self):
        for changes,status in [({'company_id':str(uuid4())},403),({'branch_id':str(uuid4())},403),({'assignment_revision':self.revision+1},403),({'payload_hash':'0'*64},409),({'claim_token':'Z'*40},409),({'printer_id':'f'*64},409)]:await self.call('/grants',{**self.body(),**changes},status)
        await self.call('/grants',self.body(),403,Origin='https://evil.invalid')
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        await self.call('/grants',self.body('enumerate'),403,Authorization='Bearer '+token)
        with patch.object(settings(),'mode','disabled'):await self.call('/grants',self.body(),503)
        grant=(await self.call('/grants',self.body())).json();command=self.redeem(grant)
        for changes in [{'token':'X'*43},{'pairing_id':str(uuid4())},{'origin':'https://evil.invalid'}]:await self.call('/redeem',{**command,**changes},401)
        await self.call('/grants',{**self.body(),'unexpected':'x'*17000},413)
    async def test_independent_concurrent_redemptions_have_one_original_identity(self):
        grant=(await self.call('/grants',self.body())).json();body=self.redeem(grant);await self.db.commit();await self.transaction.commit()
        async def work(command):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await Authority(db).redeem(RedeemInput(**command))
                except Exception as error:return error
        same=await asyncio.wait_for(asyncio.gather(work(body),work(body)),15);self.assertTrue(all(isinstance(x,dict) for x in same),repr(same));self.assertEqual(same[0],same[1])
        rejected=await work({**body,'attempt_id':str(uuid4())});self.assertEqual(rejected.status_code,409)
        async with AsyncSession(self.engine) as db:self.assertEqual((await db.execute(select(func.count()).select_from(DesktopPrintGrant).where(DesktopPrintGrant.company_id==self.c,DesktopPrintGrant.redeemed_at.is_not(None)))).scalar_one(),1)
    async def test_register_change_while_job_waits_denies_before_redemption_commit(self):
        grant=(await self.call('/grants',self.body())).json();command=self.redeem(grant);await self.db.commit();await self.transaction.commit()
        entered=asyncio.Event();release=asyncio.Event();printing=Authority.printing
        async def pause(service,data,*args):
            result=await printing(service,data,*args);entered.set();await release.wait();return result
        async def work():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await Authority(db).redeem(RedeemInput(**command))
                except Exception as error:return error
        with patch.object(Authority,'printing',new=pause):
            task=asyncio.create_task(work());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:device=await db.get(Device,self.device.id);device.assignment_revision+=1;await db.commit()
            release.set();denied=await asyncio.wait_for(task,10)
        self.assertEqual(denied.status_code,403,repr(denied))
        async with AsyncSession(self.engine) as db:self.assertIsNone((await db.get(DesktopPrintGrant,UUID(grant['grant_id']))).redeemed_at)
    async def test_managed_session_retirement_and_expiry_while_waiting_prevent_authority(self):
        user=await self.db.get(User,self.u);managed=BusinessSession(user_id=self.u,company_id=self.c,session_version=user.session_version,audience='backoffice',remembered=False,expires_at=datetime.now(UTC)+timedelta(hours=1));self.db.add(managed);await self.db.commit()
        actor=AuthActor('user',self.c,user.role,user=user,business_session_id=managed.id,authenticated_session_version=user.session_version)
        grant=await Authority(self.db,actor).issue(IssueInput(**self.body()),ORIGIN,datetime.now(UTC)+timedelta(seconds=25));command=self.redeem(grant);await self.db.commit();await self.transaction.commit()
        async with AsyncSession(self.engine) as db:session=await db.get(BusinessSession,managed.id);session.revoked_at=datetime.now(UTC);await db.commit()
        async with AsyncSession(self.engine) as db:
            with self.assertRaises(HTTPException) as denied:await Authority(db).redeem(RedeemInput(**command))
            self.assertEqual(denied.exception.status_code,401)
        # Force wall-clock advancement at a lock boundary without mutating the
        # immutable persisted grant or sleeping away its acceptance window.
        grant=(await self.call('/grants',self.body('status'))).json();command=self.redeem(grant);printing=Authority.printing
        advanced=False
        class Later(datetime):
            @classmethod
            def now(cls,tz=None):return datetime.now(UTC)+(timedelta(minutes=1) if advanced else timedelta(0))
        async def advance(service,data,*args):
            nonlocal advanced
            value=await printing(service,data,*args);advanced=True;return value
        with patch.object(Authority,'printing',new=advance),patch('app.printing.desktop_authority.datetime',Later):await self.call('/redeem',command,401)
    async def test_failed_commit_rolls_back_new_grant_and_status_keeps_original_payload(self):
        body=self.body();commit=self.db.commit
        async def fail():await self.db.flush();raise RuntimeError('synthetic before grant commit failure')
        with patch.object(self.db,'commit',new=fail):await self.call('/grants',body,500)
        self.assertIsNone((await self.db.execute(select(DesktopPrintGrant).where(DesktopPrintGrant.request_id==UUID(body['request_id'])))).scalar_one_or_none())
        grant=(await self.call('/grants',self.body('status'))).json();status=(await self.call('/redeem',self.redeem(grant))).json();self.assertEqual(status['payload_hash'],self.job['payload_hash']);self.assertIsNone(status['claim_hash']);self.assertIsNone(status['output_sha256'])

    async def test_historical_output_expiry_rights_do_not_weaken_identity_or_SQL_proof(self):
        subscription=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();subscription.status='expired';await self.db.commit()
        body=self.body();grant=(await self.call('/grants',body)).json()
        # A saved committed receipt remains printable after commercial expiry;
        # this grants no new sales, debt, stock or provider authority.
        await self.call('/redeem',self.redeem(grant))
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text("UPDATE desktop_print_grants SET output_sha256=:sha WHERE id=:id"),{'sha':'0'*64,'id':UUID(grant['grant_id'])})
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text("DELETE FROM desktop_print_grants WHERE id=:id"),{'id':UUID(grant['grant_id'])})
        await self.call('/grants',{**body,'pairing_id':str(uuid4())},403)

    async def test_saved_source_exact_lookup_ignores_history_page_and_preserves_current_scope(self):
        path='/api/printing/desktop/jobs/'+self.job['id']
        result=await self.client.get(path);self.assertEqual(result.status_code,200,result.text);self.assertEqual(result.json()['payload_hash'],self.job['payload_hash']);self.assertEqual(result.json()['payload'],self.job['payload']);self.assertEqual(result.json()['status'],'sending');self.assertEqual(result.headers['cache-control'],'no-store')
        other=create_employee_access_token(employee_id=str(self.e),company_id=str(uuid4()),role='cashier')
        denied=await self.client.get(path,headers={'Authorization':'Bearer '+other});self.assertIn(denied.status_code,[401,403,404])
        with patch.object(settings(),'mode','disabled'):self.assertEqual((await self.client.get(path)).status_code,503)
        await self.client.post('/api/auth/logout-all');self.assertEqual((await self.client.get(path)).status_code,401)

    async def test_cashier_unlock_uses_only_own_original_job_and_current_selling_permission(self):
        from app.auth.security import hash_session_token
        token='synthetic-desktop-cashier-'+uuid4().hex
        self.session.token_hash=hash_session_token(token);self.session.session_version=self.employee.session_version;await self.db.commit()
        headers={'Authorization':'Bearer '+token,'Origin':ORIGIN}
        sale=await self.client.post('/api/sales',headers=headers,json={'company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.did),'assignment_revision':self.revision,'client_sale_id':str(uuid4()),'payment_method':'cash','amount_received':'12','items':[{'product_id':str(self.p),'quantity':'1'}]});self.assertEqual(sale.status_code,200,sale.text)
        queued=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',headers=headers,json={'sale_id':sale.json()['id'],'kind':'receipt','request_key':str(uuid4())});self.assertEqual(queued.status_code,200,queued.text);job=queued.json()
        source=await self.client.get('/api/printing/desktop/jobs/'+job['id'],headers=headers);self.assertEqual(source.status_code,200,source.text)
        status={**self.body('status'),'job_id':job['id']};grant=await self.call('/grants',status,Authorization='Bearer '+token)
        self.assertEqual((await self.call('/redeem',self.redeem(grant.json()))).json()['purpose'],'status')
        await self.call('/grants',self.body('enumerate'),403,Authorization='Bearer '+token)
        claim='K'*40;claimed=await self.client.post('/api/printing/jobs/'+job['id']+'/claim',headers=headers,json={'token':claim});self.assertEqual(claimed.status_code,200,claimed.text)
        await self.call('/grants',{**self.body(),'job_id':job['id'],'claim_token':claim,'payload_hash':job['payload_hash']},Authorization='Bearer '+token)
        self.employee.permissions={**self.employee.permissions,'sales_process':False};await self.db.commit()
        await self.call('/redeem',self.redeem(grant.json()),403)
