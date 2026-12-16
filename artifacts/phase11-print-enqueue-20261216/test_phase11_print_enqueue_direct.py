"""One observed legacy enqueue boundary; genuine synthetic opaque POS API only."""
import asyncio,json,os,unittest
from datetime import datetime,timezone
from uuid import UUID,uuid4
from unittest.mock import patch
from sqlalchemy import select,text,update,func
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.main import app
from app.models import PrintJob,PrinterStation,PosSession,Sale,Employee,EmployeeRole,Device,AuditEvent
from app.printing.service import PrintingService
import test_phase11_split_capture_receipt as fixtures

class PrintEnqueueBoundaryTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CaptureReceiptTests.cleanup
    request=fixtures.CaptureReceiptTests.request
    reviewed=fixtures.CaptureReceiptTests.reviewed
    stock=fixtures.CaptureReceiptTests.stock
    counts=fixtures.CaptureReceiptTests.counts
    open_shift=fixtures.CaptureReceiptTests.open_shift

    async def asyncSetUp(self):
        url=make_url(os.environ['APEX_PHASE7D_TEST_DATABASE_URL'])
        self.assertEqual(os.environ['APP_ENV'],'test')
        self.assertEqual(url.database,'apexretail_phase7c_test_phase7e')
        self.assertIsNone(url.host)
        self.assertEqual(dict(url.query),{'host':'/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8','port':'55450'})
        await fixtures.CaptureReceiptTests.asyncSetUp(self)
        body={'client_sale_id':str(uuid4()),'company_id':str(self.c),'branch_id':str(self.b),'employee_id':str(self.e),'device_id':self.input['device_id'],'device_key':self.body['device_key'],'assignment_revision':1,'shift_id':None,'payment_method':'cash','amount_received':'20','payment_currency_code':'USD','currency_config_version':1,'tendered_amount_original':'20','items':self.input['items']}
        result=await self.client.post('/api/sales',json=body,headers=self.cashier_headers)
        self.assertEqual(result.status_code,200,result.text[:1000]);self.sale_id=UUID(result.json()['id'])
        self.assertEqual(result.json()['payment_method'],'cash');self.assertEqual(await self.stock(),99)
        self.session_id=self.session.id;self.register_id=UUID(self.input['device_id'])
        await self.db.commit()
        # Each actual API request needs its own DB session, independently of the
        # holder/observer/writer. Never block and inspect one shared fixture connection.
        async def independent_db():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                yield db
        app.dependency_overrides[get_db]=independent_db

    async def job_count(self):
        return (await self.db.execute(select(func.count()).select_from(PrintJob).where(PrintJob.company_id==self.c))).scalar_one()

    async def blocked_authority_change(self, change):
        before=await self.job_count();await self.db.rollback()
        if change=='permission':
            role=EmployeeRole(company_id=self.c,name='Synthetic printer custom role',permissions={'sales_process':True,'shifts_open':True,'shifts_close':True})
            self.db.add(role);await self.db.flush();self.role_id=role.id
            employee=await self.db.get(Employee,self.e);employee.role='branch_manager';employee.role_id=self.role_id;employee.permissions={};employee.role_overrides={};await self.db.commit()
        station_id=self.station_id;observed={};at_wait=asyncio.Event();original=PrintingService.station
        async def station(service,wanted,lock=False,management=False):
            if wanted==station_id and lock:
                observed['reader']=(await service.db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                at_wait.set()
            return await original(service,wanted,lock=lock,management=management)
        async with AsyncSession(self.engine,expire_on_commit=False) as holder,AsyncSession(self.engine,expire_on_commit=False) as observer:
            observed['holder']=(await holder.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            await holder.execute(select(PrinterStation.id).where(PrinterStation.id==station_id).with_for_update())
            with patch.object(PrintingService,'station',station):
                task=asyncio.create_task(self.client.post(f'/api/printing/station/{station_id}/jobs',json={'sale_id':str(self.sale_id),'kind':'receipt','request_key':str(uuid4())},headers=self.cashier_headers))
                try:
                    await asyncio.wait_for(at_wait.wait(),10)
                    blockers=[]
                    for _ in range(100):
                        blockers=(await observer.execute(text('SELECT pg_blocking_pids(:pid)'),{'pid':observed['reader']})).scalar_one();await observer.rollback()
                        if observed['holder'] in blockers:break
                        await asyncio.sleep(.02)
                    self.assertIn(observed['holder'],blockers);observed['blockers']=blockers
                    async with AsyncSession(self.engine,expire_on_commit=False) as writer:
                        observed['writer']=(await writer.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                        if change=='revocation':
                            await writer.execute(update(PosSession).where(PosSession.id==self.session_id).values(revoked_at=datetime.now(timezone.utc),revoke_reason='Synthetic enqueue wait revocation'))
                        elif change=='register':
                            await writer.execute(update(Device).where(Device.id==self.register_id).values(assignment_revision=2))
                        else:
                            role=await writer.get(EmployeeRole,self.role_id);role.permissions={'sales_process':False}
                        await writer.commit()
                    self.assertEqual(len({observed[k] for k in ['reader','holder','writer']}),3)
                    await holder.rollback();response=await asyncio.wait_for(task,10)
                finally:
                    await holder.rollback()
                    if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
        after=await self.job_count();stock=await self.stock()
        evidence={'synthetic_only':True,'legacy_payment_method':'cash','response_status':response.status_code,'new_print_jobs':after-before,'stock_after':str(stock),'authority_change_committed_before_station_release':True,'change':change,**observed}
        print('SYNTHETIC_PRINT_ENQUEUE_BOUNDARY '+json.dumps(evidence,sort_keys=True))
        self.assertIn(response.status_code,{401,403},'A retired credential must not enqueue after its genuine station wait')
        self.assertEqual(after,before);self.assertEqual(stock,99)

    async def test_revocation_during_actual_station_wait(self):await self.blocked_authority_change('revocation')
    async def test_custom_role_during_actual_station_wait(self):await self.blocked_authority_change('permission')
    async def test_register_during_actual_station_wait(self):await self.blocked_authority_change('register')

    async def test_current_original_and_owner_reprint_recovery_preserve_job_payload(self):
        before=await self.job_count()
        body={'sale_id':str(self.sale_id),'kind':'receipt','request_key':str(uuid4())}
        first=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json=body,headers=self.cashier_headers)
        self.assertEqual(first.status_code,200,first.text);original=first.json()
        again=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json=body,headers=self.cashier_headers)
        self.assertEqual(again.status_code,200,again.text);self.assertEqual(again.json(),original)
        self.assertEqual(await self.job_count(),before+1)
        denied=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json={**body,'reprint':True,'request_key':str(uuid4())},headers=self.cashier_headers)
        self.assertEqual(denied.status_code,403,denied.text);self.assertEqual(await self.job_count(),before+1)
        reprint={**body,'reprint':True,'request_key':str(uuid4())}
        owner={'Authorization':'Bearer '+self.owner_token}
        issued=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json=reprint,headers=owner)
        self.assertEqual(issued.status_code,200,issued.text)
        recovered=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json=reprint,headers=owner)
        self.assertEqual(recovered.status_code,200,recovered.text);self.assertEqual(recovered.json(),issued.json())
        self.assertEqual(await self.job_count(),before+2);self.assertEqual(await self.stock(),99)

    async def test_revocation_before_finalization_rolls_back_job_and_audit(self):
        before=await self.job_count();await self.db.rollback()
        ready=asyncio.Event();release=asyncio.Event();original=PrintingService.check_enqueue_context
        async def check(service,*args):
            if any(isinstance(row,AuditEvent) and row.action=='print_job_queued' for row in service.db.new):
                ready.set();await release.wait()
            return await original(service,*args)
        with patch.object(PrintingService,'check_enqueue_context',check):
            task=asyncio.create_task(self.client.post(f'/api/printing/station/{self.station_id}/jobs',json={'sale_id':str(self.sale_id),'kind':'receipt','request_key':str(uuid4())},headers=self.cashier_headers))
            try:
                await asyncio.wait_for(ready.wait(),10)
                async with AsyncSession(self.engine,expire_on_commit=False) as writer:
                    await writer.execute(update(PosSession).where(PosSession.id==self.session_id).values(revoked_at=datetime.now(timezone.utc),revoke_reason='Synthetic final enqueue revocation'));await writer.commit()
                release.set();response=await asyncio.wait_for(task,10)
            finally:
                release.set()
                if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
        self.assertIn(response.status_code,{401,403},response.text);self.assertEqual(await self.job_count(),before)
        audits=(await self.db.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.company_id==self.c,AuditEvent.action=='print_job_queued'))).scalar_one()
        self.assertEqual(audits,0);self.assertEqual(await self.stock(),99)

    async def test_direct_service_denial_rolls_back_its_transaction(self):
        from fastapi import HTTPException
        from app.auth.dependencies import resolve_auth_actor
        from app.printing.schema import JobInput
        before=await self.job_count();await self.db.rollback()
        original=PrintingService.check_enqueue_context
        async def deny_final(service,*args):
            if any(isinstance(row,AuditEvent) and row.action=='print_job_queued' for row in service.db.new):
                raise HTTPException(403,'Synthetic direct final denial')
            return await original(service,*args)
        async with AsyncSession(self.engine,expire_on_commit=False) as db:
            actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)
            service=PrintingService(db,actor)
            with patch.object(PrintingService,'check_enqueue_context',deny_final):
                with self.assertRaises(HTTPException) as denied:
                    await service.enqueue(self.station_id,JobInput(sale_id=self.sale_id,kind='receipt',request_key=str(uuid4())))
            self.assertEqual(denied.exception.status_code,403);self.assertFalse(db.in_transaction());self.assertFalse(db.new)
        self.assertEqual(await self.job_count(),before)
        audits=(await self.db.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.company_id==self.c,AuditEvent.action=='print_job_queued'))).scalar_one()
        self.assertEqual(audits,0);self.assertEqual(await self.stock(),99)
