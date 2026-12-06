"""New business-copy contract against genuine synthetic sale/refund commands."""
import asyncio,copy,unittest
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from unittest.mock import patch
import httpx
from fastapi import HTTPException
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User,BusinessSession,WorkflowRecord,WorkflowCommand,InventoryMovement,Sale,Employee,Customer,CreditReceivable
from app.auth.security import create_access_token,create_employee_access_token
from app.auth.dependencies import AuthActor
from app.workflows.presentation_schema import PresentationInput
from app.workflows.presentation_service import PresentationService
from app.workflows.presentation_sources import validate_financials,validate_movements
import test_phase11_procurement as fixtures

class BusinessDocumentTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.sid=uuid4();self.db.add(BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));await self.db.commit()
        self.client.headers['Authorization']='Bearer '+create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(self.sid))
        self.template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic business original'},{'kind':'items'},{'kind':'totals'}]})
        body={'company_id':str(self.c),'branch_id':str(self.b),'client_sale_id':str(uuid4()),'payment_method':'cash','amount_received':'30','discount_amount':'0','sale_discount_amount':'0','items':[{'product_id':str(self.p),'quantity':'2','unit_price':'12','line_total':'24','line_discount_amount':'0'}]}
        r=await self.client.post('/api/sales',json=body);self.assertEqual(r.status_code,200,r.text);self.source=r.json()
        receipt=await self.client.get('/api/sales/receipt/'+str(self.c)+'/'+self.source['id'],params={'mark_reprint':'false'});self.assertEqual(receipt.status_code,200,receipt.text);self.original_item=receipt.json()['items'][0]
        self.body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'business-document-copy-v1','purpose':'customer_invoice_copy','source_kind':'sale','source_id':self.source['id'],'template_id':self.template['id']}
        await self.db.commit();await self.transaction.commit()
    async def copy(self,body=None,status=200,headers=None):
        r=await self.client.post('/api/inventory/workflows/business-documents',json=body or self.body,headers=headers);self.assertEqual(r.status_code,status,r.text[:500]);return r
    async def refund(self,quantity='1'):
        body={'company_id':str(self.c),'request_id':str(uuid4()),'original_sale_id':self.source['id'],'branch_id':str(self.b),'reason':'Synthetic source credit note','items':[{'sale_item_id':self.original_item['id'],'quantity':quantity}]}
        r=await self.client.post('/api/sales/refunds',json=body);self.assertEqual(r.status_code,200,r.text);return r.json()
    def note(self,refund):return {**self.body,'request_id':str(uuid4()),'purpose':'customer_credit_note','source_kind':'refund','source_id':refund['id']}
    async def pdf(self,document):
        output=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});raw=await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download');self.assertEqual(raw.status_code,200);return output,raw.content
    async def test_invoice_and_partial_final_credit_notes_preserve_original_journals_and_bytes(self):
        first=await self.copy();invoice=first.json();self.assertEqual((await self.copy()).content,first.content);self.assertEqual(await self.stock(),98);self.assertIn('BI-'+self.source['id'],invoice['payload']['html']);self.assertIn('Original native change',invoice['payload']['html']);self.assertIn('6.0000',invoice['payload']['html']);output,raw=await self.pdf(invoice)
        refund=await self.refund();note=(await self.copy(self.note(refund))).json();self.assertEqual(await self.stock(),99);proof=note['payload']['source_snapshot']['business_source'];self.assertEqual(proof['sale']['original_sale_id'],self.source['id']);self.assertEqual(proof['items'][0]['original_sale_item_id'],self.original_item['id']);self.assertEqual(proof['stock_movements'][0]['movement_type'],'refund');self.assertIn('Not separately retained',note['payload']['html']);self.assertEqual(proof['sale']['total_amount'],'-12.00');self.assertFalse(proof['external_payment_confirmed']);await self.pdf(note)
        final=await self.refund();await self.copy(self.note(final));self.assertEqual(await self.stock(),100);self.assertEqual((await self.copy()).content,first.content)
        self.assertEqual((await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download')).content,raw)
        duplicate=(await self.copy({**self.body,'request_id':str(uuid4()),'template_id':str(uuid4())})).json();self.assertEqual(duplicate['id'],invoice['id']);self.assertEqual(duplicate['payload'],invoice['payload']);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),3)
    async def test_unknown_legacy_missing_journal_and_mismatched_purpose_do_not_render(self):
        await self.copy({**self.body,'source_id':str(self.sale.id)},409)
        await self.copy({**self.body,'purpose':'customer_credit_note'},422)
        await self.copy({**self.body,'purpose':'delivery_note','source_kind':'dispatch_transition'},404)
        from app.workflows import presentation_sources
        original=presentation_sources.validate_movements
        def missing(*args,**kwargs):return original(args[0],args[1],[],**kwargs)
        with patch.object(presentation_sources,'validate_movements',new=missing):await self.copy(status=409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual(await self.stock(),98)
    async def test_role_tenant_revocation_and_post_flush_failure_create_no_replacement(self):
        restricted=await self.db.get(Employee,self.e);restricted.permissions={**restricted.permissions,'sales_receipt_reprint':False};await self.db.commit()
        employee=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.copy(status=403,headers={'Authorization':'Bearer '+employee});await self.copy({**self.body,'company_id':str(uuid4())},403)
        async def fail(svc,*args,**kwargs):await svc.db.flush();raise RuntimeError('Synthetic original business-copy proof failure')
        with patch.object(PresentationService,'finish',new=fail):await self.copy(status=500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='document'))).scalar_one(),0)
        row=await self.db.get(BusinessSession,self.sid);row.revoked_at=datetime.now(timezone.utc);await self.db.commit();await self.copy(status=401);self.assertEqual(await self.stock(),98)
    async def test_independent_source_copy_race_freezes_one_original_template_and_output(self):
        async def generate(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version);return await PresentationService(db,actor).create(PresentationInput(**body))
        bodies=[{**self.body,'request_id':str(uuid4())} for _ in range(2)];results=await asyncio.wait_for(asyncio.gather(*(generate(body) for body in bodies)),20);self.assertEqual(results[0]['id'],results[1]['id']);self.assertEqual(results[0]['payload'],results[1]['payload']);self.assertEqual(await self.stock(),98)

    async def test_original_collected_credit_note_preserves_debt_collection_and_response_proofs(self):
        from app.sales import collection_refunds
        from app.auth.security import hash_session_token
        customer=Customer(company_id=self.c,customer_code='SYN-'+uuid4().hex,name='Synthetic credit customer',credit_enabled=True,unlimited_credit=True);self.db.add(customer);await self.db.commit()
        sale_body={'company_id':str(self.c),'branch_id':str(self.b),'client_sale_id':str(uuid4()),'customer_id':str(customer.id),'payment_method':'credit','amount_received':'0','discount_amount':'0','sale_discount_amount':'0','items':[{'product_id':str(self.p),'quantity':'3','unit_price':'10','line_total':'30','line_discount_amount':'0'}]}
        response=await self.client.post('/api/sales',json=sale_body);self.assertEqual(response.status_code,200,response.text);credit=response.json();receivable=(await self.db.execute(select(CreditReceivable).where(CreditReceivable.sale_id==UUID(credit['id'])))).scalar_one()
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_refund':True,'credit_settlements':True,'shifts_open':True};token='synthetic-business-document-pos-'+uuid4().hex;self.session.token_hash=hash_session_token(token);await self.db.commit();headers={'Authorization':'Bearer '+token}
        opened=await self.client.post('/api/shifts/open',headers=headers,json={'opening_balances':[{'currency_code':'USD','amount':'100'}],'idempotency_key':str(uuid4())});self.assertEqual(opened.status_code,200,opened.text)
        paid=await self.client.post('/api/credit/settlements',headers=headers,json={'company_id':str(self.c),'branch_id':str(self.b),'receivable_id':str(receivable.id),'payment_method':'cash','amount':'10','idempotency_key':str(uuid4())});self.assertEqual(paid.status_code,200,paid.text)
        receipt=(await self.client.get('/api/sales/receipt/'+str(self.c)+'/'+credit['id'],params={'mark_reprint':'false'})).json();body={'contract_version':'collection-refund-v1','request_id':str(uuid4()),'company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.device.id),'assignment_revision':1,'shift_id':opened.json()['id'],'original_sale_id':credit['id'],'reason':'Synthetic original journal document','items':[{'sale_item_id':receipt['items'][0]['id'],'quantity':'3'}]}
        with patch.object(collection_refunds.settings,'collection_refund_mode','test'):
            review=await self.client.post('/api/sales/v3/collection-refunds/review',headers=headers,json=body);self.assertEqual(review.status_code,200,review.text);plan=review.json();command={**body,'expected_total':plan['requested_base'],'expected_debt_reduction':plan['debt_reduction_base'],'allocations':[{k:r[k] for k in ['collection_id','payment_currency_code','payment_places_snapshot','exchange_rate_snapshot','amount_base','amount_original']} for r in plan['allocations']]}
            response=await self.client.post('/api/sales/v3/collection-refunds',headers=headers,json=command);self.assertEqual(response.status_code,200,response.text)
        original=response.json();copy=(await self.copy(self.note(original['sale']))).json();source=copy['payload']['source_snapshot']['business_source'];self.assertEqual(source['collection_allocations']['debt_reduction_base'],'20.00');self.assertEqual(source['collection_allocations']['cash_refund_base'],'10.00');self.assertEqual(source['original_collection_commands'][0]['collection_id'],paid.json()['id']);self.assertEqual(source['collection_response_proof']['request_id'],body['request_id']);self.assertFalse(source['collection_allocations']['provider_confirmed']);await self.pdf(copy);self.assertEqual(await self.stock(),98)

    async def test_independent_invoice_copy_and_stock_refund_do_not_change_original_accounting(self):
        from app.sales.service import SalesService
        from app.sales.repository import SalesRepository
        from app.sales.schema import RefundCreate
        async def copy_original():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                return await PresentationService(db,actor).create(PresentationInput(**self.body))
        async def return_one():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                data=RefundCreate(company_id=self.c,request_id=uuid4(),original_sale_id=UUID(self.source['id']),branch_id=self.b,reason='Synthetic simultaneous business copy',items=[{'sale_item_id':self.original_item['id'],'quantity':'1'}])
                return await SalesService(SalesRepository(db)).create_refund(data,actor=actor)
        copied,refund=await asyncio.wait_for(asyncio.gather(copy_original(),return_one()),20)
        self.assertEqual(copied['payload']['source_snapshot']['totals']['Total'],'24.00');self.assertEqual(copied['payload']['source_snapshot']['business_source']['sale']['discount_amount'],'0.00');self.assertEqual(refund.total_amount,-12);self.assertEqual(await self.stock(),99);self.assertEqual((await self.copy()).json(),copied)

    async def test_generic_recovery_cancel_fences_original_input_and_returns_first_copy(self):
        cancelled={**self.body,'request_id':str(uuid4())};body={'company_id':str(self.c),'request_id':cancelled['request_id'],'original_kind':'document_presentation','original_payload':cancelled,'reason':'Synthetic uncommitted source copy cancellation'}
        path='/api/inventory/workflows/commands/'+cancelled['request_id']+'/cancel';response=await self.client.post(path,json=body);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled');await self.copy(cancelled,409)
        original=(await self.copy()).json();body={**body,'request_id':self.body['request_id'],'original_payload':self.body};response=await self.client.post('/api/inventory/workflows/commands/'+self.body['request_id']+'/cancel',json=body);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'committed');self.assertEqual(response.json()['result'],original);self.assertEqual(await self.stock(),98)
