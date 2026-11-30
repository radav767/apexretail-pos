"""Actual API and independent transactions; drafts/approval never own stock or credits."""
import asyncio,unittest
from datetime import datetime,timezone
from uuid import uuid4,UUID
from decimal import Decimal as D
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import WorkflowRecord,WorkflowCommand,InventoryMovement,User,SupplierLedgerEntry,CompanySubscription
from app.workflows.return_plans import ReturnPlanService,ReturnPlanInput
from app.workflows.procurement import ProcurementService
from app.workflows.schema import SupplierReturnInput,ReviewInput,VersionCommand
from app.auth.dependencies import AuthActor
import test_phase11_purchase_terms as fixtures

class ReturnPlanTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.PurchaseTermsTests.asyncSetUp
    cleanup=fixtures.PurchaseTermsTests.cleanup
    post=fixtures.PurchaseTermsTests.post
    stock=fixtures.PurchaseTermsTests.stock
    draft=fixtures.PurchaseTermsTests.draft
    async def seed(self):
        po=await self.draft();self.po=po['id'];po=await self.post(f'/purchase-orders/{self.po}/approve',{'version':po['version']})
        receipt=await self.post(f'/purchase-orders/{self.po}/receive',{'version':po['version'],'reference':'SYN-PLAN-GRN','lines':[{'line_id':self.line,'quantity':'3'}]})
        self.original={'company_id':str(self.c),'request_id':str(uuid4()),'receipt_id':receipt['request_id'],'line_id':self.line,'quantity':'2','reason':'Original synthetic return'}
    async def plan(self,original=None):
        r=await self.client.post('/api/inventory/workflows/return-plans',json={'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'po_id':self.po,'original':original or self.original});self.assertEqual(r.status_code,200,r.text);return r.json()
    async def transition(self,plan,action,status=200,**changes):
        body={'company_id':str(self.c),'request_id':str(uuid4()),'version':plan['version'],**({'reason':'Synthetic review/cancel evidence'} if action!='approve' else {}),**changes}
        r=await self.client.post('/api/inventory/workflows/return-plans/'+plan['id']+'/'+action,json=body);self.assertEqual(r.status_code,status,r.text);return r.json()
    async def raw(self,body=None,status=200):
        r=await self.client.post(f'/api/inventory/workflows/purchase-orders/{self.po}/returns',json=body or self.original);self.assertEqual(r.status_code,status,r.text);return r
    async def test_lifecycle_no_stock_no_credit_original_body_exact_post_and_recovery(self):
        await self.seed();await self.raw(status=409);plan=await self.plan();self.assertEqual(await self.stock(),103)
        await self.transition(plan,'approve',409)
        reviewed=await self.transition(plan,'review');approved=await self.transition(reviewed,'approve');self.assertEqual(await self.stock(),103)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(SupplierLedgerEntry).where(SupplierLedgerEntry.company_id==self.c))).scalar_one(),0)
        response=await self.raw();result=response.json();self.assertEqual(result['return_plan']['state'],'posted');self.assertEqual(await self.stock(),101)
        self.assertEqual((await self.raw()).json(),result)
        await self.transition(approved,'cancel',409)
        from app.core.config import get_settings
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):self.assertEqual((await self.raw()).json(),result)
    async def test_cancel_fences_delayed_original_and_never_reopens(self):
        await self.seed();plan=await self.plan();reviewed=await self.transition(plan,'review');approved=await self.transition(reviewed,'approve');cancelled=await self.transition(approved,'cancel')
        self.assertEqual(cancelled['state'],'cancelled');await self.raw(status=409);await self.transition(cancelled,'review',409);self.assertEqual(await self.stock(),103)
        r=await self.client.post('/api/inventory/workflows/return-plans',json={'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'po_id':self.po,'original':self.original});self.assertEqual(r.status_code,409,r.text)
    async def test_failure_after_stock_flush_rolls_back_plan_po_movement_and_request(self):
        await self.seed();plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve')
        async def failed(service,*args,**kwargs):await service.db.flush();raise RuntimeError('Synthetic return proof failure')
        with patch.object(ProcurementService,'finish',new=failed):await self.raw(status=500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.original['request_id'])));self.assertEqual(await self.stock(),103)
        row=await self.db.get(WorkflowRecord,UUID(plan['id']));self.assertEqual(row.state,'approved');await self.raw();self.assertEqual(await self.stock(),101)
    async def test_independent_cancel_post_race_has_one_terminal_owner(self):
        await self.seed();plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve');await self.db.commit();await self.transaction.commit()
        async def command(action):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:
                    if action=='post':return await ProcurementService(db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
                    return await ReturnPlanService(db,actor).transition(UUID(plan['id']),ReviewInput(company_id=self.c,request_id=uuid4(),version=plan['version'],reason='Synthetic concurrent cancellation'),'cancel')
                except Exception as error:return error
        results=await asyncio.wait_for(asyncio.gather(command('post'),command('cancel')),15);self.assertEqual(sum(isinstance(r,dict) for r in results),1,str(results))
        async with AsyncSession(self.engine) as db:
            row=await db.get(WorkflowRecord,UUID(plan['id']));self.assertIn(row.state,{'posted','cancelled'})
            count=(await db.execute(select(func.count()).select_from(WorkflowCommand).where(WorkflowCommand.request_id==UUID(self.original['request_id'])))).scalar_one();self.assertEqual(count,int(row.state=='posted'))
    async def test_current_revocation_tenant_and_mode_do_not_transfer_approval(self):
        await self.seed();plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve')
        await self.raw({**self.original,'company_id':str(uuid4())},403)
        user=await self.db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role='owner',user=user,authenticated_session_version=user.session_version)
        user.session_version+=1;await self.db.commit()
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as denied:await ProcurementService(self.db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
        self.assertEqual(denied.exception.status_code,401);self.assertEqual(await self.stock(),103)

    async def test_mixed_independent_receipt_return_credit_and_application_reconcile(self):
        from app.workflows.supplier_ledger import SupplierService,CreditInput,ApplicationInput
        from app.workflows.schema import ReceiveInput
        from app.models import SupplierCreditApplication
        from test_phase11_supplier_ledger import SupplierLedgerTests
        first=await self.draft();self.po=first['id'];self.supplier=first['payload']['supplier_id']
        body={**self.body,'request_id':str(uuid4()),'lines':[{**self.body['lines'][0],'quantity':'6'}]}
        po=await self.post('/purchase-orders/v2',body);self.po=po['id'];po=await self.post(f'/purchase-orders/{self.po}/approve',{'version':po['version']})
        received=await self.post(f'/purchase-orders/{self.po}/receive',{'version':po['version'],'reference':'SYN-MIX-FIRST','lines':[{'line_id':self.line,'quantity':'3'}]});self.receipt_id=received['request_id']
        self.original={'company_id':str(self.c),'request_id':str(uuid4()),'receipt_id':self.receipt_id,'line_id':self.line,'quantity':'1','reason':'Synthetic mixed initial return'}
        plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve');returned=(await self.raw()).json();self.return_id=returned['request_id']
        self.ledger=lambda path,values,status=200:SupplierLedgerTests.ledger(self,path,values,status)
        self.evidence=lambda purpose:SupplierLedgerTests.evidence(self,purpose)
        invoice_body=await SupplierLedgerTests.invoice_command(self);invoice=await self.ledger('/invoices',invoice_body)
        credit_body=await SupplierLedgerTests.credit_command(self,'.60');credit=await self.ledger('/credits',credit_body)
        next_credit=await SupplierLedgerTests.credit_command(self,'.55')
        application=SupplierLedgerTests.application(self,invoice,credit,'.60')
        self.original={**self.original,'request_id':str(uuid4()),'quantity':'2'}
        plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve')
        current=await self.db.get(WorkflowRecord,UUID(self.po));receiving={'company_id':str(self.c),'request_id':str(uuid4()),'version':current.version,'reference':'SYN-MIX-FINAL','lines':[{'line_id':self.line,'quantity':'3'}]}
        await self.db.commit();await self.transaction.commit()
        async def work(kind):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:
                    if kind=='receipt':return await ProcurementService(db,actor).receive(UUID(self.po),ReceiveInput(**receiving))
                    if kind=='return':return await ProcurementService(db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
                    if kind=='credit':return await SupplierService(db,actor).acknowledge(CreditInput(**next_credit),'credit')
                    return await SupplierService(db,actor).apply(ApplicationInput(**application))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(*(work(k) for k in ['receipt','return','credit','application'])),20)
        self.assertTrue(all(isinstance(v,dict) for v in values[1:]),str(values))
        if not isinstance(values[0],dict):
            self.assertEqual(values[0].status_code,409)
            # A stale uncommitted receipt needs explicit fencing and a reviewed replacement.
            cancel={'company_id':str(self.c),'request_id':receiving['request_id'],'original_kind':'po_receive','record_id':self.po,'original_payload':receiving,'reason':'Review concurrent PO version'}
            r=await self.client.post('/api/inventory/workflows/commands/'+receiving['request_id']+'/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text)
            await self.db.refresh(current);await self.post(f'/purchase-orders/{self.po}/receive',{**receiving,'request_id':str(uuid4()),'version':current.version})
        self.assertEqual(await self.stock(),103)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),4)
        self.assertEqual((await self.db.execute(select(func.sum(SupplierLedgerEntry.amount_original)).where(SupplierLedgerEntry.company_id==self.c,SupplierLedgerEntry.kind=='credit'))).scalar_one(),D('1.15'))
        self.assertEqual((await self.db.execute(select(func.sum(SupplierCreditApplication.amount_original)).where(SupplierCreditApplication.company_id==self.c))).scalar_one(),D('.60'))

    async def test_employee_draft_approval_does_not_transfer_actor_or_register(self):
        from app.employees.permissions import normalize_permissions
        from fastapi import HTTPException
        await self.seed()
        employee=self.employee;employee.permissions={**(employee.permissions or {}),'inventory_adjust':True,'product_costs_view':True};await self.db.commit()
        actor=AuthActor(actor_type='employee',company_id=self.c,role=employee.role,employee=employee,permissions=normalize_permissions(employee.role,employee.permissions),pos_session=self.session,authenticated_session_version=employee.session_version)
        draft=await ReturnPlanService(self.db,actor).create(ReturnPlanInput(company_id=self.c,request_id=uuid4(),branch_id=self.b,po_id=UUID(self.po),original=SupplierReturnInput(**self.original)))
        reviewed=await ReturnPlanService(self.db,actor).transition(UUID(draft['id']),ReviewInput(company_id=self.c,request_id=uuid4(),version=draft['version'],reason='Synthetic employee inspection'),'review')
        approved=await self.transition(reviewed,'approve')
        await self.raw(status=403) # Owner approval does not take over the employee posting identity.
        await self.db.refresh(self.device);self.device.assignment_revision+=1;await self.db.commit()
        await self.db.refresh(employee);await self.db.refresh(self.session)
        with self.assertRaises(HTTPException) as denied:await ProcurementService(self.db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
        self.assertEqual(denied.exception.status_code,403);self.assertEqual(await self.stock(),103)
        await self.db.refresh(self.session);self.session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
        await self.db.refresh(employee)
        with self.assertRaises(HTTPException) as denied:await ProcurementService(self.db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
        self.assertEqual(denied.exception.status_code,401)

    async def test_cancel_remains_available_after_expiry_and_mode_off(self):
        from app.core.config import get_settings
        await self.seed();plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve')
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):await self.raw(status=503)
        await self.raw({**self.original,'quantity':'1'},409)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):
            cancelled=await self.transition(plan,'cancel');self.assertEqual(cancelled['state'],'cancelled');await self.raw(status=409)
        self.assertEqual(await self.stock(),103)
