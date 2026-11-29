"""Freeze new collection precision; legacy remains unknown and payouts remain gated."""
import asyncio
import unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import uuid4,UUID
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select,func,text,insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import AuthActor
from app.models import CompanyCurrency,CurrencyExchangeRate,CreditSettlement,CompanySubscription,User,CreditReceivable
from app.credit.schema import SettlementCreate,SettlementOut
from app.credit.service import CreditService
from app.credit.repository import CreditRepository
import test_phase11_tax_credit_refunds as fixtures

class CollectionPrecisionTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.TaxCreditRefundTests.cleanup
    sell=fixtures.TaxCreditRefundTests.sell
    debt=fixtures.TaxCreditRefundTests.debt
    async def asyncSetUp(self):
        await fixtures.TaxCreditRefundTests.asyncSetUp(self)
        self.product.selling_price=D('10');self.settings.tax_rate=0;self.settings.multi_currency_enabled=True
        await self.db.commit();self.company_id=self.company.id;self.branch_id=self.branch.id
        self.original,_=await self.sell('credit');self.receivable=await self.debt(self.original)
    def command(self,**values):
        return SettlementCreate(company_id=self.company_id,branch_id=self.branch_id,receivable_id=self.receivable.id,
            amount=D('1'),payment_method='cash',idempotency_key=str(uuid4()),**values)
    async def foreign(self,places):
        row=CompanyCurrency(company_id=self.company_id,code='X'+str(places),display_name='Synthetic precision '+str(places),symbol='X',decimal_places=places,active=True,is_base=False)
        self.db.add(row);await self.db.flush()
        rate=CurrencyExchangeRate(company_id=self.company_id,currency_id=row.id,currency_code=row.code,foreign_units_per_base=1,effective_at=datetime.now(timezone.utc)-timedelta(days=1));self.db.add(rate);await self.db.commit();return row

    async def test_foreign_precisions_cash_change_and_API_disclosure(self):
        for places in range(5):
            row=await self.foreign(places);quantum=D(1).scaleb(-places);applied=D('1') if places==0 else D('1')+quantum
            body={'company_id':str(self.company_id),'branch_id':str(self.branch_id),'receivable_id':str(self.receivable.id),'payment_method':'cash','payment_currency_code':row.code,'original_amount':str(applied),'tendered_amount_original':str(applied+quantum),'idempotency_key':str(uuid4())}
            response=await self.client.post('/api/credit/settlements',json=body);self.assertEqual(response.status_code,200,response.text);value=response.json()
            self.assertEqual(value['base_places_snapshot'],2);self.assertEqual(value['payment_places_snapshot'],places)
            self.assertEqual(D(value['original_amount']),applied);self.assertEqual(D(value['change_amount_original']),quantum)
            repeated=await self.client.post('/api/credit/settlements',json=body);self.assertEqual(repeated.status_code,200);self.assertEqual(repeated.json()['id'],value['id']);self.assertEqual(repeated.json()['payment_places_snapshot'],places)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditSettlement).where(CreditSettlement.company_id==self.company_id))).scalar_one(),5)

    async def test_saved_precision_and_original_amount_survive_config_rate_change_and_expiry(self):
        foreign=await self.foreign(4)
        command=SettlementCreate(company_id=self.company_id,branch_id=self.branch_id,receivable_id=self.receivable.id,original_amount=D('1.0001'),payment_currency_code=foreign.code,payment_method='cash',idempotency_key=str(uuid4()))
        value=await self.credit.create_settlement(command,self.owner);self.assertEqual(value['payment_places_snapshot'],4)
        foreign.decimal_places=0;foreign.active=False;self.settings.currency_config_version+=1
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.company_id))).scalar_one();sub.status='expired';await self.db.commit()
        replay=await self.credit.create_settlement(command,self.owner)
        for field in ['id','base_places_snapshot','payment_places_snapshot','original_amount','tendered_amount_original','change_amount_original','exchange_rate_snapshot','exchange_rate_id','command_hash']:
            self.assertEqual(value[field],replay[field])
        with self.assertRaises(HTTPException) as denied:await self.credit.create_settlement(self.command(),self.owner)
        self.assertEqual(denied.exception.status_code,402)

    async def test_unsupported_base_precision_fails_before_any_collection_or_debt_effect(self):
        base=(await self.db.execute(select(CompanyCurrency).where(CompanyCurrency.company_id==self.company_id,CompanyCurrency.is_base.is_(True)))).scalar_one()
        original=D(self.receivable.outstanding_balance)
        for places in [0,1,3,4]:
            base.decimal_places=places;self.settings.decimal_places=places;await self.db.commit()
            with self.assertRaises(HTTPException) as denied:await self.credit.create_settlement(self.command(),self.owner)
            self.assertEqual(denied.exception.status_code,409)
            await self.db.refresh(self.receivable);self.assertEqual(self.receivable.outstanding_balance,original);self.assertEqual(self.receivable.amount_settled,0)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditSettlement).where(CreditSettlement.company_id==self.company_id))).scalar_one(),0)

    async def test_precision_immutable_and_no_missing_snapshot_for_new_proved_collection(self):
        value=await self.credit.create_settlement(self.command(),self.owner);row=await self.db.get(CreditSettlement,value['id'])
        for field,new in [('payment_places_snapshot',4),('base_places_snapshot',None)]:
            with self.subTest(field=field),self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text('UPDATE credit_settlements SET '+field+'=:value WHERE id=:id'),{'value':new,'id':row.id})
        copied={c.name:getattr(row,c.name) for c in CreditSettlement.__table__.columns};copied.update(id=uuid4(),receipt_number='SYN-'+str(uuid4()),idempotency_key=str(uuid4()),base_places_snapshot=None,payment_places_snapshot=None)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(insert(CreditSettlement).values(**copied))
        copied.update(command_hash=None,command_actor_type=None,command_actor_id=None,command_device_revision=None)
        await self.db.execute(insert(CreditSettlement).values(**copied));await self.db.commit()
        legacy=await self.db.get(CreditSettlement,copied['id']);disclosed=SettlementOut.model_validate(self.credit.settlement_view(legacy));self.assertIsNone(disclosed.base_places_snapshot);self.assertIsNone(disclosed.payment_places_snapshot)
        # Never backfill old unknown precision or promote its command proof.
        for statement in ["UPDATE credit_settlements SET base_places_snapshot=2,payment_places_snapshot=2 WHERE id=:id", "UPDATE credit_settlements SET command_hash='invented' WHERE id=:id"]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(statement),{'id':legacy.id})

    async def test_duplicate_independent_connections_keep_one_precision_and_collection(self):
        command=self.command();identity=self.user.id;company=self.company_id;recv=self.receivable.id
        await self.db.commit();await self.transaction.commit()
        async def collect():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,identity);actor=AuthActor(actor_type='user',company_id=company,role='owner',user=user,authenticated_session_version=user.session_version)
                return await CreditService(CreditRepository(db)).create_settlement(command,actor)
        one,two=await asyncio.wait_for(asyncio.gather(collect(),collect()),10)
        self.assertEqual(one['id'],two['id']);self.assertEqual((one['base_places_snapshot'],one['payment_places_snapshot']),(2,2))
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(func.count()).select_from(CreditSettlement).where(CreditSettlement.company_id==company))).scalar_one(),1)
            debt=await db.get(CreditReceivable,recv);self.assertEqual(debt.amount_settled,D('1'))

    async def test_reused_session_captures_current_committed_foreign_precision(self):
        foreign=await self.foreign(4);identity=foreign.id;company=self.company_id;recv=self.receivable.id
        await self.db.commit();await self.transaction.commit()
        async with AsyncSession(self.engine) as other:
            await other.execute(text('UPDATE company_currencies SET decimal_places=3 WHERE id=:id'),{'id':identity})
            await other.execute(text('UPDATE company_settings SET currency_config_version=currency_config_version+1 WHERE company_id=:company'),{'company':company})
            await other.commit()
        self.assertEqual(foreign.decimal_places,4)  # Genuine stale identity-map fixture.
        command=SettlementCreate(company_id=company,branch_id=self.branch_id,receivable_id=recv,original_amount=D('1.001'),payment_currency_code='X4',payment_method='cash',idempotency_key=str(uuid4()))
        result=await self.credit.create_settlement(command,self.owner)
        self.assertEqual(result['payment_places_snapshot'],3);self.assertEqual(result['original_amount'],D('1.001'))

    async def test_failure_after_snapshot_flush_rolls_back_collection_and_debt(self):
        command=self.command();company=self.company_id;receivable_id=self.receivable.id;before=D(self.receivable.outstanding_balance)
        async def fail(repo,receivable,settlement,audit):
            repo.db.add_all([receivable,settlement,audit]);await repo.db.flush();raise RuntimeError('Synthetic collection failure after snapshot flush')
        with patch.object(CreditRepository,'save_settlement',fail):
            with self.assertRaises(RuntimeError):await self.credit.create_settlement(command,self.owner)
        await self.db.rollback()
        async with AsyncSession(bind=self.connection,expire_on_commit=False,join_transaction_mode='create_savepoint') as db:
            debt=await db.get(CreditReceivable,receivable_id);self.assertEqual(debt.outstanding_balance,before);self.assertEqual(debt.amount_settled,0)
            self.assertEqual((await db.execute(select(func.count()).select_from(CreditSettlement).where(CreditSettlement.company_id==company))).scalar_one(),0)

    async def test_full_settlement_cannot_reduce_debt_for_zero_native_currency_units(self):
        foreign=await self.foreign(0)
        first=self.command();first.amount=D('29.99');await self.credit.create_settlement(first,self.owner)
        before=D(self.receivable.outstanding_balance);self.assertEqual(before,D('.01'))
        command=SettlementCreate(company_id=self.company_id,branch_id=self.branch_id,receivable_id=self.receivable.id,settle_full=True,payment_currency_code=foreign.code,payment_method='cash',idempotency_key=str(uuid4()))
        with self.assertRaises(HTTPException) as denied:await self.credit.create_settlement(command,self.owner)
        self.assertEqual(denied.exception.status_code,409)
        await self.db.refresh(self.receivable);self.assertEqual(self.receivable.outstanding_balance,D('.01'))
        self.assertEqual(self.receivable.amount_settled,D('29.99'))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditSettlement).where(CreditSettlement.company_id==self.company_id))).scalar_one(),1)
