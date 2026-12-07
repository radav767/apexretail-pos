"""Independent-session Sale mutex acceptance; no actual provider cash movement."""
import asyncio,unittest
from uuid import uuid4
from decimal import Decimal as D
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.credit.service import CreditService
from app.credit.repository import CreditRepository
from app.credit.schema import SettlementCreate
from app.models import CreditReceivable,CreditSettlement
from app.models.split_collection_refund import SplitCollectionRefund
from app.sales import split_collection_refunds as subject
from app.sales.split_collection_schema import SplitCollectionCreate
import test_phase11_split_collection_api as fixtures

class SplitCollectionRaceTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count

 async def work(self,operation):
  async with AsyncSession(self.engine,expire_on_commit=False) as db:
   actor=await resolve_auth_actor(self.headers['Authorization'][7:],db)
   try:
    value=await operation(db,actor)
    await db.commit()
    return value
   except Exception as error:
    await db.rollback()
    return error

 async def test_distinct_full_requests_have_one_stock_and_cash_owner(self):
  first=await self.command();second={**first,'request_id':str(uuid4())};await self.db.commit()
  async def refund(db,actor,body):return await subject.create(db,actor,SplitCollectionCreate(**body))
  rows=await asyncio.wait_for(asyncio.gather(self.work(lambda d,a:refund(d,a,first)),self.work(lambda d,a:refund(d,a,second))),30)
  self.assertEqual(sum(hasattr(r,'body') for r in rows),1,str(rows))
  loser=next(r for r in rows if not hasattr(r,'body'));self.assertIsInstance(loser,HTTPException);self.assertIn(loser.status_code,[400,409])
  self.assertEqual(await self.stock(),100);self.assertEqual(await self.count(SplitCollectionRefund),1)

 async def test_collection_and_refund_serialize_original_sale_without_partial_effects(self):
  body=await self.command();await self.db.commit()
  async def refund(db,actor):return await subject.create(db,actor,SplitCollectionCreate(**body))
  async def collect(db,actor):return await CreditService(CreditRepository(db)).create_settlement(SettlementCreate(**{**self.collection_body,'amount':'1','idempotency_key':str(uuid4())}),actor)
  refund_result,collection_result=await asyncio.wait_for(asyncio.gather(self.work(refund),self.work(collect)),30)
  success_refund=hasattr(refund_result,'body')
  if success_refund:
   self.assertIsInstance(collection_result,HTTPException);self.assertEqual(collection_result.status_code,409)
   self.assertEqual(await self.stock(),100);self.assertEqual(await self.count(SplitCollectionRefund),1);self.assertEqual(await self.count(CreditSettlement),1)
  else:
   self.assertIsInstance(refund_result,HTTPException);self.assertEqual(refund_result.status_code,409)
   self.assertNotIsInstance(collection_result,Exception)
   self.assertEqual(await self.stock(),99);self.assertEqual(await self.count(SplitCollectionRefund),0);self.assertEqual(await self.count(CreditSettlement),2)
  recv=await self.db.get(CreditReceivable,self.recv,populate_existing=True)
  self.assertEqual(recv.outstanding_balance,D(0) if success_refund else D(1))
  self.assertEqual(recv.amount_settled,D(2) if success_refund else D(3))
