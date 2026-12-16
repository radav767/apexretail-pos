"""NEW metadata foundation only. No registered route or native enforcement claim."""
import asyncio,copy,unittest
from uuid import UUID,uuid4
from unittest.mock import patch
from fastapi import FastAPI,HTTPException
from httpx import ASGITransport,AsyncClient
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.db.session import get_db
from app.models.checkout_admission import CheckoutAdmission
from app.sales import checkout_admission as subject
from app.sales.checkout_admission_schema import Admission,Resolve
from app.sales.commands import CREDENTIAL_FIELDS,fingerprint
from app.sales.schema import SaleCreate
from app.sales.split_capture_proof import canonical,digest
import test_phase11_split_capture_saved_read as fixtures

class AdmissionFoundationTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SavedCaptureReadTests.asyncSetUp
    cleanup=fixtures.SavedCaptureReadTests.cleanup
    request=fixtures.SavedCaptureReadTests.request
    reviewed=fixtures.SavedCaptureReadTests.reviewed
    stock=fixtures.SavedCaptureReadTests.stock
    counts=fixtures.SavedCaptureReadTests.counts
    open_shift=fixtures.SavedCaptureReadTests.open_shift
    async def data(self):
        wrapper,_=await self.reviewed();native={k:v for k,v in wrapper['original_v2'].items() if k in SaleCreate.model_fields and k not in CREDENTIAL_FIELDS};native.update(payment_method='cash',amount_received='14.00',tendered_amount_original='14.00')
        return Admission(contract_version='checkout-admission-foundation-v1',company_id=str(self.c),branch_id=str(self.b),device_id=native['device_id'],assignment_revision=native['assignment_revision'],purpose='legacy-online-sale',declared_financial_sha256=digest(canonical(native)),native=native)
    async def actor(self,db):return await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)
    async def test_unregistered_main_and_real_metadata_API_exact_replay_scope_and_known_rejection(self):
        data=await self.data();baseline=await self.counts()
        absent=await self.client.post('/api/sales/checkout-admission-foundation/admit',json=data.model_dump(mode='json'),headers=self.cashier_headers);self.assertEqual(absent.status_code,404)
        app=FastAPI();app.include_router(subject.router,prefix='/api')
        async def database():yield self.db
        app.dependency_overrides[get_db]=database
        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://synthetic.invalid') as client:
            first=await client.post('/api/sales/checkout-admission-foundation/admit',json=data.model_dump(mode='json'),headers=self.cashier_headers);self.assertEqual(first.status_code,200,first.text);self.assertFalse(first.json()['writer_enforcement']);self.assertFalse(first.json()['financial_posting'])
            again=await client.post('/api/sales/checkout-admission-foundation/admit',json=data.model_dump(mode='json'),headers=self.cashier_headers);self.assertEqual(again.content,first.content)
            self.settings.split_checkout_mode='disabled'
            replay=await client.post('/api/sales/checkout-admission-foundation/admit',json=data.model_dump(mode='json'),headers=self.cashier_headers);self.assertEqual(replay.content,first.content)
            resolution=Resolve(contract_version='checkout-admission-resolution-foundation-v1',company_id=self.c,branch_id=self.b,device_id=data.device_id,assignment_revision=1,client_sale_id=UUID(data.native['client_sale_id']),declared_financial_sha256=data.declared_financial_sha256,action='abandon-metadata',reason='Explicit no-send metadata review')
            result=await client.post('/api/sales/checkout-admission-foundation/resolve',json=resolution.model_dump(mode='json'),headers=self.cashier_headers);self.assertEqual(result.status_code,200,result.text);self.assertFalse(result.json()['outcome']['permanent_fence'])
        self.assertEqual(await self.counts(),baseline);self.assertEqual(await self.stock(),100)
    async def test_strict_credentials_unknown_fields_native_fingerprint_and_rollback(self):
        data=await self.data();raw=data.model_dump(mode='json')
        for change in [lambda r:r['native'].update(device_key='not-retained'),lambda r:r.update(unknown=True),lambda r:r.update(declared_financial_sha256='0'*64),lambda r:r['native']['items'][0].update(unknown=True)]:
            bad=copy.deepcopy(raw);change(bad)
            with self.assertRaises(ValueError):Admission.model_validate(bad)
        actor=await self.actor(self.db);before=await self.counts()
        async def fail():raise RuntimeError('Synthetic commit interrupted after metadata flush')
        with patch.object(self.db,'commit',fail):
            with self.assertRaisesRegex(RuntimeError,'interrupted'):await subject.admit(self.db,actor,data)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CheckoutAdmission).where(CheckoutAdmission.company_id==self.c))).scalar_one(),0)
        actor=await self.actor(self.db);result=await subject.admit(self.db,actor,data);native=data.native_model();native.employee_id=self.e;self.assertEqual(result['native_fingerprint'],fingerprint(native));self.assertEqual(await self.counts(),before)
    async def test_independent_distinct_ids_contend_one_metadata_slot_without_domain_effects(self):
        first=await self.data();second=first.model_copy(deep=True);second.native['client_sale_id']=str(uuid4());second.declared_financial_sha256=digest(canonical(second.native));await self.db.commit();ready=asyncio.Event();pids=[];count=0
        async def run(data):
            nonlocal count
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                actor=await self.actor(db);pids.append((await db.execute(text('SELECT pg_backend_pid()'))).scalar_one());count+=1
                if count==2:ready.set()
                await ready.wait()
                try:return await subject.admit(db,actor,data)
                except HTTPException as error:return error
        result=await asyncio.wait_for(asyncio.gather(run(first),run(second)),15);self.assertEqual(len(set(pids)),2);self.assertEqual(sum(isinstance(v,dict) for v in result),1);loser=next(v for v in result if isinstance(v,HTTPException));self.assertEqual(loser.status_code,409);self.assertEqual(await self.stock(),100);print('SYNTHETIC_ADMISSION_METADATA_PIDS',pids)
    async def test_terminal_sql_null_forgery_mutation_delete_fail_and_scope_denied(self):
        data=await self.data();actor=await self.actor(self.db);await subject.admit(self.db,actor,data);key=UUID(data.native['client_sale_id']);resolution=Resolve(contract_version='checkout-admission-resolution-foundation-v1',company_id=self.c,branch_id=self.b,device_id=data.device_id,assignment_revision=1,client_sale_id=key,declared_financial_sha256=data.declared_financial_sha256,action='abandon-metadata',reason='Explicit original metadata abandonment')
        actor=await self.actor(self.db);await subject.resolve(self.db,actor,resolution)
        for sql in ["DELETE FROM pos_checkout_admissions WHERE client_sale_id=:key","UPDATE pos_checkout_admissions SET outcome_sha256=NULL WHERE client_sale_id=:key","UPDATE pos_checkout_admissions SET assignment_revision=2 WHERE client_sale_id=:key"]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(sql),{'key':key})
        actor=await self.actor(self.db);bad=resolution.model_copy(update={'assignment_revision':2})
        with self.assertRaises(HTTPException) as denied:await subject.resolve(self.db,actor,bad)
        self.assertEqual(denied.exception.status_code,403)
