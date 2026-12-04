"""Retired managed sessions cannot survive a domain/request/finalization wait."""
import asyncio,unittest
from datetime import datetime,timedelta,timezone
from uuid import uuid4,UUID
from unittest.mock import patch
from sqlalchemy import select,func,update,text
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User,BusinessSession,WorkflowCommand,WorkflowRecord,SupplierInvoiceV2
from app.auth.dependencies import AuthActor
from app.workflows.core import WorkflowService
from app.workflows.invoice_matching import InvoiceServiceV2,InvoiceInputV2
from app.workflows.procurement import ProcurementService
from app.workflows.schema import SupplierInput
import test_phase11_invoice_matching as fixtures

class ManagedSessionRaceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.InvoiceMatchingTests.asyncSetUp
    cleanup=fixtures.InvoiceMatchingTests.cleanup
    post=fixtures.InvoiceMatchingTests.post
    stock=fixtures.InvoiceMatchingTests.stock
    draft=fixtures.InvoiceMatchingTests.draft
    seed=fixtures.InvoiceMatchingTests.seed
    evidence=fixtures.InvoiceMatchingTests.evidence
    ledger=fixtures.InvoiceMatchingTests.ledger
    request=fixtures.InvoiceMatchingTests.request
    invoice=fixtures.InvoiceMatchingTests.invoice
    reviewed=fixtures.InvoiceMatchingTests.reviewed
    async def new_managed_session(self):
        user=await self.db.get(User,self.u);row=BusinessSession(user_id=self.u,company_id=self.c,session_version=user.session_version,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1));self.db.add(row);await self.db.commit();return row.id
    async def managed_actor(self,db,sid):
        user=await db.get(User,self.u);return AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,business_session_id=sid,authenticated_session_version=user.session_version)
    async def retire(self,sid):
        async with AsyncSession(self.engine) as db:
            before=(await db.get(User,self.u)).session_version;await db.execute(update(BusinessSession).where(BusinessSession.id==sid).values(revoked_at=datetime.now(timezone.utc)));await db.commit();self.assertEqual((await db.get(User,self.u)).session_version,before)
    async def write(self,sid,body):
        async with AsyncSession(self.engine,expire_on_commit=False) as db:
            try:return await InvoiceServiceV2(db,await self.managed_actor(db,sid)).acknowledge_v2(InvoiceInputV2(**body))
            except Exception as error:return error
    async def test_managed_retirement_during_invoice_domain_wait_rolls_back_original(self):
        await self.seed();body=await self.reviewed(await self.invoice());sid=await self.new_managed_session();await self.db.commit();await self.transaction.commit();quote=InvoiceServiceV2.quote;entered=asyncio.Event();release=asyncio.Event()
        async def paused(service,data):
            result=await quote(service,data);entered.set();await release.wait();return result
        with patch.object(InvoiceServiceV2,'quote',new=paused):
            task=asyncio.create_task(self.write(sid,body));await asyncio.wait_for(entered.wait(),10);await self.retire(sid);release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual(await self.stock(),100)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(SupplierInvoiceV2).where(SupplierInvoiceV2.company_id==self.c))).scalar_one(),0)
        fresh=await self.new_managed_session();retried=await self.write(fresh,body);self.assertIsInstance(retried,dict,str(retried));self.assertIsNotNone((await self.db.get(BusinessSession,sid,populate_existing=True)).revoked_at)
    async def test_managed_retirement_during_command_wait_denies_even_committed_replay(self):
        await self.seed();body=await self.reviewed(await self.invoice());sid=await self.new_managed_session();await self.db.commit();await self.transaction.commit();original=await self.write(sid,body);self.assertIsInstance(original,dict,str(original));entered=asyncio.Event();current=WorkflowService.current_context
        async def observed(service,*args):
            result=await current(service,*args);entered.set();return result
        async with AsyncSession(self.engine) as blocker:
            await blocker.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-workflow:'+body['request_id']})
            with patch.object(WorkflowService,'current_context',new=observed):
                task=asyncio.create_task(self.write(sid,body));await asyncio.wait_for(entered.wait(),10);await self.retire(sid);await blocker.rollback();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));fresh=await self.new_managed_session()
        from app.core.config import get_settings
        with patch.object(get_settings(),'purchase_terms_mode','disabled'):self.assertEqual(await self.write(fresh,body),original)
        self.assertIsNotNone((await self.db.get(BusinessSession,sid,populate_existing=True)).revoked_at);self.assertEqual(await self.stock(),100)
    async def test_managed_retirement_before_generic_finalization_leaves_no_record_or_proof(self):
        await self.seed();sid=await self.new_managed_session();await self.db.commit();await self.transaction.commit();body=SupplierInput(company_id=self.c,request_id=uuid4(),name='SYN-RETIRED-FINALIZATION',contact='Synthetic only');entered=asyncio.Event();release=asyncio.Event();finish=WorkflowService.finish
        async def paused(service,*args,**kwargs):entered.set();await release.wait();return await finish(service,*args,**kwargs)
        async def create(session_id):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await ProcurementService(db,await self.managed_actor(db,session_id)).supplier(body)
                except Exception as error:return error
        with patch.object(WorkflowService,'finish',new=paused):
            task=asyncio.create_task(create(sid));await asyncio.wait_for(entered.wait(),10);await self.retire(sid);release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertIsNone(await self.db.get(WorkflowCommand,body.request_id));self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.payload['name'].astext=='SYN-RETIRED-FINALIZATION'))).scalar_one(),0)
        fresh=await self.new_managed_session();self.assertIsInstance(await create(fresh),dict);self.assertIsNotNone((await self.db.get(BusinessSession,sid,populate_existing=True)).revoked_at)

    async def test_retirement_before_regular_sale_commit_keeps_stock_and_command_unposted(self):
        from app.sales.repository import SalesRepository
        from app.sales.service import SalesService
        from app.sales.schema import SaleCreate
        from app.models import SaleCommandReceipt,InventoryMovement
        await self.seed();sid=await self.new_managed_session();await self.db.commit();await self.transaction.commit();body=SaleCreate(company_id=self.c,branch_id=self.b,client_sale_id=uuid4(),payment_method='cash',amount_received='999.99',items=[{'product_id':self.p,'quantity':'1'}]);entered=asyncio.Event();release=asyncio.Event();save=SalesRepository.save_sale
        async def paused(repo,*args,**kwargs):entered.set();await release.wait();return await save(repo,*args,**kwargs)
        async def sale(session_id):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await SalesService(SalesRepository(db)).create_sale(body,actor=await self.managed_actor(db,session_id))
                except Exception as error:return error
        with patch.object(SalesRepository,'save_sale',new=paused):
            task=asyncio.create_task(sale(sid));await asyncio.wait_for(entered.wait(),15);await self.retire(sid);release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertEqual(await self.stock(),100);self.assertIsNone(await self.db.get(SaleCommandReceipt,body.client_sale_id))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),2)
        fresh=await self.new_managed_session();successful=await sale(fresh);self.assertFalse(isinstance(successful,Exception),str(successful));self.assertEqual(await self.stock(),99);self.assertIsNotNone((await self.db.get(BusinessSession,sid,populate_existing=True)).revoked_at)

    async def test_retirement_before_regular_grn_commit_rolls_back_balance_and_cost(self):
        from app.inventory.repository import InventoryRepository
        from app.inventory.service import InventoryService
        from app.inventory.schema import GRNCreate
        from app.models import InventoryMovement
        await self.seed();sid=await self.new_managed_session();await self.db.commit();await self.transaction.commit();body=GRNCreate(company_id=self.c,branch_id=self.b,product_id=self.p,quantity='1',unit_cost='1',reference='SYN-RETIRED-GRN');entered=asyncio.Event();release=asyncio.Event();save=InventoryRepository.apply_movement
        async def paused(repo,*args,**kwargs):entered.set();await release.wait();return await save(repo,*args,**kwargs)
        async def receive(session_id):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await InventoryService(InventoryRepository(db)).receive_stock(body,actor=await self.managed_actor(db,session_id))
                except Exception as error:return error
        with patch.object(InventoryRepository,'apply_movement',new=paused):
            task=asyncio.create_task(receive(sid));await asyncio.wait_for(entered.wait(),10);await self.retire(sid);release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertEqual(await self.stock(),100);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),2)
        fresh=await self.new_managed_session();self.assertFalse(isinstance(await receive(fresh),Exception));self.assertEqual(await self.stock(),101);self.assertIsNotNone((await self.db.get(BusinessSession,sid,populate_existing=True)).revoked_at)

    async def test_pos_retirement_before_grn_commit_without_global_epoch_change_is_denied(self):
        from app.inventory.repository import InventoryRepository
        from app.inventory.service import InventoryService
        from app.inventory.schema import GRNCreate
        from app.models import Employee,PosSession
        from app.employees.permissions import normalize_permissions
        await self.seed();employee=await self.db.get(Employee,self.e);employee.permissions={**(employee.permissions or {}),'inventory_receive':True};old_sid=self.session.id;await self.db.commit();await self.transaction.commit();body=GRNCreate(company_id=self.c,branch_id=self.b,product_id=self.p,quantity='1',reference='SYN-POS-RETIRED-GRN');entered=asyncio.Event();release=asyncio.Event();save=InventoryRepository.apply_movement
        async def paused(repo,*args,**kwargs):entered.set();await release.wait();return await save(repo,*args,**kwargs)
        async def receive():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                employee=await db.get(Employee,self.e);session=await db.get(PosSession,old_sid);actor=AuthActor(actor_type='employee',company_id=self.c,role=employee.role,employee=employee,pos_session=session,permissions=normalize_permissions(employee.role,employee.permissions),authenticated_session_version=employee.session_version)
                try:return await InventoryService(InventoryRepository(db)).receive_stock(body,actor=actor)
                except Exception as error:return error
        with patch.object(InventoryRepository,'apply_movement',new=paused):
            task=asyncio.create_task(receive());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:
                before=(await db.get(Employee,self.e)).session_version;await db.execute(update(PosSession).where(PosSession.id==old_sid).values(revoked_at=datetime.now(timezone.utc)));await db.commit();self.assertEqual((await db.get(Employee,self.e)).session_version,before)
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertEqual(await self.stock(),100);self.assertIsNotNone((await self.db.get(PosSession,old_sid,populate_existing=True)).revoked_at)
