"""Coordinator-only synthetic AW API qualification; never dispatches output."""
import copy,json,os,unittest
from uuid import UUID,uuid4
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession
from app.main import app
from app.db.session import get_db
from app.models import Sale,Company,CompanySetting,Product,PrinterStation,PrintJob,AuditEvent,Employee
from app.printing import capture_receipt_source as subject
from app.sales.split_capture_proof import digest
import test_phase11_split_capture_receipt as fixtures

class CapturePrintSourceTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CaptureReceiptTests.cleanup
    request=fixtures.CaptureReceiptTests.request
    reviewed=fixtures.CaptureReceiptTests.reviewed
    stock=fixtures.CaptureReceiptTests.stock
    counts=fixtures.CaptureReceiptTests.counts
    open_shift=fixtures.CaptureReceiptTests.open_shift
    async def asyncSetUp(self):
        url=make_url(os.environ['APEX_PHASE7D_TEST_DATABASE_URL'])
        self.assertEqual(os.environ['APP_ENV'],'test');self.assertEqual(url.database,'apexretail_phase7c_test_phase7e');self.assertIsNone(url.host)
        self.assertEqual(dict(url.query),{'host':'/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8','port':'55450'})
        await fixtures.CaptureReceiptTests.asyncSetUp(self)
        body,_=await self.reviewed();response=await self.request('',body)
        self.original=response.json();self.raw=response.content;self.sale_id=UUID(self.original['sale']['id'])
        sale=await self.db.get(Sale,self.sale_id)
        station=PrinterStation(company_id=self.c,shop_id=sale.shop_id,branch_id=self.b,device_id=sale.device_id,name='Synthetic captured source',purpose='receipt',transport='system',address='',paper_width='80mm',auto_print=False,active=True)
        self.db.add(station);await self.db.flush();self.station_id=station.id;await self.db.commit()
        async def independent_db():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:yield db
        app.dependency_overrides[get_db]=independent_db
    async def enqueue(self,**kwargs):
        return await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json={'sale_id':str(self.sale_id),'kind':'receipt','request_key':str(uuid4()),**kwargs},headers=self.cashier_headers)
    async def job_count(self):
        return (await self.db.execute(select(func.count()).select_from(PrintJob).where(PrintJob.company_id==self.c))).scalar_one()
    async def test_first_job_uses_original_snapshot_then_exact_lost_response_and_owner_reprint(self):
        company=await self.db.get(Company,self.c);company.name='Current changed display'
        product=await self.db.get(Product,self.p);product.name='Current changed product';product.selling_price=999
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.receipt_header='Current changed header';setting.receipt_footer='Current changed footer'
        await self.db.commit()
        first=await self.enqueue();self.assertEqual(first.status_code,200,first.text)
        payload=first.json()['payload'];self.assertEqual(payload['capture_receipt'],self.original['capture_receipt'])
        for key,value in self.original['capture_receipt']['snapshot'].items():self.assertEqual(payload[key],value,key)
        # The cached job must bypass any later source failure and retain its full
        # immutable payload, not regenerate a receipt with the current display.
        with patch.object(subject,'captured_receipt_payload',side_effect=AssertionError('cached source must not run')):
            replay=await self.enqueue()
        self.assertEqual(replay.status_code,200,replay.text);self.assertEqual(replay.json(),first.json());self.assertEqual(await self.job_count(),1)
        reprint={'sale_id':str(self.sale_id),'kind':'receipt','request_key':str(uuid4()),'reprint':True}
        owner={'Authorization':'Bearer '+self.owner_token}
        printed=await self.client.post(f'/api/printing/station/{self.station_id}/jobs',json=reprint,headers=owner)
        self.assertEqual(printed.status_code,200,printed.text);self.assertEqual(printed.json()['payload']['capture_receipt'],self.original['capture_receipt'])
        self.assertTrue(printed.json()['payload']['is_duplicate']);self.assertEqual(await self.stock(),99)
    async def test_missing_or_corrupt_source_denial_rolls_back_without_fallback(self):
        original=subject.original_snapshot
        for mutation in ('missing','unknown','private','bad_hash'):
            def corrupt(row,command,sale):
                row=copy.copy(row);value=json.loads(row.result_json)
                if mutation=='missing':value.pop('capture_receipt')
                elif mutation=='unknown':value['capture_receipt']['contract_version']='unknown'
                elif mutation=='private':value['capture_receipt']['snapshot']['items'][0]['unit_cost']='999'
                elif mutation=='bad_hash':row.native_fingerprint='0'*64
                row.result_json=json.dumps(value,ensure_ascii=False,separators=(',',':'));row.result_sha256=digest(row.result_json)
                return original(row,command,sale)
            with self.subTest(mutation=mutation),patch.object(subject,'original_snapshot',side_effect=corrupt):response=await self.enqueue()
            self.assertEqual(response.status_code,409,response.text);self.assertEqual(await self.job_count(),0)
        self.assertEqual(await self.stock(),99)
        audits=(await self.db.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.company_id==self.c,AuditEvent.action=='print_job_queued'))).scalar_one();self.assertEqual(audits,0)
        self.assertEqual((await self.enqueue()).status_code,200)
    async def test_current_permission_denial_precedes_source_and_preserves_stock(self):
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_process':False};await self.db.commit()
        with patch.object(subject,'captured_receipt_payload',side_effect=AssertionError('denied actor must not read source')):response=await self.enqueue()
        self.assertEqual(response.status_code,403,response.text);self.assertEqual(await self.job_count(),0);self.assertEqual(await self.stock(),99)
    async def test_legacy_cash_job_keeps_existing_source_without_capture_envelope(self):
        body={'client_sale_id':str(uuid4()),'company_id':str(self.c),'branch_id':str(self.b),'employee_id':str(self.e),'device_id':self.input['device_id'],'device_key':self.body['device_key'],'assignment_revision':1,'shift_id':None,'payment_method':'cash','amount_received':'20','payment_currency_code':'USD','currency_config_version':1,'tendered_amount_original':'20','items':self.input['items']}
        posted=await self.client.post('/api/sales',json=body,headers=self.cashier_headers);self.assertEqual(posted.status_code,200,posted.text)
        result=await self.enqueue(sale_id=posted.json()['id']);self.assertEqual(result.status_code,200,result.text)
        self.assertNotIn('capture_receipt',result.json()['payload']);self.assertEqual(result.json()['payload']['payment_method'],'cash');self.assertEqual(await self.stock(),98)
