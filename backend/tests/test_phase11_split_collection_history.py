"""New read-only source ledger and truthful legacy adoption boundary."""
import unittest
from uuid import uuid4
from datetime import datetime,timezone
from decimal import Decimal as D
from sqlalchemy import select
from app.models import Employee,PosSession,SaleTender
from app.core.config import get_settings
import test_phase11_split_collection_api as fixtures

class SplitCollectionHistoryTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count
 async def read(self,offset=0):
  r=await self.client.get(self.url+f'/history/{self.c}/{self.orig}',headers=self.headers,params={'limit':1,'offset':offset});self.assertEqual(r.status_code,200,r.text);return r.json()
 async def test_adopted_source_pagination_budgets_mode_closed_and_legacy_read_boundary(self):
  old=f'/api/sales/v2/split/history/{self.c}/{self.orig}'
  before=await self.client.get(old,headers=self.headers);self.assertEqual(before.status_code,200,before.text);self.assertEqual(before.json()['contract_version'],'split-history-v2')
  await self.post(await self.command('.5'));await self.post(await self.command('.5'))
  rejected=await self.client.get(old,headers=self.headers);self.assertEqual(rejected.status_code,409,rejected.text);self.assertIn('/sales/v4/',rejected.text)
  mode=get_settings().split_collection_refund_mode;get_settings().split_collection_refund_mode='disabled'
  try:a,b=await self.read(0),await self.read(1)
  finally:get_settings().split_collection_refund_mode=mode
  self.assertTrue(a['ledger_matches']);self.assertEqual(a['contract_version'],'split-collection-history-v1');self.assertEqual(a['refund_count'],2);self.assertEqual(len(a['refunds']),1);self.assertNotEqual(a['refunds'][0]['id'],b['refunds'][0]['id'])
  totals={k:D(v) for k,v in a['totals'].items()};self.assertEqual((totals['original_cash_refunded_base'],totals['collected_cash_refunded_base'],totals['debt_reduced_base'],totals['outstanding_base']),(D(8),D(2),D(2),D(0)))
  self.assertEqual((D(a['net_billed_base']),D(a['net_recorded_cash_base'])),(D(0),D(0)))
  self.assertEqual(D(a['original_cash_sources'][0]['remaining_native']),D(0));self.assertEqual(D(a['collection_sources'][0]['remaining_native']),D(0));self.assertFalse(a['provider_confirmed']);self.assertEqual(await self.stock(),100)
 async def test_mixed_legacy_and_new_sources_are_aggregated_independently(self):
  tenders=(await self.db.execute(select(SaleTender).where(SaleTender.sale_id==self.orig))).scalars().all();ids={r.method:str(r.id) for r in tenders}
  body={**self.review_body('.25'),'contract_version':'split-refund-v2','expected_total':'3','allocations':[{'tender_id':ids['credit'],'kind':'debt_reduction','amount_base':'2','amount_original':'2'},{'tender_id':ids['cash'],'kind':'paid_refund','amount_base':'1','amount_original':'1'}]}
  r=await self.client.post('/api/sales/v2/split/refunds',headers=self.headers,json=body);self.assertEqual(r.status_code,200,r.text);await self.post(await self.command('.75'))
  value=await self.read();self.assertTrue(value['ledger_matches']);self.assertEqual(value['refund_count'],2)
  self.assertEqual(D(value['original_cash_sources'][0]['refunded_base']),D(8));self.assertEqual(D(value['collection_sources'][0]['refunded_base']),D(2));self.assertEqual(D(value['totals']['refunded_base']),D(12));self.assertEqual(D(value['net_recorded_cash_base']),D(0))
 async def test_current_tenant_role_and_revocation_precede_source_disclosure(self):
  r=await self.client.get(self.url+f'/history/{uuid4()}/{self.orig}',headers=self.headers);self.assertEqual(r.status_code,403,r.text)
  employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_history_view':False,'sales_refund':False};await self.db.commit()
  for path in [self.url+f'/history/{self.c}/{self.orig}',f'/api/sales/v2/split/history/{self.c}/{self.orig}']:
   r=await self.client.get(path,headers=self.headers);self.assertEqual(r.status_code,403,r.text)
  employee.permissions={**employee.permissions,'sales_history_view':True,'sales_refund':True};session=await self.db.get(PosSession,self.sid);session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
  r=await self.client.get(self.url+f'/history/{self.c}/{self.orig}',headers=self.headers);self.assertEqual(r.status_code,401,r.text)
