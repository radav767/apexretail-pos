"""Actual partial invoice capacities/variances, immutable proof, credits and races."""
import asyncio,unittest
from uuid import uuid4,UUID
from decimal import Decimal as D
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import SupplierInvoiceV2 as Invoice,SupplierInvoiceMatch as Match,SupplierApplicationV2 as Applied,WorkflowCommand,WorkflowRecord,User,CompanyCurrency,InventoryMovement,CompanySubscription
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.workflows.invoice_matching import InvoiceServiceV2,InvoiceInputV2,ApplicationInputV2
from app.workflows.supplier_ledger import SupplierService,InvoiceInput
import test_phase11_supplier_ledger as fixtures

class InvoiceMatchingTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SupplierLedgerTests.asyncSetUp
    cleanup=fixtures.SupplierLedgerTests.cleanup
    post=fixtures.SupplierLedgerTests.post
    stock=fixtures.SupplierLedgerTests.stock
    draft=fixtures.SupplierLedgerTests.draft
    seed=fixtures.SupplierLedgerTests.seed
    evidence=fixtures.SupplierLedgerTests.evidence
    ledger=fixtures.SupplierLedgerTests.ledger
    invoice_command=fixtures.SupplierLedgerTests.invoice_command
    credit_command=fixtures.SupplierLedgerTests.credit_command
    application=fixtures.SupplierLedgerTests.application
    async def request(self,path,data,status=200):
        r=await self.client.post('/api/inventory/workflows/supplier-matching'+path,json=data);self.assertEqual(r.status_code,status,r.text);return r
    async def invoice(self,quantity='1',net='1.00',tax='.15',reason='',reviewed=False):
        evidence=await self.evidence('invoice')
        return {'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'po_id':self.po,'contract_version':'supplier-invoice-v2','reference':'SYN-PARTIAL-'+uuid4().hex,'issued_on':'2026-11-30','evidence_id':evidence['id'],'evidence_sha256':evidence['payload']['sha256'],'document_reviewed':True,'amount_original':str(D(net)+D(tax)),'expected_amount_base':'0','expected_review_sha256':'0'*64,'matches':[{'receipt_id':self.receipt_id,'line_id':self.line,'quantity':quantity,'actual_net_original':net,'actual_tax_original':tax,'tax_treatment':'supplier-stated-net-and-tax','variance_reason':reason,'variance_reviewed':reviewed}]}
    async def reviewed(self,body):
        r=(await self.request('/invoices/review',body)).json();self.assertTrue(r['reserves_nothing']);self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        from app.workflows.invoice_matching import converted
        original=r['snapshot'];direct=converted(D(original['amount_original']),D(original['exchange_rate_snapshot']))
        self.assertEqual(D(r['independently_rounded_conversion_base']),direct);self.assertEqual(D(r['source_allocation_rounding_difference_base']),D(original['amount_base'])-direct)
        return {**body,'expected_review_sha256':r['review_sha256'],'expected_amount_base':r['snapshot']['amount_base']}
    async def applied(self,invoice,credit,amount,contract='v2'):
        body={'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'supplier_id':self.supplier,'contract_version':'supplier-application-v2','invoice_contract':contract,'credit_id':credit['id'],'invoice_id':invoice['id'],'amount_original':amount,'expected_credit_base':'0','expected_invoice_base':'0'}
        quote=(await self.request('/applications/review',body)).json();body.update(expected_credit_base=quote['expected_credit_base'],expected_invoice_base=quote['expected_invoice_base']);return body
    async def test_partial_final_slices_apply_credits_and_exact_recovery_without_stock(self):
        await self.seed();before=await self.stock();results=[]
        for _ in range(3):
            body=await self.reviewed(await self.invoice());a=await self.request('/invoices',body);b=await self.request('/invoices',body);self.assertEqual(a.content,b.content);results.append(a.json())
        self.assertEqual(sum((D(r['payload']['amount_original']) for r in results),D(0)),D('3.45'))
        self.assertEqual((await self.db.execute(select(func.sum(Match.quantity)).join(Invoice,Invoice.id==Match.invoice_id).where(Invoice.company_id==self.c))).scalar_one(),D(3))
        await self.request('/invoices/review',await self.invoice(),409)
        await self.ledger('/invoices',await self.invoice_command(),409)
        credit=await self.ledger('/credits',await self.credit_command())
        for invoice in results:
            application=await self.applied(invoice,credit,'1.15');one=await self.request('/applications',application);two=await self.request('/applications',application);self.assertEqual(one.content,two.content)
        report=await self.client.get(f'/api/inventory/workflows/supplier-ledger/{self.c}',params={'branch_id':str(self.b)});self.assertEqual(report.status_code,200,report.text);self.assertEqual(len(report.json()['entries']),4);self.assertTrue(all(D(r['remaining_original'])==0 for r in report.json()['entries']))
        await self.ledger('/applications',self.application(results[0],credit,'.01'),409)
        from app.core.config import get_settings
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):self.assertEqual((await self.request('/invoices',body)).json(),results[-1]);await self.request('/invoices',{**body,'request_id':str(uuid4())},402)
        self.assertEqual(await self.stock(),before);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),2)
    async def test_explicit_variance_signed_foreign_residuals_and_frozen_source(self):
        await self.seed(foreign=True);records=[]
        for net in ['.9851','1.0151','1.0001']:
            body=await self.invoice(net=net,tax='0',reason='Synthetic supplier-stated price variance',reviewed=True)
            if net!='1.0001':await self.request('/invoices/review',{**body,'matches':[{**body['matches'][0],'variance_reviewed':False}]},409)
            body=await self.reviewed(body);records.append((await self.request('/invoices',body)).json())
        self.assertEqual([r['payload']['amount_base'] for r in records],['0.32','0.35','0.33'])
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic original conversion disclosure'},{'kind':'totals'}]})
        document=await self.post('/documents',{'template_id':template['id'],'source_kind':'supplier_invoice_v2','source_id':records[0]['id']})
        totals=document['payload']['source_snapshot']['totals'];self.assertEqual(totals['Independently rounded supplied conversion base'],'0.33');self.assertEqual(totals['Source allocation rounding difference base'],'-0.01')
        self.assertEqual(sum((D(r['payload']['matches'][0]['variance']['gross_original']) for r in records),D(0)),0)
        currency=await self.db.get(CompanyCurrency,self.currency_id);currency.active=False;currency.decimal_places=0;await self.db.commit()
        note=await self.credit_command();note.update(amount_original='3.0003',expected_amount_base='1.00');credit=await self.ledger('/credits',note)
        for invoice in records:await self.request('/applications',await self.applied(invoice,credit,invoice['payload']['amount_original']))
        self.assertEqual((await self.db.execute(select(func.sum(Applied.credit_base),func.sum(Applied.invoice_base),func.sum(Applied.variance_base)).where(Applied.company_id==self.c))).one(),(D('1.00'),D('1.00'),D(0)))
        self.assertEqual(await self.stock(),100)
    async def test_post_flush_failure_rolls_back_all_capacity_and_original_request(self):
        await self.seed();body=await self.reviewed(await self.invoice())
        async def failed(service,*args,**kwargs):await service.db.flush();raise RuntimeError('Synthetic matching proof failure')
        with patch.object(InvoiceServiceV2,'finish',new=failed):await self.request('/invoices',body,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Invoice).where(Invoice.company_id==self.c))).scalar_one(),0)
        self.assertEqual((await self.request('/invoices',body)).status_code,200)
    async def test_independent_duplicate_and_competing_partial_matching(self):
        await self.seed();first=await self.reviewed(await self.invoice(quantity='2',net='2',tax='.30'));second=await self.reviewed(await self.invoice(quantity='2',net='2',tax='.30'));await self.db.commit();await self.transaction.commit()
        async def acknowledge(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await InvoiceServiceV2(db,actor).acknowledge_v2(InvoiceInputV2(**body))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(acknowledge(first),acknowledge(first)),20);self.assertTrue(all(isinstance(v,dict) for v in values),str(values));self.assertEqual(values[0],values[1])
        rejected=await acknowledge(second);self.assertEqual(rejected.status_code,409,str(rejected))
        async with AsyncSession(self.engine) as db:self.assertEqual((await db.execute(select(func.sum(Match.quantity)).join(Invoice,Invoice.id==Match.invoice_id).where(Invoice.company_id==self.c))).scalar_one(),D(2))
    async def test_tenant_role_and_source_document_and_precision_rejected(self):
        await self.seed();body=await self.invoice();await self.request('/invoices/review',{**body,'company_id':str(uuid4())},403)
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        r=await self.client.post('/api/inventory/workflows/supplier-matching/invoices/review',json=body,headers={'Authorization':'Bearer '+denied});self.assertEqual(r.status_code,403,r.text)
        await self.request('/invoices/review',{**body,'evidence_sha256':'0'*64},403)
        await self.request('/invoices/review',{**body,'matches':[{**body['matches'][0],'actual_net_original':'1.001'}]},422)
        valid=await self.reviewed(body);valid['expected_review_sha256']='0'*64;await self.request('/invoices',valid,409)

    async def test_legacy_applications_remain_immutable_then_combined_contract_adoption(self):
        await self.seed();legacy_invoice=await self.ledger('/invoices',await self.invoice_command());credit=await self.ledger('/credits',await self.credit_command())
        old=self.application(legacy_invoice,credit,'.60');original=await self.ledger('/applications',old)
        po=await self.post('/purchase-orders/v2',{**self.body,'request_id':str(uuid4())});self.po=po['id'];po=await self.post(f'/purchase-orders/{self.po}/approve',{'version':po['version']});receipt=await self.post(f'/purchase-orders/{self.po}/receive',{'version':po['version'],'reference':'SYN-NEW-PAYABLE','lines':[{'line_id':self.line,'quantity':'3'}]});self.receipt_id=receipt['request_id']
        invoice=(await self.request('/invoices',await self.reviewed(await self.invoice()))).json()
        await self.request('/applications',await self.applied(invoice,credit,'.55'))
        self.assertEqual(await self.ledger('/applications',old),original)
        await self.ledger('/applications',self.application(legacy_invoice,credit,'.01'),409)
        await self.request('/applications',await self.applied(legacy_invoice,credit,'.45','legacy'))
        report=(await self.client.get(f'/api/inventory/workflows/supplier-ledger/{self.c}',params={'branch_id':str(self.b)})).json();rows={r['id']:r for r in report['entries']}
        self.assertEqual(D(rows[credit['id']]['remaining_original']),D('1.85'));self.assertEqual(D(rows[legacy_invoice['id']]['remaining_original']),D('2.40'));self.assertEqual(D(rows[invoice['id']]['remaining_original']),D('.60'))

    async def test_corrupt_result_proof_rejected_at_real_commit_and_retry_recovers(self):
        await self.seed();body=await self.reviewed(await self.invoice());await self.db.commit();await self.transaction.commit();finish=InvoiceServiceV2.finish
        async def corrupt(service,data,kind,row,proof,result=None):
            value=service.view(row);value['payload']={**value['payload'],'amount_original':'999.99'};return await finish(service,data,kind,row,proof,value)
        with patch.object(InvoiceServiceV2,'finish',new=corrupt):await self.request('/invoices',body,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(Invoice).where(Invoice.company_id==self.c))).scalar_one(),0)
        await self.request('/invoices',body)

    async def test_new_partial_and_legacy_whole_receipt_race_has_one_capacity_owner(self):
        await self.seed();new=await self.reviewed(await self.invoice());old=await self.invoice_command();await self.db.commit();await self.transaction.commit()
        async def action(version):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await (InvoiceServiceV2(db,actor).acknowledge_v2(InvoiceInputV2(**new)) if version==2 else SupplierService(db,actor).acknowledge(InvoiceInput(**old),'invoice'))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(action(1),action(2)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values));self.assertEqual(next(v for v in values if not isinstance(v,dict)).status_code,409)

    async def test_role_and_revocation_during_matching_leave_no_payable_or_proof(self):
        from sqlalchemy import update
        await self.seed();body=await self.reviewed(await self.invoice());await self.db.commit();await self.transaction.commit();quote=InvoiceServiceV2.quote
        for role_change in [True,False]:
            entered=asyncio.Event();release=asyncio.Event()
            async def paused(service,data):
                value=await quote(service,data);entered.set();await release.wait();return value
            async def write():
                async with AsyncSession(self.engine,expire_on_commit=False) as db:
                    user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                    try:return await InvoiceServiceV2(db,actor).acknowledge_v2(InvoiceInputV2(**body))
                    except Exception as error:return error
            with patch.object(InvoiceServiceV2,'quote',new=paused):
                task=asyncio.create_task(write());await asyncio.wait_for(entered.wait(),10)
                async with AsyncSession(self.engine) as db:await db.execute(update(User).where(User.id==self.u).values(**({'role':'cashier'} if role_change else {'session_version':User.session_version+1})));await db.commit()
                release.set();result=await asyncio.wait_for(task,15)
            self.assertEqual(result.status_code,403 if role_change else 401,str(result))
            if role_change:
                async with AsyncSession(self.engine) as db:await db.execute(update(User).where(User.id==self.u).values(role='owner'));await db.commit()
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual(await self.stock(),100)

    async def test_versioned_pending_cancellation_fences_original_and_document_bytes_freeze(self):
        await self.seed();pending=await self.reviewed(await self.invoice());cancel={'company_id':str(self.c),'request_id':pending['request_id'],'original_kind':'supplier_invoice_v2','original_payload':pending,'reason':'Synthetic matching cancellation'}
        r=await self.client.post('/api/inventory/workflows/commands/'+pending['request_id']+'/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text);await self.request('/invoices',pending,409)
        first=(await self.request('/invoices',await self.reviewed(await self.invoice()))).json()
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic invoice matching record'},{'kind':'items'},{'kind':'totals'}]})
        doc=await self.post('/documents',{'template_id':template['id'],'source_kind':'supplier_invoice_v2','source_id':first['id']});self.assertIn('matched gross_original',doc['payload']['html']);output=await self.post('/outputs',{'document_id':doc['id'],'format':'pdf'})
        url=f"/api/inventory/workflows/outputs/{self.c}/{output['id']}/download";before=await self.client.get(url);self.assertEqual(before.status_code,200,before.text)
        await self.request('/invoices',await self.reviewed(await self.invoice()))
        self.assertEqual((await self.client.get(url)).content,before.content);self.assertEqual((await self.client.get(f"/api/inventory/workflows/documents/{self.c}/{doc['id']}/html")).text,doc['payload']['html'])

    async def test_independent_duplicate_and_competing_v2_applications_share_original_caps(self):
        await self.seed();invoice=(await self.request('/invoices',await self.reviewed(await self.invoice(quantity='3',net='3',tax='.45')))).json();credit=await self.ledger('/credits',await self.credit_command());body=await self.applied(invoice,credit,'2.00');await self.db.commit();await self.transaction.commit()
        async def apply(data):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await InvoiceServiceV2(db,actor).apply_v2(ApplicationInputV2(**data))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(apply(body),apply(body)),20);self.assertTrue(all(isinstance(v,dict) for v in values),str(values));self.assertEqual(values[0],values[1])
        bodies=[await self.applied(invoice,credit,'1.00'),await self.applied(invoice,credit,'1.00')]
        values=await asyncio.wait_for(asyncio.gather(*(apply(b) for b in bodies)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values))
        async with AsyncSession(self.engine) as db:self.assertEqual((await db.execute(select(func.sum(Applied.amount_original),func.sum(Applied.credit_base),func.sum(Applied.invoice_base)).where(Applied.company_id==self.c))).one(),(D(3),D(3),D(3)))

    async def test_legacy_and_v2_application_race_cannot_double_consume_credit_or_payable(self):
        from app.workflows.supplier_ledger import ApplicationInput
        await self.seed();invoice=await self.ledger('/invoices',await self.invoice_command());credit=await self.ledger('/credits',await self.credit_command());new=await self.applied(invoice,credit,'2.00','legacy');old=self.application(invoice,credit,'2.00');await self.db.commit();await self.transaction.commit()
        async def action(version):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await (InvoiceServiceV2(db,actor).apply_v2(ApplicationInputV2(**new)) if version==2 else SupplierService(db,actor).apply(ApplicationInput(**old)))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(action(1),action(2)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values));self.assertEqual(next(v for v in values if not isinstance(v,dict)).status_code,409)

    async def test_incorrect_stock_provenance_cannot_commit_even_with_matching_review_digest(self):
        await self.seed();await self.db.commit();await self.transaction.commit();quote=InvoiceServiceV2.quote
        async def corrupt(service,data):
            result=await quote(service,data);result['matches'][0]['movement_unit_cost']='999.99';return result
        with patch.object(InvoiceServiceV2,'quote',new=corrupt):
            body=await self.reviewed(await self.invoice());await self.request('/invoices',body,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        cancel={'company_id':str(self.c),'request_id':body['request_id'],'original_kind':'supplier_invoice_v2','original_payload':body,'reason':'Review faulty original stock-provenance quote'}
        r=await self.client.post('/api/inventory/workflows/commands/'+body['request_id']+'/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text)
        fresh=await self.reviewed({**body,'request_id':str(uuid4())});await self.request('/invoices',fresh);self.assertEqual(await self.stock(),100)

    async def test_subscription_expiry_while_matching_blocks_new_acknowledgement(self):
        from sqlalchemy import update
        await self.seed();body=await self.reviewed(await self.invoice());await self.request('/invoices/review',{**body,'reference':'X'*720001},413)
        await self.db.commit();await self.transaction.commit();quote=InvoiceServiceV2.quote;entered=asyncio.Event();release=asyncio.Event()
        async def paused(service,data):
            result=await quote(service,data);entered.set();await release.wait();return result
        async def write():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await InvoiceServiceV2(db,actor).acknowledge_v2(InvoiceInputV2(**body))
                except Exception as error:return error
        with patch.object(InvoiceServiceV2,'quote',new=paused):
            task=asyncio.create_task(write());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:await db.execute(update(CompanySubscription).where(CompanySubscription.company_id==self.c).values(status='expired'));await db.commit()
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,402,str(result));self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual(await self.stock(),100)

    async def test_original_proof_does_not_transfer_actor_branch_or_register(self):
        from datetime import datetime,timezone
        from fastapi import HTTPException
        from app.employees.permissions import normalize_permissions
        await self.seed();body=await self.reviewed(await self.invoice());await self.request('/invoices',body)
        employee=self.employee;employee.role='administrator';employee.permissions=normalize_permissions('administrator',{'product_costs_view':True});await self.db.commit();await self.db.refresh(self.session)
        actor=AuthActor(actor_type='employee',company_id=self.c,role=employee.role,employee=employee,permissions=employee.permissions,pos_session=self.session,authenticated_session_version=employee.session_version)
        with self.assertRaises(HTTPException) as denied:await InvoiceServiceV2(self.db,actor).acknowledge_v2(InvoiceInputV2(**body))
        self.assertEqual(denied.exception.status_code,403)
        await self.request('/invoices/review',{**body,'request_id':str(uuid4()),'branch_id':str(uuid4())},404)
        # An independently authorized administrator can post a distinct source slice,
        # but cannot recover it through a different register assignment or revoked session.
        fresh=await self.reviewed(await self.invoice());await self.db.refresh(employee);await self.db.refresh(self.session);saved=await InvoiceServiceV2(self.db,actor).acknowledge_v2(InvoiceInputV2(**fresh));self.assertEqual(saved['payload']['amount_original'],'1.15')
        await self.db.refresh(self.device);self.device.assignment_revision+=1;await self.db.commit()
        with self.assertRaises(HTTPException) as denied:await InvoiceServiceV2(self.db,actor).acknowledge_v2(InvoiceInputV2(**fresh))
        self.assertEqual(denied.exception.status_code,403)
        await self.db.refresh(self.session);await self.db.refresh(employee);self.session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
        with self.assertRaises(HTTPException) as denied:await InvoiceServiceV2(self.db,actor).acknowledge_v2(InvoiceInputV2(**fresh))
        self.assertEqual(denied.exception.status_code,401);self.assertEqual(await self.stock(),100)

    async def test_v2_application_flush_failure_and_corrupted_proof_cannot_consume_credit(self):
        await self.seed();invoice=(await self.request('/invoices',await self.reviewed(await self.invoice(quantity='3',net='3',tax='.45')))).json();credit=await self.ledger('/credits',await self.credit_command());first=await self.applied(invoice,credit,'1.00');await self.db.commit();await self.transaction.commit();finish=InvoiceServiceV2.finish
        async def failed(service,*args,**kwargs):await service.db.flush();raise RuntimeError('Synthetic combined application response failure')
        with patch.object(InvoiceServiceV2,'finish',new=failed):await self.request('/applications',first,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(first['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(Applied).where(Applied.company_id==self.c))).scalar_one(),0)
        await self.request('/applications',first)
        final=await self.applied(invoice,credit,'2.45')
        async def corrupt(service,data,kind,row,proof,result=None):
            value=service.view(row);value['payload']={**value['payload'],'payment_moved':True};return await finish(service,data,kind,row,proof,value)
        with patch.object(InvoiceServiceV2,'finish',new=corrupt):await self.request('/applications',final,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(final['request_id'])));self.assertEqual((await self.db.execute(select(func.sum(Applied.amount_original)).where(Applied.company_id==self.c))).scalar_one(),D('1.00'))
        committed=await self.request('/applications',final);retry=await self.request('/applications',final);self.assertEqual(committed.content,retry.content);self.assertFalse(committed.json()['payload']['payment_moved']);self.assertEqual(await self.stock(),100)
