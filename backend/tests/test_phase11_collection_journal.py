"""Journal constraints only; no public refund service, stock or provider action."""
import asyncio
from datetime import datetime,timezone
from decimal import Decimal as D
from uuid import UUID,uuid4
import unittest
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.security import hash_session_token
from app.models import (Sale,CreditSettlement,CreditReceivable,CreditRefundAdjustment,CreditCollectionRefund,Employee,CashierShift,InventoryMovement)
from app.credit.schema import SettlementCreate
import test_phase11_collection_precision as fixtures

class CollectionJournalTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CollectionPrecisionTests.cleanup
    sell=fixtures.CollectionPrecisionTests.sell
    debt=fixtures.CollectionPrecisionTests.debt
    asyncSetUp=fixtures.CollectionPrecisionTests.asyncSetUp
    async def seed(self,paid='30'):
        employee=await self.db.get(Employee,self.employee.id);employee.permissions={**employee.permissions,'shifts_open':True,'shifts_close':True}
        token='synthetic-journal-shift-'+str(uuid4());self.session.token_hash=hash_session_token(token);await self.db.commit()
        response=await self.client.post('/api/shifts/open',headers={'Authorization':'Bearer '+token},json={'opening_balances':[{'currency_code':'USD','amount':'100'}],'idempotency_key':str(uuid4())})
        self.assertEqual(response.status_code,200,response.text);self.shift_id=UUID(response.json()['id'])
        result=await self.credit.create_settlement(SettlementCreate(company_id=self.company_id,branch_id=self.branch_id,receivable_id=self.receivable.id,amount=D(paid),payment_method='cash',idempotency_key=str(uuid4())),self.owner)
        self.collection_id=result['id'];return result
    async def stage(self,db,total='10',base='10',native='10',note='0',changes=None):
        await db.execute(text('SET CONSTRAINTS ALL DEFERRED'))
        original=await db.get(Sale,self.original.id);collection=await db.get(CreditSettlement,self.collection_id)
        refund=Sale(id=uuid4(),client_sale_id=uuid4(),company_id=self.company_id,shop_id=original.shop_id,branch_id=self.branch_id,device_id=self.device.id,employee_id=self.employee.id,
            original_sale_id=original.id,customer_id=original.customer_id,shift_id=self.shift_id,receipt_number='SJ-'+uuid4().hex,payment_method='collection_refund',status='refunded',
            base_currency_code='USD',subtotal_amount=-D(total),tax_amount=0,tax_inclusive=False,total_amount=-D(total),amount_received=0,change_due=0,created_at=datetime.now(timezone.utc))
        db.add(refund);await db.flush([refund])
        if D(note)>0:
            receivable=await db.get(CreditReceivable,self.receivable.id);receivable.amount_credited+=D(note);receivable.outstanding_balance-=D(note);receivable.status='paid' if receivable.outstanding_balance==0 else 'partially_paid'
            db.add(CreditRefundAdjustment(company_id=self.company_id,receivable_id=receivable.id,refund_sale_id=refund.id,amount=D(note)))
        values=dict(id=uuid4(),company_id=self.company_id,refund_sale_id=refund.id,receivable_id=self.receivable.id,collection_id=collection.id,collection_command_hash=collection.command_hash,
            base_currency_code=collection.base_currency_code,payment_currency_code=collection.payment_currency_code,base_places_snapshot=collection.base_places_snapshot,payment_places_snapshot=collection.payment_places_snapshot,
            exchange_rate_id=collection.exchange_rate_id,exchange_rate_snapshot=collection.exchange_rate_snapshot,amount_base=D(base),amount_original=D(native))
        if changes:values.update(changes)
        if D(base)>0:db.add(CreditCollectionRefund(**values))
        await db.flush();await db.execute(text('SET CONSTRAINTS ALL IMMEDIATE'));await db.execute(text('SET CONSTRAINTS ALL DEFERRED'))
        return refund.id
    async def invalid(self,**values):
        with self.assertRaises(DBAPIError) as failure:
            async with self.db.begin_nested():await self.stage(self.db,**values)
        self.assertEqual(failure.exception.orig.sqlstate,'P0001')
        await self.db.execute(text('SET CONSTRAINTS ALL DEFERRED'))

    async def test_linked_partial_final_allocations_are_immutable_without_stock_or_debt_rewrite(self):
        await self.seed();before=self.receivable.amount_settled;movements=(await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.company_id))).scalar_one()
        first=await self.stage(self.db);await self.stage(self.db,total='20',base='20',native='20')
        self.assertEqual((await self.db.execute(select(func.sum(CreditCollectionRefund.amount_base)).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),30)
        await self.db.refresh(self.receivable);self.assertEqual(self.receivable.amount_settled,before);self.assertEqual(self.receivable.outstanding_balance,0)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.company_id))).scalar_one(),movements)
        for statement in ["UPDATE credit_collection_refunds SET amount_base=1 WHERE refund_sale_id=:id","DELETE FROM credit_collection_refunds WHERE refund_sale_id=:id"]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(statement),{'id':first})
        for statement,target in [("UPDATE credit_settlements SET amount=1 WHERE id=:id",self.collection_id),("UPDATE sales SET total_amount=31 WHERE id=:id",self.original.id),("UPDATE sales SET total_amount=-1 WHERE id=:id",first)]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(statement),{'id':target})

    async def test_debt_and_collection_payout_total_are_separate_and_complete(self):
        await self.seed('10');await self.stage(self.db,total='25',base='5',native='5',note='20')
        await self.db.refresh(self.receivable);self.assertEqual((self.receivable.amount_settled,self.receivable.amount_credited,self.receivable.outstanding_balance),(D('10'),D('20'),D(0)))
        await self.stage(self.db,total='5',base='5',native='5')
        self.assertEqual((await self.db.execute(select(func.sum(CreditCollectionRefund.amount_base)).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),10)
        await self.invalid(total='1',base='1',native='1')

    async def test_wrong_tenant_precision_rate_missing_allocation_and_native_budget_fail_atomically(self):
        await self.seed()
        for values in [dict(total='10',base='9',native='9'),dict(total='10',base='0',native='0'),dict(total='31',base='31',native='31'),dict(native='10.01'),
            dict(changes={'company_id':uuid4()}),dict(changes={'receivable_id':uuid4()}),dict(changes={'payment_places_snapshot':3}),dict(changes={'exchange_rate_snapshot':D(2)}),dict(changes={'collection_command_hash':'b'*64})]:
            with self.subTest(values=values):await self.invalid(**values)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditCollectionRefund).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),0)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id==self.company_id,Sale.payment_method=='collection_refund'))).scalar_one(),0)

    async def test_closed_shift_rejects_new_journal_but_historical_counter_update_preserves_evidence(self):
        await self.seed();refund=await self.stage(self.db)
        shift=await self.db.get(CashierShift,self.shift_id);shift.status='closed';shift.closed_at=datetime.now(timezone.utc);await self.db.flush()
        # Synthetic closure seed, not a commissioned close/reconciliation.
        await self.db.execute(text('UPDATE sales SET reprint_count=reprint_count+1 WHERE id=:id'),{'id':refund});await self.db.execute(text('SET CONSTRAINTS ALL IMMEDIATE'));await self.db.execute(text('SET CONSTRAINTS ALL DEFERRED'))
        await self.invalid()

    async def test_distinct_concurrent_refunds_cannot_exceed_original_collection_or_sale(self):
        await self.seed();company=self.company_id
        # Cache identities before publishing the synthetic fixture to other connections.
        for entity in [self.original,self.receivable,self.device,self.employee]:await self.db.refresh(entity)
        await self.db.commit();await self.transaction.commit()
        async def write():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:
                    result=await self.stage(db,total='20',base='20',native='20');await db.commit();return result
                except DBAPIError:await db.rollback();return 'conflict'
        values=await asyncio.wait_for(asyncio.gather(write(),write()),10)
        self.assertEqual(values.count('conflict'),1)
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(func.count()).select_from(CreditCollectionRefund).where(CreditCollectionRefund.company_id==company))).scalar_one(),1)
            self.assertEqual((await db.execute(select(func.count()).select_from(Sale).where(Sale.company_id==company,Sale.payment_method=='collection_refund'))).scalar_one(),1)

    async def test_real_refund_API_cannot_promote_reserved_journal_method(self):
        await self.seed()
        from app.models import SaleItem
        item=(await self.db.execute(select(SaleItem).where(SaleItem.sale_id==self.original.id))).scalars().first()
        response=await self.client.post('/api/sales/refunds',json={'company_id':str(self.company_id),'branch_id':str(self.branch_id),'device_id':str(self.device.id),'request_id':str(uuid4()),'original_sale_id':str(self.original.id),'reason':'Synthetic unavailable journal posting','refund_method':'collection_refund','items':[{'sale_item_id':str(item.id),'quantity':'1'}]})
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditCollectionRefund).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),0)

    async def test_target_shift_close_serializes_before_new_journal(self):
        await self.seed();company=self.company_id
        for entity in [self.original,self.receivable,self.device,self.employee]:await self.db.refresh(entity)
        await self.db.commit();await self.transaction.commit()
        async with AsyncSession(self.engine,expire_on_commit=False) as closer,AsyncSession(self.engine,expire_on_commit=False) as worker:
            shift=(await closer.execute(select(CashierShift).where(CashierShift.id==self.shift_id).with_for_update())).scalar_one()
            shift.status='closed';shift.closed_at=datetime.now(timezone.utc);await closer.flush()
            pid=(await worker.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            pending=asyncio.create_task(self.stage(worker))
            try:
                for _ in range(200):
                    self.assertFalse(pending.done(),'Journal insertion must wait for the in-progress shift closure')
                    waiting=(await closer.execute(text('SELECT wait_event_type FROM pg_stat_activity WHERE pid=:pid'),{'pid':pid})).scalar_one()
                    if waiting=='Lock':break
                    await asyncio.sleep(.01)
                else:self.fail('Journal never reached the target shift lock')
                await closer.commit()
                with self.assertRaises(DBAPIError) as denied:await pending
                self.assertEqual(denied.exception.orig.sqlstate,'P0001');await worker.rollback()
            finally:
                if not pending.done():pending.cancel();await asyncio.gather(pending,return_exceptions=True)
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(func.count()).select_from(CreditCollectionRefund).where(CreditCollectionRefund.company_id==company))).scalar_one(),0)
