"""Actual supplied evidence/payable/credit/application API, never actual money movement."""
import asyncio,base64,hashlib,unittest
from decimal import Decimal as D
from uuid import uuid4,UUID
from unittest.mock import patch
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import SupplierLedgerEntry as Entry,SupplierCreditApplication as Applied,WorkflowRecord,WorkflowCommand,CompanySubscription,User,InventoryMovement
from app.workflows.supplier_ledger import SupplierService,ApplicationInput,CreditInput,InvoiceInput
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
import test_phase11_purchase_terms as fixtures

class SupplierLedgerTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.PurchaseTermsTests.asyncSetUp
    cleanup=fixtures.PurchaseTermsTests.cleanup
    post=fixtures.PurchaseTermsTests.post
    stock=fixtures.PurchaseTermsTests.stock
    draft=fixtures.PurchaseTermsTests.draft
    async def ledger(self,path,values,status=200):
        r=await self.client.post('/api/inventory/workflows/supplier-ledger'+path,json={'company_id':str(self.c),'request_id':str(uuid4()),**values})
        self.assertEqual(r.status_code,status,r.text);return r.json() if status!=500 else r.text
    async def evidence(self,purpose):
        raw=('SYNTHETIC supplier '+purpose+' source '+str(uuid4())).encode()
        record=await self.ledger('/evidence',{'branch_id':str(self.b),'supplier_id':self.supplier,'purpose':purpose,'content_type':'text/plain','data_base64':base64.b64encode(raw).decode()})
        self.assertNotIn('data_base64',record['payload']);self.assertEqual(record['payload']['sha256'],hashlib.sha256(raw).hexdigest())
        download=await self.client.get(f"/api/inventory/workflows/supplier-ledger/evidence/{self.c}/{record['id']}");self.assertEqual(download.content,raw);self.assertEqual(download.headers['content-type'],'application/octet-stream');self.assertEqual(download.headers['x-content-type-options'],'nosniff')
        return record
    async def seed(self,quantity='3',foreign=False):
        po=await self.draft(foreign);self.po=po['id'];self.supplier=po['payload']['supplier_id']
        approved=await self.post(f'/purchase-orders/{self.po}/approve',{'version':po['version']})
        receipt=await self.post(f'/purchase-orders/{self.po}/receive',{'version':approved['version'],'reference':'SYN-GRN','lines':[{'line_id':self.line,'quantity':'3'}]});self.receipt_id=receipt['request_id']
        returned=await self.post(f'/purchase-orders/{self.po}/returns',{'receipt_id':self.receipt_id,'line_id':self.line,'quantity':quantity,'reason':'Synthetic stock return'});self.return_id=returned['request_id']
        return returned
    async def invoice_command(self):
        evidence=await self.evidence('invoice')
        return {'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'po_id':self.po,'reference':'SYN-I-'+uuid4().hex,'issued_on':'2026-11-30','evidence_id':evidence['id'],'evidence_sha256':evidence['payload']['sha256'],'document_reviewed':True,'amount_original':'3.45','expected_amount_base':'3.45','receipt_ids':[self.receipt_id]}
    async def credit_command(self,amount='3.45'):
        evidence=await self.evidence('credit')
        return {'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'po_id':self.po,'reference':'SYN-C-'+uuid4().hex,'issued_on':'2026-11-30','evidence_id':evidence['id'],'evidence_sha256':evidence['payload']['sha256'],'document_reviewed':True,'amount_original':amount,'expected_amount_base':amount,'source_return_id':self.return_id}
    async def pair(self):
        await self.seed();invoice=await self.ledger('/invoices',await self.invoice_command());credit=await self.ledger('/credits',await self.credit_command());return invoice,credit
    def application(self,invoice,credit,amount):return {'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'supplier_id':self.supplier,'credit_id':credit['id'],'invoice_id':invoice['id'],'amount_original':amount,'expected_credit_base':amount,'expected_invoice_base':amount}
    async def test_actual_invoice_credit_partial_final_application_exact_recovery_and_no_stock_effects(self):
        invoice,credit=await self.pair();before=await self.stock();counts=(await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one()
        first=self.application(invoice,credit,'1.00');last=self.application(invoice,credit,'2.45')
        for body in [first,last]:
            a=await self.client.post('/api/inventory/workflows/supplier-ledger/applications',json=body);self.assertEqual(a.status_code,200,a.text)
            b=await self.client.post('/api/inventory/workflows/supplier-ledger/applications',json=body);self.assertEqual(a.content,b.content);self.assertFalse(a.json()['payload']['payment_moved'])
        report=await self.client.get(f'/api/inventory/workflows/supplier-ledger/{self.c}',params={'branch_id':str(self.b)})
        self.assertEqual(report.status_code,200,report.text);self.assertEqual({r['remaining_original'] for r in report.json()['entries']},{'0.0000'})
        self.assertEqual({r['accounting_state'] for r in report.json()['entries']},{'cleared_by_credits','fully_applied'})
        self.assertEqual(await self.stock(),before);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),counts)
        await self.ledger('/applications',self.application(invoice,credit,'.01'),409)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        self.assertEqual((await self.ledger('/applications',first))['id'],(await self.db.get(WorkflowCommand,UUID(first['request_id']))).record_id.__str__())
        for table in ['supplier_ledger_entries','supplier_credit_applications']:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text('DELETE FROM '+table+' WHERE company_id=:c'),{'c':self.c})
    async def test_source_evidence_reference_receipt_budgets_and_roles_reject_before_ledger_effects(self):
        await self.seed();body=await self.invoice_command()
        await self.ledger('/invoices',{**body,'document_reviewed':False},422)
        await self.ledger('/invoices',{**body,'evidence_sha256':'0'*64},403)
        await self.ledger('/invoices',{**body,'amount_original':'3.46'},409)
        good=await self.ledger('/invoices',body)
        await self.ledger('/invoices',{**body,'request_id':str(uuid4()),'reference':'OTHER'},409)
        credit=await self.credit_command('2.00');await self.ledger('/credits',credit)
        other=await self.credit_command('2.00');await self.ledger('/credits',other,409)
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        response=await self.client.get(f'/api/inventory/workflows/supplier-ledger/{self.c}',params={'branch_id':str(self.b)},headers={'Authorization':'Bearer '+denied});self.assertEqual(response.status_code,403)
        await self.ledger('/credits',{**other,'company_id':str(uuid4())},403)
    async def test_application_failure_after_flush_rolls_back_every_row_and_retry_is_original(self):
        invoice,credit=await self.pair();body=self.application(invoice,credit,'1.00');finish=SupplierService.finish
        async def failed(service,*args,**kwargs):await service.db.flush();raise RuntimeError('synthetic supplier proof failure')
        with patch.object(SupplierService,'finish',new=failed):await self.ledger('/applications',body,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Applied).where(Applied.company_id==self.c))).scalar_one(),0)
        await self.ledger('/applications',body)
    async def test_independent_competing_and_duplicate_applications_preserve_both_budgets(self):
        invoice,credit=await self.pair();body=self.application(invoice,credit,'2.00');await self.db.commit();await self.transaction.commit()
        async def apply(data):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await SupplierService(db,actor).apply(ApplicationInput(**data))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(apply(body),apply(body)),15);self.assertTrue(all(isinstance(v,dict) for v in values),str(values));self.assertEqual(values[0],values[1])
        competing=[self.application(invoice,credit,'1.00'),self.application(invoice,credit,'1.00')]
        values=await asyncio.wait_for(asyncio.gather(*(apply(v) for v in competing)),15)
        self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values))
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(func.sum(Applied.amount_original)).where(Applied.company_id==self.c))).scalar_one(),D('3.00'))

    async def test_disabled_new_writes_recover_original_and_cancel_fence(self):
        from app.core.config import get_settings
        settings=get_settings()
        invoice,credit=await self.pair();body=self.application(invoice,credit,'1.00')
        original=await self.ledger('/applications',body)
        with patch.object(settings,'purchase_terms_mode','disabled'):
            self.assertEqual(await self.ledger('/applications',body),original)
            await self.ledger('/applications',self.application(invoice,credit,'1.00'),503)
            await self.post('/purchase-orders/v2',{**self.body,'request_id':str(uuid4())},503)
        pending=self.application(invoice,credit,'1.00')
        cancel={'company_id':str(self.c),'request_id':pending['request_id'],'original_kind':'supplier_application','original_payload':pending,'reason':'Synthetic cancellation'}
        response=await self.client.post(f"/api/inventory/workflows/commands/{pending['request_id']}/cancel",json=cancel);self.assertEqual(response.status_code,200,response.text)
        await self.ledger('/applications',pending,409)
        recovery={**cancel,'request_id':body['request_id'],'original_payload':body}
        response=await self.client.post(f"/api/inventory/workflows/commands/{body['request_id']}/cancel",json=recovery)
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['result'],original)

    async def test_frozen_four_place_partial_credit_final_residual_and_scope(self):
        await self.seed(foreign=True)
        invoice_body=await self.invoice_command();invoice_body.update(amount_original='3.0003',expected_amount_base='1.00')
        invoice=await self.ledger('/invoices',invoice_body)
        credit_body=await self.credit_command();credit_body.update(amount_original='1.0001',expected_amount_base='.33')
        credit=await self.ledger('/credits',credit_body)
        other=await self.credit_command();other.update(amount_original='2.0002',expected_amount_base='.67')
        final=await self.ledger('/credits',other)
        currency=await self.db.get(fixtures.CompanyCurrency,self.currency_id);currency.active=False;currency.decimal_places=0;await self.db.commit()
        first=self.application(invoice,credit,'.3333');first.update(expected_credit_base='.11',expected_invoice_base='.11')
        second=self.application(invoice,credit,'.6668');second.update(expected_credit_base='.22',expected_invoice_base='.22')
        last=self.application(invoice,final,'2.0002');last.update(expected_credit_base='.67',expected_invoice_base='.67')
        for body in [first,second,last]:await self.ledger('/applications',body)
        used=(await self.db.execute(select(func.sum(Applied.amount_original),func.sum(Applied.credit_base),func.sum(Applied.invoice_base)).where(Applied.company_id==self.c))).one()
        self.assertEqual(tuple(used),(D('3.0003'),D('1.00'),D('1.00')))
        await self.ledger('/applications',{**last,'request_id':str(uuid4()),'branch_id':str(uuid4())},404)
        self.assertEqual(await self.stock(),100)

    async def test_independent_credit_acknowledgements_and_duplicate_invoices(self):
        await self.seed();invoice_body=await self.invoice_command();credits=[await self.credit_command('2.00'),await self.credit_command('2.00')]
        await self.db.commit();await self.transaction.commit()
        async def acknowledge(body,kind):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await SupplierService(db,actor).acknowledge((InvoiceInput if kind=='invoice' else CreditInput)(**body),kind)
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(acknowledge(invoice_body,'invoice'),acknowledge(invoice_body,'invoice')),15)
        self.assertTrue(all(isinstance(v,dict) for v in values),str(values));self.assertEqual(values[0],values[1])
        values=await asyncio.wait_for(asyncio.gather(*(acknowledge(body,'credit') for body in credits)),15)
        self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values))
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(func.sum(Entry.amount_original)).where(Entry.company_id==self.c,Entry.kind=='credit'))).scalar_one(),D('2.00'))

    async def test_immutable_purchasing_documents_preserve_source_and_original_output(self):
        invoice,credit=await self.pair()
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic purchasing review'},{'kind':'items'},{'kind':'totals'}]})
        documents=[]
        for kind,key in [('purchase_order',self.po),('supplier_receipt',self.receipt_id),('supplier_return',self.return_id),('supplier_invoice',invoice['id']),('supplier_credit',credit['id'])]:
            document=await self.post('/documents',{'template_id':template['id'],'source_kind':kind,'source_id':key});documents.append(document)
            self.assertIn('PAYMENT',document['payload']['source_snapshot']['notice'].upper())
        original=documents[-1];output=await self.post('/outputs',{'document_id':original['id'],'format':'pdf'})
        url=f"/api/inventory/workflows/outputs/{self.c}/{output['id']}/download"
        before=await self.client.get(url);self.assertEqual(before.status_code,200,before.text);self.assertTrue(before.content.startswith(b'%PDF'))
        applied=await self.ledger('/applications',self.application(invoice,credit,'3.45'))
        application_doc=await self.post('/documents',{'template_id':template['id'],'source_kind':'supplier_application','source_id':applied['id']})
        self.assertEqual(application_doc['payload']['source_snapshot']['totals']['Payment moved'],'No')
        await self.post('/templates',{'previous_id':template['id'],'paper':'A4','blocks':[{'kind':'title','text':'New synthetic version'}]})
        self.assertEqual((await self.client.get(f"/api/inventory/workflows/documents/{self.c}/{original['id']}/html")).text,original['payload']['html'])
        self.assertEqual((await self.client.get(url)).content,before.content)
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        for path in [url,f"/api/inventory/workflows/documents/{self.c}/{original['id']}/html"]:
            r=await self.client.get(path,headers={'Authorization':'Bearer '+denied});self.assertEqual(r.status_code,403,r.text)
        self.assertEqual(await self.stock(),100)

    async def test_result_proof_mismatch_and_current_role_rollback_all_ledger_effects(self):
        await self.seed();body=await self.invoice_command();original=SupplierService.finish
        # A real commit boundary is required to exercise deferred SQL proof guards.
        await self.db.commit();await self.transaction.commit()
        async def corrupt(service,data,kind,row,proof,result=None):
            result=service.view(row);result['payload']={**result['payload'],'amount_original':'999.99'}
            return await original(service,data,kind,row,proof,result)
        with patch.object(SupplierService,'finish',new=corrupt):await self.ledger('/invoices',body,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Entry).where(Entry.company_id==self.c))).scalar_one(),0)
        invoice=await self.ledger('/invoices',body);credit=await self.ledger('/credits',await self.credit_command())
        user=await self.db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role='owner',user=user,authenticated_session_version=user.session_version)
        user.role='cashier';await self.db.commit()
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as denied:await SupplierService(self.db,actor).apply(ApplicationInput(**self.application(invoice,credit,'1.00')))
        self.assertEqual(denied.exception.status_code,403)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Applied).where(Applied.company_id==self.c))).scalar_one(),0)
        self.assertEqual(await self.stock(),100)

    async def test_private_evidence_limits_duplicate_identity_and_untrusted_bytes(self):
        await self.seed();raw=b'<script>untrusted supplier attachment</script>'
        data={'branch_id':str(self.b),'supplier_id':self.supplier,'purpose':'invoice','content_type':'text/plain','data_base64':base64.b64encode(raw).decode()}
        first=await self.ledger('/evidence',data);again=await self.ledger('/evidence',data);self.assertEqual(first['id'],again['id'])
        self.assertNotIn('data_base64',again['payload'])
        await self.ledger('/evidence',{**data,'data_base64':'!!!!'},422)
        await self.ledger('/evidence',{**data,'data_base64':base64.b64encode(b'x'*524289).decode()},413)
        await self.ledger('/evidence',{**data,'data_base64':'A'*720004},413)
        await self.ledger('/evidence',{**data,'company_id':str(uuid4())},403)
        await self.ledger('/evidence',{**data,'branch_id':str(uuid4())},404)
        await self.ledger('/evidence',{**data,'content_type':'text/html'},422)
        r=await self.client.get(f"/api/inventory/workflows/{self.c}/{first['id']}");self.assertEqual(r.status_code,200,r.text);self.assertNotIn('data_base64',r.json()['payload'])

    async def test_read_only_supplier_reviews_reserve_nothing_and_recheck_actual_post(self):
        await self.seed();body=await self.invoice_command()
        before=(await self.db.execute(select(func.count()).select_from(WorkflowCommand).where(WorkflowCommand.company_id==self.c))).scalar_one()
        quote=await self.ledger('/invoices/review',{**body,'expected_amount_base':'0'})
        self.assertTrue(quote['review_only']);self.assertTrue(quote['reserves_nothing']);self.assertEqual(quote['expected_amount_base'],'3.45')
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowCommand).where(WorkflowCommand.company_id==self.c))).scalar_one(),before)
        invoice=await self.ledger('/invoices',body);credit_body=await self.credit_command()
        quote=await self.ledger('/credits/review',{**credit_body,'expected_amount_base':'0'});self.assertEqual(quote['expected_amount_base'],'3.45')
        credit=await self.ledger('/credits',credit_body);application=self.application(invoice,credit,'3.45')
        quote=await self.ledger('/applications/review',{**application,'expected_credit_base':'0','expected_invoice_base':'0'});self.assertEqual(quote['expected_credit_base'],'3.45')
        await self.ledger('/applications',self.application(invoice,credit,'1.00'))
        await self.ledger('/applications',application,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(application['request_id'])))
        from app.core.config import get_settings
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):await self.ledger('/applications/review',self.application(invoice,credit,'1.00'),503)
