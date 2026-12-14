"""NEW independent AV capture/cancel/native/stock/authority races, synthetic only.
Seed commits are genuine; each contender resolves its opaque credential and owns
an independent AsyncSession/backend PID. No old accepted API cases rerun here.
"""
import asyncio,copy,json,unittest
from datetime import datetime,timezone
from uuid import UUID,uuid4
from decimal import Decimal
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select,text,update
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.models import Sale,SaleCommandReceipt,SaleTender,InventoryMovement,CreditReceivable,CashierShift,PosSession,Device
from app.models.split_capture import SplitCaptureOrigin
from app.sales import split_capture as subject
from app.sales.split_capture_schema import SplitCapture,SplitCaptureCancel,SplitCaptureReview
from app.sales.split_schema import SplitSaleCreate
from app.sales.schema import SaleCreate
from app.sales.split import create as native_create,SplitRepository
from app.sales.service import SalesService
from app.sales.repository import SalesRepository
import test_phase11_split_capture_api as fixtures

class IndependentCaptureTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.SplitCaptureTests.cleanup
    request=fixtures.SplitCaptureTests.request
    reviewed=fixtures.SplitCaptureTests.reviewed
    stock=fixtures.SplitCaptureTests.stock
    counts=fixtures.SplitCaptureTests.counts
    open_shift=fixtures.SplitCaptureTests.open_shift
    async def asyncSetUp(self):
        await fixtures.SplitCaptureTests.asyncSetUp(self)
        self.did=UUID(self.input['device_id'])
        self.pos_id=(await self.db.execute(select(PosSession.id).where(PosSession.company_id==self.c,PosSession.employee_id==self.e,PosSession.device_id==self.did))).scalar_one()
        self.shift_id=(await self.db.execute(select(CashierShift.id).where(CashierShift.company_id==self.c,CashierShift.employee_id==self.e,CashierShift.device_id==self.did,CashierShift.status=='open'))).scalar_one()
        await self.db.commit();await self.transaction.commit() # true durable seed; independent sessions must see it
        self.observations=[]
        async def emit():print('SYNTHETIC_CAPTURE_RACE_OBSERVATIONS '+json.dumps({'case':self._testMethodName,'events':self.observations},sort_keys=True))
        self.addAsyncCleanup(emit)
    async def work(self,operation,ready=None):
        async with AsyncSession(self.engine,expire_on_commit=False) as db:
            actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)
            pid=(await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            if ready:ready(pid)
            try:
                result=await operation(db,actor)
                await db.commit()
                return result
            except Exception as error:
                await db.rollback();return error
    async def concurrent(self,operations):
        start=asyncio.Event();all_ready=asyncio.Event();pids=[]
        def ready(pid):
            pids.append(pid)
            if len(pids)==len(operations):all_ready.set()
        async def gated(operation):
            async def run(db,actor):await start.wait();return await operation(db,actor)
            return await self.work(run,ready)
        tasks=[asyncio.create_task(gated(operation)) for operation in operations]
        try:
            await asyncio.wait_for(all_ready.wait(),10)
            self.assertEqual(len(set(pids)),len(operations),'Contenders must use distinct actual backend connections')
            self.observations.append({'distinct_contender_backend_pids':pids})
            start.set();return await asyncio.wait_for(asyncio.gather(*tasks),30)
        finally:
            for task in tasks:
                if not task.done():task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
    async def blocked(self,blocker,worker):
        async with AsyncSession(self.engine) as observer:
            for _ in range(150):
                if (await observer.execute(text('SELECT :blocker=ANY(pg_blocking_pids(:worker))'),{'blocker':blocker,'worker':worker})).scalar_one():
                    self.observations.append({'blocker_backend_pid':blocker,'worker_backend_pid':worker,'actual_pg_blocking_pids_observed':True});return
                await asyncio.sleep(.02)
        self.fail('Contender never waited on the actual independent database owner')
    def cancellation(self,body):return SplitCaptureCancel(contract_version='split-capture-cancel-v1',original=body,reason='Synthetic reviewed original race cancellation')
    async def assert_posting(self,client_id,posted,*,split=True):
        row=await self.db.get(SplitCaptureOrigin,UUID(client_id),populate_existing=True)
        self.assertEqual(await self.stock(),99 if posted else 100)
        self.assertEqual((await self.db.execute(select(Sale.id).where(Sale.company_id==self.c,Sale.client_sale_id==UUID(client_id)))).scalar_one_or_none() is not None,posted)
        command=(await self.db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.company_id==self.c,SaleCommandReceipt.client_sale_id==UUID(client_id)))).scalar_one_or_none()
        self.assertEqual(command is not None,posted)
        for model,expected in [(SaleTender,2 if posted and split else 0),(InventoryMovement,1 if posted else 0),(CreditReceivable,1 if posted and split else 0)]:
            self.assertEqual((await self.db.execute(select(text('count(*)')).select_from(model).where(model.company_id==self.c))).scalar_one(),expected)
        return row
    async def test_independent_duplicate_capture_returns_exact_original_bytes_one_native_owner(self):
        body,_=await self.reviewed();parsed=SplitCapture.model_validate(body);await self.db.commit()
        values=await self.concurrent([lambda d,a:subject.capture(d,a,parsed),lambda d,a:subject.capture(d,a,parsed)])
        self.assertTrue(all(hasattr(value,'body') for value in values),str(values));self.assertEqual(values[0].body,values[1].body)
        row=await self.assert_posting(body['original_v2']['client_sale_id'],True)
        self.assertEqual(row.outcome,'captured');self.assertEqual(row.result_json.encode(),values[0].body)
    async def test_independent_capture_cancel_has_one_terminal_outcome_no_partial_financial_effects(self):
        body,_=await self.reviewed();capture=SplitCapture.model_validate(body);cancel=self.cancellation(body);await self.db.commit()
        captured,cancelled=await self.concurrent([lambda d,a:subject.capture(d,a,capture),lambda d,a:subject.cancel(d,a,cancel)])
        self.assertIsInstance(cancelled,dict,str(cancelled))
        posted=cancelled['status']=='committed';row=await self.assert_posting(body['original_v2']['client_sale_id'],posted)
        self.assertEqual(row.outcome,'captured' if posted else 'cancelled')
        if posted:
            self.assertTrue(hasattr(captured,'body'),str(captured));self.assertEqual(json.loads(captured.body),cancelled['result'])
        else:self.assertIsInstance(captured,HTTPException);self.assertEqual(captured.status_code,409)
        before=await self.counts();again=await self.work(lambda d,a:subject.cancel(d,a,cancel));self.assertEqual(again,cancelled);self.assertEqual(await self.counts(),before)
    async def test_cancel_native_v2_and_legacy_same_id_serialize_without_adoption_or_stock_duplication(self):
        body,_=await self.reviewed();capture=SplitCapture.model_validate(body);cancel=self.cancellation(body)
        legacy={key:value for key,value in body['original_v2'].items() if key not in {'contract_version','expected_total','tenders'}};legacy.update(payment_method='cash',amount_received='12')
        await self.db.commit()
        cancelled,split,ordinary=await self.concurrent([lambda d,a:subject.cancel(d,a,cancel),lambda d,a:native_create(d,a,SplitSaleCreate.model_validate(body['original_v2'])),lambda d,a:SalesService(SalesRepository(d)).create_sale(SaleCreate.model_validate(legacy),actor=a)])
        cancelled_wins=isinstance(cancelled,dict) and cancelled.get('status')=='cancelled'
        split_wins=isinstance(split,dict) and split.get('contract_version')=='split-v2'
        ordinary_wins=isinstance(ordinary,Sale)
        self.assertEqual(sum([cancelled_wins,split_wins,ordinary_wins]),1,str([cancelled,split,ordinary]))
        row=await self.assert_posting(body['original_v2']['client_sale_id'],not cancelled_wins,split=split_wins)
        if cancelled_wins:
            self.assertEqual(row.outcome,'cancelled')
            for failed in (split,ordinary):self.assertIsInstance(failed,HTTPException);self.assertEqual(failed.status_code,409)
        else:
            self.assertIsNone(row);self.assertIsInstance(cancelled,HTTPException);self.assertEqual(cancelled.status_code,409)
            loser=ordinary if split_wins else split;self.assertIsInstance(loser,HTTPException);self.assertEqual(loser.status_code,409)
            before=await self.counts()
            replay=await self.work(lambda d,a:native_create(d,a,SplitSaleCreate.model_validate(body['original_v2']))) if split_wins else await self.work(lambda d,a:SalesService(SalesRepository(d)).create_sale(SaleCreate.model_validate(legacy),actor=a))
            self.assertEqual(replay['sale']['id'] if split_wins else str(replay.id),split['sale']['id'] if split_wins else str(ordinary.id));self.assertEqual(await self.counts(),before)
        wrapper=await self.work(lambda d,a:subject.capture(d,a,capture));self.assertIsInstance(wrapper,HTTPException);self.assertEqual(wrapper.status_code,409)
    async def test_review_waits_actual_stock_owner_reads_committed_source_without_writing(self):
        original,_=await self.reviewed();await self.db.commit()
        other=copy.deepcopy(original['original_v2']);other['client_sale_id']=str(uuid4());other['customer_id']=None
        other['tenders']=[{'id':str(uuid4()),'method':'cash','currency_code':'USD','applied_original':'6','tendered_original':'6','applied_base':'6','exchange_rate_snapshot':'1'} for _ in range(2)]
        owner_ready=asyncio.Event();review_ready=asyncio.Event();release=asyncio.Event();pids={}
        saved=SplitRepository.save_tenders
        async def hold(repo,sale):
            await saved(repo,sale)
            if sale.client_sale_id==UUID(other['client_sale_id']):owner_ready.set();await release.wait()
        owner_task=review_task=None
        try:
            with patch.object(SplitRepository,'save_tenders',new=hold):
                owner_task=asyncio.create_task(self.work(lambda d,a:native_create(d,a,SplitSaleCreate.model_validate(other)),lambda pid:pids.update(owner=pid)))
                await asyncio.wait_for(owner_ready.wait(),10)
                def ready(pid):pids['review']=pid;review_ready.set()
                review_task=asyncio.create_task(self.work(lambda d,a:subject.review(d,a,SplitCaptureReview.model_validate(self.input)),ready))
                await asyncio.wait_for(review_ready.wait(),10);self.assertNotEqual(pids['owner'],pids['review']);await self.blocked(pids['owner'],pids['review']);release.set()
                owner_result,review_result=await asyncio.wait_for(asyncio.gather(owner_task,review_task),30)
        finally:
            release.set()
            for task in (owner_task,review_task):
                if task and not task.done():task.cancel()
            await asyncio.gather(*[task for task in (owner_task,review_task) if task],return_exceptions=True)
        self.assertIsInstance(owner_result,dict,str(owner_result));self.assertIsInstance(review_result,dict,str(review_result));self.assertTrue(review_result['review_only']);self.assertNotEqual(review_result['review_sha256'],original['expected_review_sha256'])
        self.assertEqual(await self.stock(),99);self.assertEqual((await self.counts())[1:],(2,1,0,0))
        stale=await self.work(lambda d,a:subject.capture(d,a,SplitCapture.model_validate(original)));self.assertIsInstance(stale,HTTPException);self.assertEqual(stale.status_code,409);self.assertEqual(await self.stock(),99)
        repeat=await self.work(lambda d,a:subject.review(d,a,SplitCaptureReview.model_validate(self.input)));self.assertIsInstance(repeat,dict,str(repeat));self.assertEqual(repeat['review_sha256'],review_result['review_sha256']);self.assertEqual((await self.counts())[1:],(2,1,0,0))
    async def blocked_authority(self,change):
        body,_=await self.reviewed();parsed=SplitCapture.model_validate(body);before=await self.counts();await self.db.commit();ready=asyncio.Event();pid=None;task=None
        def observed(value):
            nonlocal pid
            pid=value;ready.set()
        async with AsyncSession(self.engine) as locker:
            await locker.execute(select(CashierShift).where(CashierShift.id==self.shift_id).with_for_update());blocker=(await locker.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            try:
                task=asyncio.create_task(self.work(lambda d,a:subject.capture(d,a,parsed),observed));await asyncio.wait_for(ready.wait(),10);await self.blocked(blocker,pid)
                async with AsyncSession(self.engine) as changed:
                    if change=='revoke':await changed.execute(update(PosSession).where(PosSession.id==self.pos_id).values(revoked_at=datetime.now(timezone.utc)))
                    else:await changed.execute(update(Device).where(Device.id==self.did).values(assignment_revision=Device.assignment_revision+1))
                    await changed.commit()
            except BaseException:
                if task:task.cancel();await asyncio.gather(task,return_exceptions=True)
                raise
            finally:await locker.rollback()
        result=await asyncio.wait_for(task,20);self.assertIsInstance(result,HTTPException,str(result))
        if change=='revoke':self.assertEqual(result.status_code,401)
        else:self.assertIn(result.status_code,{403,409}) # preserve earlier existing terminal-assignment guard if it rejects first
        self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100);self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(body['original_v2']['client_sale_id'])))
    async def test_revoked_opaque_credential_after_real_shift_wait_cannot_post(self):await self.blocked_authority('revoke')
    async def test_changed_register_after_real_shift_wait_cannot_post(self):await self.blocked_authority('register')
