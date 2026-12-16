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
from app.models import PrintJob,PrinterStation,PosSession,Sale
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

    async def test_revoked_opaque_session_during_station_wait_cannot_enqueue_legacy_receipt(self):
        before=await self.job_count();await self.db.rollback()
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
                        await writer.execute(update(PosSession).where(PosSession.id==self.session_id).values(revoked_at=datetime.now(timezone.utc),revoke_reason='Synthetic enqueue wait revocation'))
                        await writer.commit()
                    self.assertEqual(len({observed[k] for k in ['reader','holder','writer']}),3)
                    await holder.rollback();response=await asyncio.wait_for(task,10)
                finally:
                    await holder.rollback()
                    if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
        after=await self.job_count();stock=await self.stock()
        evidence={'synthetic_only':True,'legacy_payment_method':'cash','response_status':response.status_code,'new_print_jobs':after-before,'stock_after':str(stock),'revocation_committed_before_station_release':True,**observed}
        print('SYNTHETIC_PRINT_ENQUEUE_BOUNDARY '+json.dumps(evidence,sort_keys=True))
        self.assertIn(response.status_code,{401,403},'A retired credential must not enqueue after its genuine station wait')
        self.assertEqual(after,before);self.assertEqual(stock,99)
