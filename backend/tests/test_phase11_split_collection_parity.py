"""Affected tender/shift parity only; requires reviewed additive shared wiring."""
import unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from app.models import Employee
from app.shifts.service import ShiftService
from app.shifts.repository import ShiftRepository
import test_phase11_split_collection_api as fixtures

class SplitCollectionParityTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count

 async def test_first_party_receipt_field_is_original_proof_and_absent_for_legacy(self):
  original=await self.client.get(f'/api/sales/receipt/{self.c}/{self.orig}',headers=self.headers,params={'mark_reprint':'false'})
  self.assertEqual(original.status_code,200,original.text);self.assertNotIn('split_collection_accounting',original.json());self.assertIn('collection_accounting',original.json())
  posted=await self.post(await self.command());saved=posted.json();sale=saved['sale']
  fetched=await self.client.get(f'/api/sales/receipt/{self.c}/{sale["id"]}',headers=self.headers,params={'mark_reprint':'false'})
  self.assertEqual(fetched.status_code,200,fetched.text);value=fetched.json()
  self.assertEqual(value['split_collection_accounting'],sale['split_collection_accounting'])
  self.assertEqual(value['split_collection_accounting']['version'],'split-collection-receipt-v1')
  self.assertEqual([r['source_kind'] for r in value['split_collection_accounting']['legs']],['tender','collection'])
  original_bytes=await self.client.get(self.url+f'/receipt/{self.c}/{sale["id"]}',headers=self.headers)
  self.assertEqual(original_bytes.content,posted.content)

 async def test_actual_report_pagination_and_shift_cash_exclude_debt_and_original_change(self):
  employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'revenue_view':True};await self.db.commit()
  result=await self.post(await self.command());refund_id=result.json()['sale']['id'];await self.db.commit()
  service=ShiftService(ShiftRepository(self.db));native=await service._currency_activity(self.shift_id,'USD');summary=await service._base_summary(self.shift_id)
  from app.shifts.split_collection_accounting import activity
  self.assertIsNone((await activity(self.db,self.shift_id))['cash_refund_original'])
  self.assertEqual(native[:3],(D(8),D(10),D(2)))
  self.assertEqual(summary['cash_refunds_base'],D(10));self.assertEqual(summary['refunds_base'],D(12));self.assertEqual(summary['net_sales_base'],D(0));self.assertEqual(summary['cash_received_base'],D(10));self.assertEqual(summary['cash_paid_out_base'],D(10))
  start=datetime.now(timezone.utc)-timedelta(days=1);end=start+timedelta(days=2)
  params={'start':start.isoformat(),'end':end.isoformat(),'shift_id':str(self.shift_id),'limit':2};events=[];last=None
  for offset in [0,2,4]:
   response=await self.client.get(f'/api/reports/tender-flows/{self.c}',headers=self.headers,params={**params,'offset':offset});self.assertEqual(response.status_code,200,response.text);last=response.json();self.assertEqual(last['event_count'],6);events+=last['events']
  self.assertEqual(len({r['event_id'] for r in events}),6)
  refunds=[r for r in events if r['source_id']==refund_id]
  self.assertEqual(len(refunds),3);self.assertEqual(sum((D(r['applied_base']) for r in refunds),D(0)),D(-10));self.assertEqual(sum((D(r['debt_delta']) for r in refunds),D(0)),D(-2))
  self.assertEqual(sum((D(r['billed']) for r in last['revenue']),D(0)),D(0));self.assertFalse(last['provider_confirmed'])
  self.assertEqual(sum((D(r['known_net']) for r in last['cash_original_units']),D(0)),D(0))
