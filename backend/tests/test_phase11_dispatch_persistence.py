"""Synthetic actual sale/transfer/API persistence; fulfillment never owns stock."""
import asyncio,unittest
from types import SimpleNamespace
from uuid import UUID,uuid4
from unittest.mock import patch
from sqlalchemy import select,func,update
from sqlalchemy.ext.asyncio import AsyncSession
from app.main import app
from app.models import CompanySubscription,SaleItem,InventoryMovement,WorkflowCommand,WorkflowRecord,User,Sale
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.dispatch.router import router
from app.dispatch.service import DispatchService
from app.dispatch.schema import Create
from app.dispatch.sources import assert_source_refundable
import test_phase11_procurement as fixtures
app.include_router(router,prefix='/api')

class DispatchPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.mode=SimpleNamespace(app_env='test',dispatch_mode='test');guard=patch('app.dispatch.mode.get_settings',return_value=self.mode);guard.start();self.addCleanup(guard.stop)
    cleanup=fixtures.ProcurementTests.cleanup
    stock=fixtures.ProcurementTests.stock
    def cmd(self,**kw):return dict(contract_version='dispatch-v1',company_id=str(self.c),request_id=str(uuid4()),**kw)
    async def request(self,path,body,code=200,method='post',headers=None):
        r=await getattr(self.client,method)('/api/dispatch'+path,json=body,**({'headers':headers} if headers else {}));self.assertEqual(r.status_code,code,r.text);return r.json() if r.headers.get("content-type", "").startswith("application/json") else {"error":r.text}
    async def enable(self):
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.commercial_terms={'features':{'dispatch':True}};await self.db.commit()
        return await self.request('/'+str(self.c)+'/policy',self.cmd(version=0,enabled=True),method='put')
    async def sale_source(self,quantity='4'):
        r=await self.client.post('/api/sales',json={'company_id':str(self.c),'branch_id':str(self.b),'client_sale_id':str(uuid4()),'payment_method':'cash','amount_received':'100','items':[{'product_id':str(self.p),'quantity':quantity}]});self.assertEqual(r.status_code,200,r.text)
        sale=r.json();items=(await self.db.execute(select(SaleItem).where(SaleItem.sale_id==UUID(sale['id'])))).scalars().all();return sale,items[0]
    async def prepare(self):
        await self.enable();sale,item=await self.sale_source();return self.cmd(branch_id=str(self.b),source_kind='sale',source_id=sale['id'],lines=[{'line_id':str(item.id),'quantity':'2'}]),sale
    async def transition(self,row,action,**kw):return await self.request('/'+row['id']+'/transition',self.cmd(version=row['version'],action=action,**kw))
    async def test_actual_sale_exact_recovery_lifecycle_history_disable_and_stock_unchanged(self):
        body,sale=await self.prepare();stock=await self.stock();movement_count=(await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one()
        first=await self.request('',body);self.assertEqual(await self.request('',body),first)
        row=first
        for action in ['pick','pack','assign','dispatch','deliver']:row=await self.transition(row,action,driver='Synthetic driver',vehicle='Synthetic vehicle',receiver='Synthetic receiver',proof_note='Operator attests handover')
        history=await self.client.get(f'/api/dispatch/{self.c}/{row["id"]}/history');self.assertEqual(history.status_code,200,history.text);self.assertEqual(len(history.json()),6);self.assertEqual(history.json()[0]['original_result'],first)
        await self.request('/'+row['id']+'/transition',self.cmd(version=row['version'],action='cancel',notes='Cannot undo delivery'),409)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';sub.commercial_terms={'features':{}};await self.db.commit()
        self.assertEqual(await self.request('',body),first);await self.request('',{**body,'request_id':str(uuid4())},402)
        self.assertEqual((await self.client.get(f'/api/dispatch/{self.c}/{row["id"]}')).status_code,200)
        self.assertEqual(await self.stock(),stock);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),movement_count)
    async def test_default_closed_overallocation_cancel_capacity_and_legacy_denial(self):
        await self.request('/'+str(self.c)+'/policy',self.cmd(version=0,enabled=True),403,method='put')
        body,sale=await self.prepare();await self.db.refresh(self.sale);legacy_id=str(self.sale.id);row=await self.request('',body)
        await self.request('',{**body,'request_id':str(uuid4()),'lines':[{**body['lines'][0],'quantity':'3'}]},409)
        await self.transition(row,'cancel',notes='Reviewed before shipment');await self.request('',{**body,'request_id':str(uuid4()),'lines':[{**body['lines'][0],'quantity':'4'}]})
        await self.request('',{**body,'request_id':str(uuid4()),'source_id':legacy_id},409)
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        await self.request('',{**body,'request_id':str(uuid4())},403,headers={'Authorization':'Bearer '+denied})
        foreign=await self.client.get(f'/api/dispatch/{uuid4()}/{row["id"]}');self.assertEqual(foreign.status_code,403)
    async def test_independent_allocation_race_single_capacity_and_original_retry(self):
        body,_=await self.prepare();body['lines'][0]['quantity']='4';bodies=[body,{**body,'request_id':str(uuid4())}];await self.db.commit();await self.transaction.commit()
        async def work(values):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                u=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=u.role,user=u,authenticated_session_version=u.session_version)
                try:return await DispatchService(db,actor).create(Create(**values))
                except Exception as e:return e
        values=await asyncio.wait_for(asyncio.gather(*(work(b) for b in bodies)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values));failed=next(v for v in values if not isinstance(v,dict));self.assertEqual(failed.status_code,409)
        winner=next(i for i,v in enumerate(values) if isinstance(v,dict));self.assertEqual(await work(bodies[winner]),values[winner])
    async def test_failure_before_immutable_ack_rolls_back_projection_and_stock(self):
        body,_=await self.prepare();stock=await self.stock()
        with patch.object(DispatchService,'finish',side_effect=RuntimeError('Synthetic failure before acknowledgment')):await self.request('',body,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='dispatch'))).scalar_one(),0);self.assertEqual(await self.stock(),stock)
        await self.request('',body)
    async def test_refund_mutex_hook_blocks_active_and_releases_cancelled_allocation(self):
        body,sale=await self.prepare();row=await self.request('',body)
        async def guard():
            async with self.db.begin_nested():
                await self.db.execute(select(Sale).where(Sale.id==UUID(sale['id'])).with_for_update());await assert_source_refundable(self.db,self.c,UUID(sale['id']))
        with self.assertRaises(Exception) as error:await guard()
        self.assertEqual(error.exception.status_code,409);await self.transition(row,'cancel',notes='Reviewed before refund');await guard()
    async def test_actual_transfer_pair_replay_never_moves_stock_again(self):
        from app.models import Branch
        await self.enable();branch=Branch(company_id=self.c,shop_id=self.shop.id,name='Synthetic destination');self.db.add(branch);await self.db.commit();destination=branch.id;request=uuid4()
        r=await self.client.post('/api/inventory/transfers',json={'company_id':str(self.c),'request_id':str(request),'source_branch_id':str(self.b),'destination_branch_id':str(destination),'items':[{'product_id':str(self.p),'quantity':'3'}]});self.assertEqual(r.status_code,200,r.text)
        snapshot=(await self.db.execute(select(InventoryMovement).where(InventoryMovement.company_id==self.c).order_by(InventoryMovement.id))).scalars().all();frozen=[(m.id,m.before_qty,m.after_qty,m.quantity) for m in snapshot];out=next(m for m in snapshot if m.movement_type=='transfer_out')
        body=self.cmd(branch_id=str(self.b),source_kind='transfer',source_id=str(request),lines=[{'line_id':str(out.id),'quantity':'3'}]);row=await self.request('',body);self.assertEqual(await self.request('',body),row)
        for action in ['pick','pack','assign','dispatch','deliver']:row=await self.transition(row,action,driver='Synthetic transfer driver',vehicle='Synthetic vehicle',receiver='Synthetic warehouse receiver',proof_note='Operator attestation only')
        now=(await self.db.execute(select(InventoryMovement).where(InventoryMovement.company_id==self.c).order_by(InventoryMovement.id))).scalars().all();self.assertEqual([(m.id,m.before_qty,m.after_qty,m.quantity) for m in now],frozen)
    async def test_competing_transitions_and_revocation_while_waiting(self):
        from app.dispatch.schema import Transition
        body,_=await self.prepare();row=await self.request('',body);await self.db.commit();await self.transaction.commit()
        async def work(values):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await DispatchService(db,actor).transition(UUID(row['id']),Transition(**values))
                except Exception as e:return e
        bodies=[self.cmd(version=1,action='pick'),self.cmd(version=1,action='cancel',notes='Concurrent cancellation')]
        values=await asyncio.wait_for(asyncio.gather(*(work(b) for b in bodies)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values));self.assertEqual(next(v for v in values if not isinstance(v,dict)).status_code,409)
        entered=asyncio.Event();release=asyncio.Event();original=DispatchService.source_lock
        async def paused(svc,*args):await original(svc,*args);entered.set();await release.wait()
        async def create():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await DispatchService(db,actor).create(Create(**{**body,'request_id':str(uuid4())}))
                except Exception as e:return e
        with patch.object(DispatchService,'source_lock',new=paused):
            task=asyncio.create_task(create());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:await db.execute(update(User).where(User.id==self.u).values(session_version=User.session_version+1));await db.commit()
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result))
    async def test_actual_refund_and_dispatch_races_both_lock_orders(self):
        from app.sales.service import SalesService
        from app.sales.repository import SalesRepository
        from app.sales.schema import RefundCreate
        from app.dispatch import service as dispatch_module
        await self.enable()
        for first in ['refund','dispatch']:
            sale,item=await self.sale_source();sale_id=UUID(sale['id']);body=self.cmd(branch_id=str(self.b),source_kind='sale',source_id=sale['id'],lines=[{'line_id':str(item.id),'quantity':'4'}]);refund=RefundCreate(company_id=self.c,request_id=uuid4(),original_sale_id=sale_id,branch_id=self.b,reason='Synthetic mutex acceptance',items=[{'sale_item_id':item.id,'quantity':'1'}]);await self.db.commit()
            if self.transaction.is_active:await self.transaction.commit()
            entered=asyncio.Event();release=asyncio.Event()
            class GuardedRepo(SalesRepository):
                async def get_sale_for_update(repo,company,id):
                    row=await super().get_sale_for_update(company,id)
                    if row:
                        await assert_source_refundable(repo.db,company,id)
                        if first=='refund':entered.set();await release.wait()
                    return row
            original=dispatch_module.source
            async def paused(*args):
                value=await original(*args)
                if first=='dispatch':entered.set();await release.wait()
                return value
            async def work(kind):
                async with AsyncSession(self.engine,expire_on_commit=False) as db:
                    user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                    try:
                        if kind=='dispatch':return await DispatchService(db,actor).create(Create(**body))
                        return await SalesService(GuardedRepo(db)).create_refund(refund,actor=actor)
                    except Exception as e:await db.rollback();return e
            with patch.object(dispatch_module,'source',new=paused):
                initial=asyncio.create_task(work(first));await asyncio.wait_for(entered.wait(),10);second=asyncio.create_task(work('dispatch' if first=='refund' else 'refund'));await asyncio.sleep(.1);release.set();values=await asyncio.wait_for(asyncio.gather(initial,second),20)
            self.assertFalse(isinstance(values[0],Exception),str(values));self.assertIsInstance(values[1],Exception);self.assertEqual(values[1].status_code,409,str(values))

    async def test_unqualified_posting_stays_closed_but_original_recovery_and_cancel_work(self):
        body,_=await self.prepare();row=await self.request('',body);self.mode.dispatch_mode='disabled'
        await self.request('',{**body,'request_id':str(uuid4())},503)
        self.assertEqual(await self.request('',body),row)
        await self.request('/'+row['id']+'/transition',self.cmd(version=1,action='pick'),503)
        await self.transition(row,'cancel',notes='Reviewed unqualified unfulfilled allocation')
        self.mode.dispatch_mode='test';self.mode.app_env='production'
        await self.request('',{**body,'request_id':str(uuid4())},503)

    async def test_historical_lot_attribution_is_not_silently_erased_for_fulfillment(self):
        from app.models import ProductBatch,BatchAllocation
        from datetime import date,timedelta
        await self.enable();batch=ProductBatch(company_id=self.c,branch_id=self.b,product_id=self.p,code='SYN-DISPATCH-LOT',expires_on=date.today()+timedelta(days=365),quantity=10);self.db.add(batch);await self.db.commit()
        sale,item=await self.sale_source();allocations=(await self.db.execute(select(BatchAllocation).join(InventoryMovement,InventoryMovement.id==BatchAllocation.movement_id).where(InventoryMovement.company_id==self.c,InventoryMovement.reference==sale['receipt_number']))).scalars().all();self.assertTrue(allocations)
        body=self.cmd(branch_id=str(self.b),source_kind='sale',source_id=sale['id'],lines=[{'line_id':str(item.id),'quantity':'1'}]);await self.request('',body,409)
