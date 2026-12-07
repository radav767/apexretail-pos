"""Legacy committed original proof adoption; no legacy input/guard alteration."""
import unittest
from uuid import uuid4
from sqlalchemy import select
from app.models import SaleTender
from app.models.split_collection_refund import SplitCollectionRefund
import test_phase11_split_collection_api as fixtures

class SplitCollectionCompatibilityTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count

 async def test_legacy_committed_request_recovers_after_new_namespace_adoption(self):
  tenders=(await self.db.execute(select(SaleTender).where(SaleTender.sale_id==self.orig))).scalars().all()
  ids={r.method:str(r.id) for r in tenders}
  body={**self.review_body('.25'),'contract_version':'split-refund-v2','expected_total':'3.00','allocations':[{'tender_id':ids['credit'],'kind':'debt_reduction','amount_base':'2','amount_original':'2'},{'tender_id':ids['cash'],'kind':'paid_refund','amount_base':'1','amount_original':'1'}]}
  endpoint='/api/sales/v2/split/refunds'
  first=await self.client.post(endpoint,headers=self.headers,json=body);self.assertEqual(first.status_code,200,first.text)
  next_body=await self.command('.75')
  self.assertEqual([next_body[k] for k in ['expected_total','expected_debt_reduction','expected_original_cash_base','expected_collected_cash_base']],['9.00','0.00','7.00','2.00'])
  await self.post(next_body);self.assertEqual(await self.stock(),100);self.assertEqual(await self.count(SplitCollectionRefund),1)
  replay=await self.client.post(endpoint,headers=self.headers,json=body);self.assertEqual(replay.status_code,200,replay.text);self.assertEqual(replay.content,first.content)
  rejected=await self.client.post(endpoint,headers=self.headers,json={**body,'request_id':str(uuid4())});self.assertEqual(rejected.status_code,409,rejected.text)
  self.assertIn('adopted',rejected.text)
