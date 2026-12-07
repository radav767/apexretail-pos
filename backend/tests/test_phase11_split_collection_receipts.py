"""Pure new receipt projection; does not import runtime settings or contact a DB."""
import unittest
from copy import deepcopy
from fastapi import HTTPException
from app.sales.split_collection_receipts import disclosure

class SplitCollectionReceiptTests(unittest.TestCase):
 def evidence(self):
  return {'base_currency_code':'USD','debt_reduction_base':'2.00','original_cash_base':'8.00','collected_cash_base':'2.00','allocations':[
   {'source_kind':'tender','source_id':'11111111-1111-4111-8111-111111111111','payment_currency_code':'X0','payment_places_snapshot':0,'amount_original':'24','amount_base':'8.00','exchange_rate_snapshot':'3.0000000000'},
   {'source_kind':'collection','source_id':'22222222-2222-4222-8222-222222222222','payment_currency_code':'X4','payment_places_snapshot':4,'amount_original':'4.0001','amount_base':'2.00','exchange_rate_snapshot':'2.0000500000'}]}
 def test_distinct_sources_and_saved_native_precisions_are_preserved(self):
  source=self.evidence();unchanged=deepcopy(source);value=disclosure(source,'33333333-3333-4333-8333-333333333333','-12')
  self.assertEqual(source,unchanged);self.assertEqual(value['version'],'split-collection-receipt-v1');self.assertFalse(value['provider_confirmed'])
  self.assertIn(['Original cash tender','24 X0'],value['rows']);self.assertIn(['Original cash collection','4.0001 X4'],value['rows'])
  self.assertIn(['Debt reduction','2.00 USD'],value['rows']);self.assertIn(['Collected-credit cash reversal','2.00 USD'],value['rows'])
  self.assertEqual([r['source_kind'] for r in value['legs']],['tender','collection'])
 def test_unknown_or_inconsistent_original_values_fail_closed(self):
  for mutation in ['precision','duplicate','base','nonfinite','zero_native']:
   value=self.evidence()
   if mutation=='precision':value['allocations'][1]['payment_places_snapshot']=None
   if mutation=='duplicate':value['allocations'].append(value['allocations'][0])
   if mutation=='base':value['original_cash_base']='7.99'
   if mutation=='nonfinite':value['debt_reduction_base']='NaN'
   if mutation=='zero_native':value['allocations'][0]['amount_original']='0'
   with self.subTest(mutation=mutation),self.assertRaises(HTTPException):disclosure(value,'33333333-3333-4333-8333-333333333333','-12')
 def test_resource_bound_precedes_source_iteration(self):
  value=self.evidence();value['allocations']=[None]*521
  with self.assertRaises(HTTPException):disclosure(value,'33333333-3333-4333-8333-333333333333','-12')
