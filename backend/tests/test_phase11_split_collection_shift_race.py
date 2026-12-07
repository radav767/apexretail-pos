"""New original-source payout vs shift close, independent actual transactions."""
import asyncio,unittest
from uuid import uuid4
from decimal import Decimal as D
from fastapi import HTTPException
from app.shifts.service import ShiftService
from app.shifts.repository import ShiftRepository
from app.shifts.schema import ShiftClose
from app.models import CashierShift,CashierShiftCurrencySnapshot
from app.sales import split_collection_refunds as subject
from app.sales.split_collection_schema import SplitCollectionCreate
from sqlalchemy import select
import test_phase11_split_collection_api as fixtures
import test_phase11_split_collection_races as races

class SplitCollectionShiftRaceTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count
 work=races.SplitCollectionRaceTests.work

 async def test_refund_and_close_linearize_cash_and_preserve_exact_committed_recovery(self):
  body=await self.command();await self.db.commit()
  closing=ShiftClose(counted_balances=[{'currency_code':'USD','amount':'100'}],confirmed=True,idempotency_key=str(uuid4()))
  async def refund(db,actor):return await subject.create(db,actor,SplitCollectionCreate(**body))
  async def close(db,actor):return await ShiftService(ShiftRepository(db)).close(self.shift_id,closing,actor)
  refund_result,closed=await asyncio.wait_for(asyncio.gather(self.work(refund),self.work(close)),30)
  self.assertNotIsInstance(closed,Exception,str(closed))
  won=hasattr(refund_result,'body')
  if not won:self.assertIsInstance(refund_result,HTTPException);self.assertIn(refund_result.status_code,[400,409])
  shift=await self.db.get(CashierShift,self.shift_id,populate_existing=True);self.assertEqual(shift.status,'closed')
  currency=(await self.db.execute(select(CashierShiftCurrencySnapshot).where(CashierShiftCurrencySnapshot.shift_id==self.shift_id,CashierShiftCurrencySnapshot.currency_code=='USD'))).scalar_one()
  self.assertEqual(currency.cash_sales,D(8));self.assertEqual(currency.cash_settlements,D(2));self.assertEqual(currency.cash_refunds,D(10) if won else D(0))
  self.assertEqual(currency.expected_cash,D(100) if won else D(110));self.assertEqual(currency.counted_cash,D(100));self.assertEqual(currency.variance,D(0) if won else D(-10))
  self.assertEqual(shift.refunds_base,D(12) if won else D(0));self.assertEqual(shift.cash_refunds_base,D(10) if won else D(0));self.assertEqual(await self.stock(),100 if won else 99)
  if won:
   repeated=await self.work(refund);self.assertTrue(hasattr(repeated,'body'),str(repeated));self.assertEqual(repeated.body,refund_result.body)
