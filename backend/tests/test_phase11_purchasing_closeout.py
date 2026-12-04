"""New mixed-contract acceptance only; distinct connections and original stock proofs."""
import asyncio,unittest
from unittest.mock import patch
from decimal import Decimal as D
from uuid import UUID,uuid4
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User,WorkflowRecord,WorkflowCommand,InventoryMovement,SupplierLedgerEntry,SupplierInvoiceV2,SupplierInvoiceMatch,SupplierApplicationV2
from app.auth.dependencies import AuthActor
from app.workflows.procurement import ProcurementService
from app.workflows.invoice_matching import InvoiceServiceV2,InvoiceInputV2,ApplicationInputV2
from app.workflows.supplier_ledger import SupplierService,CreditInput
from app.workflows.schema import SupplierReturnInput,ReceiveInput
import test_phase11_invoice_matching as matching

class PurchasingCloseoutTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=matching.InvoiceMatchingTests.asyncSetUp
    cleanup=matching.InvoiceMatchingTests.cleanup
    post=matching.InvoiceMatchingTests.post
    stock=matching.InvoiceMatchingTests.stock
    draft=matching.InvoiceMatchingTests.draft
    evidence=matching.InvoiceMatchingTests.evidence
    ledger=matching.InvoiceMatchingTests.ledger
    credit_command=matching.InvoiceMatchingTests.credit_command
    invoice=matching.InvoiceMatchingTests.invoice
    reviewed=matching.InvoiceMatchingTests.reviewed
    request=matching.InvoiceMatchingTests.request
    applied=matching.InvoiceMatchingTests.applied
    async def mixed(self,fail_application):
        po=await self.draft();self.supplier=po['payload']['supplier_id']
        po=await self.post('/purchase-orders/v2',{**self.body,'request_id':str(uuid4()),'lines':[{**self.body['lines'][0],'quantity':'6'}]});self.po=po['id']
        po=await self.post(f'/purchase-orders/{self.po}/approve',{'version':po['version']})
        received=await self.post(f'/purchase-orders/{self.po}/receive',{'version':po['version'],'reference':'SYN-MIXED-FIRST','lines':[{'line_id':self.line,'quantity':'3'}]});self.receipt_id=received['request_id']
        returned=await self.post(f'/purchase-orders/{self.po}/returns',{'receipt_id':self.receipt_id,'line_id':self.line,'quantity':'1','reason':'Original synthetic return'});self.return_id=returned['request_id']
        first=(await self.request('/invoices',await self.reviewed(await self.invoice(quantity='2',net='2',tax='.30')))).json()
        credit=await self.ledger('/credits',await self.credit_command('.60'))
        partial=await self.reviewed(await self.invoice());next_credit=await self.credit_command('.55');application=await self.applied(first,credit,'.60')
        original={'company_id':str(self.c),'request_id':str(uuid4()),'receipt_id':self.receipt_id,'line_id':self.line,'quantity':'2','reason':'Synthetic remaining original return'}
        from test_phase11_procurement import ProcurementTests
        await ProcurementTests.prepare_return_plan(self,self.po,original)
        current=await self.db.get(WorkflowRecord,UUID(self.po));receipt={'company_id':str(self.c),'request_id':str(uuid4()),'version':current.version,'reference':'SYN-MIXED-FINAL','lines':[{'line_id':self.line,'quantity':'3'}]}
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic mixed original invoice'},{'kind':'items'},{'kind':'totals'}]})
        document=await self.post('/documents',{'template_id':template['id'],'source_kind':'supplier_invoice_v2','source_id':first['id']})
        output=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});url=f"/api/inventory/workflows/outputs/{self.c}/{output['id']}/download";pdf=await self.client.get(url);self.assertEqual(pdf.status_code,200)
        await self.db.commit();await self.transaction.commit();go=asyncio.Event();ready=0;all_ready=asyncio.Event();finish=InvoiceServiceV2.finish
        async def failing(service,data,*args,**kwargs):
            if str(data.request_id)==application['request_id']:
                await service.db.flush();raise RuntimeError('Synthetic mixed application failure after flush')
            return await finish(service,data,*args,**kwargs)
        async def action(kind):
            nonlocal ready
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                ready+=1
                if ready==8:all_ready.set()
                await go.wait()
                try:
                    if kind=='receipt':return await ProcurementService(db,actor).receive(UUID(self.po),ReceiveInput(**receipt))
                    if kind=='return':return await ProcurementService(db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**original))
                    if kind=='invoice':return await InvoiceServiceV2(db,actor).acknowledge_v2(InvoiceInputV2(**partial))
                    if kind=='credit':return await SupplierService(db,actor).acknowledge(CreditInput(**next_credit),'credit')
                    return await InvoiceServiceV2(db,actor).apply_v2(ApplicationInputV2(**application))
                except Exception as error:return error
        kinds=['receipt','return','invoice','invoice','credit','credit','application','application']
        with patch.object(InvoiceServiceV2,'finish',new=failing if fail_application else finish):
            tasks=[asyncio.create_task(action(k)) for k in kinds];await asyncio.wait_for(all_ready.wait(),15);go.set();values=await asyncio.wait_for(asyncio.gather(*tasks),30)
        self.assertTrue(all(isinstance(v,dict) for v in values[1:6]),str(values));self.assertEqual(values[2],values[3]);self.assertEqual(values[4],values[5])
        if fail_application:
            self.assertTrue(all(isinstance(v,RuntimeError) for v in values[6:]),str(values))
            self.assertIsNone(await self.db.get(WorkflowCommand,UUID(application['request_id'])))
            self.assertEqual((await self.db.execute(select(func.count()).select_from(SupplierApplicationV2).where(SupplierApplicationV2.company_id==self.c))).scalar_one(),0)
            await self.request('/applications',application)
        else:self.assertEqual(values[6],values[7]);self.assertTrue(isinstance(values[6],dict),str(values))
        if not isinstance(values[0],dict):
            self.assertEqual(values[0].status_code,409,str(values[0]))
            cancel={'company_id':str(self.c),'request_id':receipt['request_id'],'original_kind':'po_receive','record_id':self.po,'original_payload':receipt,'reason':'Explicit mixed-source version review'}
            r=await self.client.post('/api/inventory/workflows/commands/'+receipt['request_id']+'/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text)
            await self.db.refresh(current);await self.post(f'/purchase-orders/{self.po}/receive',{**receipt,'request_id':str(uuid4()),'version':current.version})
        self.assertEqual(await self.stock(),103)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),4)
        self.assertEqual((await self.db.execute(select(func.sum(SupplierInvoiceMatch.quantity)).join(SupplierInvoiceV2,SupplierInvoiceV2.id==SupplierInvoiceMatch.invoice_id).where(SupplierInvoiceV2.company_id==self.c))).scalar_one(),D(3))
        self.assertEqual((await self.db.execute(select(func.sum(SupplierLedgerEntry.amount_original)).where(SupplierLedgerEntry.company_id==self.c,SupplierLedgerEntry.kind=='credit'))).scalar_one(),D('1.15'))
        self.assertEqual((await self.db.execute(select(func.sum(SupplierApplicationV2.amount_original),func.sum(SupplierApplicationV2.credit_base),func.sum(SupplierApplicationV2.invoice_base)).where(SupplierApplicationV2.company_id==self.c))).one(),(D('.60'),D('.60'),D('.60')))
        balances=(await self.client.get(f'/api/inventory/workflows/supplier-ledger/{self.c}',params={'branch_id':str(self.b)})).json()['entries'];self.assertEqual(sum(D(r['remaining_original']) for r in balances if r['kind']=='supplier_credit'),D('.55'));self.assertEqual(sum(D(r['remaining_original']) for r in balances if r['kind']=='supplier_invoice_v2'),D('2.85'))
        self.assertEqual((await self.client.get(url)).content,pdf.content);saved=(await self.client.get(f"/api/inventory/workflows/{self.c}/{document['id']}")).json();self.assertEqual(saved['payload'],document['payload'])
        self.assertEqual((await self.request('/invoices',partial)).json(),values[2]);self.assertEqual((await self.ledger('/credits',next_credit)),values[4]);await self.request('/applications',application)
    async def test_mixed_independent_stock_partial_invoice_credit_duplicate_application(self):await self.mixed(False)
    async def test_mixed_independent_failure_rolls_back_only_application_and_preserves_sources(self):await self.mixed(True)
