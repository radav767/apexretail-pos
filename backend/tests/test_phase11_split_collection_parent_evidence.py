"""Pure retained/unknown original discount proof, no DB/runtime/settings/provider."""
import unittest
from copy import deepcopy
from decimal import Decimal as D
from types import SimpleNamespace as Row
from uuid import uuid4
from fastapi import HTTPException
from app.sales.split_collection_business_copy import validate_original

class OriginalParentEvidenceTests(unittest.IsolatedAsyncioTestCase):
 def evidence(self):
  company,branch,device,original,client,item,product=[uuid4() for _ in range(7)]
  sale=Row(id=original,company_id=company,branch_id=branch,device_id=device,client_sale_id=client,original_sale_id=None,payment_method='split',base_currency_code='USD',subtotal_amount=D(10),tax_amount=D(2),total_amount=D(12),tax_inclusive=False,discount_amount=None,sale_discount_amount=None)
  line=Row(id=item,product_id=product,variant_id=None,variant_name_snapshot=None,quantity=D(1),unit_price=D(10),line_total=D(10),tax_amount=D(2),tax_rate_snapshot=D(20),tax_exempt_snapshot=False,selling_unit='each',product_name='Synthetic original',line_discount_amount=None)
  proof=Row(sale_id=original,company_id=company,branch_id=branch,device_id=device,client_sale_id=client,payload_hash='a'*64)
  tenders=[Row(id=uuid4(),method='cash',applied_base=D(8),applied_original=D(8),exchange_rate_snapshot=D(1),currency_places=2,currency_code='USD',exchange_rate_id=None,tendered_original=D(10),change_original=D(2)),Row(id=uuid4(),method='credit',applied_base=D(4),applied_original=D(4),exchange_rate_snapshot=D(1),currency_places=2,currency_code='USD',exchange_rate_id=None,tendered_original=D(0),change_original=D(0))]
  class DB:
   async def execute(self,query):return Row(scalars=lambda:Row(all=lambda:tenders))
  return DB(),sale,[line],proof,tenders
 async def test_nullable_components_stay_unknown_and_original_rows_are_not_changed(self):
  db,sale,items,proof,tenders=self.evidence();before=deepcopy([vars(sale),*[vars(i) for i in items],*[vars(t) for t in tenders]])
  value=await validate_original(db,sale,items,proof);self.assertIsNone(value['discount_amount']);self.assertIsNone(value['sale_discount_amount']);self.assertIsNone(value['line_components'][0]['line_discount_amount']);self.assertFalse(value['all_components_retained']);self.assertEqual(len(value['unretained_fields']),3)
  self.assertEqual(before,[vars(sale),*[vars(i) for i in items],*[vars(t) for t in tenders]])
 async def test_known_components_are_checked_without_assigning_unknown_residual(self):
  db,sale,items,proof,_=self.evidence();items[0].unit_price=D(12);items[0].line_discount_amount=D(1);sale.discount_amount=D(2)
  partial=await validate_original(db,sale,items,proof);self.assertEqual(partial['discount_amount'],'2');self.assertIsNone(partial['sale_discount_amount']);self.assertEqual(partial['line_components'][0]['line_discount_amount'],'1')
  sale.sale_discount_amount=D(1);complete=await validate_original(db,sale,items,proof);self.assertTrue(complete['all_components_retained'])
 async def test_original_largest_remainder_fx_allocation_is_preserved(self):
  from uuid import UUID
  db,sale,items,proof,tenders=self.evidence();sale.total_amount=sale.subtotal_amount=D('1.67');sale.tax_amount=D(0);items[0].unit_price=items[0].line_total=D('1.67');items[0].tax_amount=items[0].tax_rate_snapshot=D(0)
  cash=tenders[0];cash.id=UUID('11111111-1111-4111-8111-111111111111');cash.applied_original=cash.tendered_original=D(1);cash.change_original=D(0);cash.currency_code='FX0';cash.currency_places=0;cash.exchange_rate_id=uuid4();cash.exchange_rate_snapshot=D(3);cash.applied_base=D('.34')
  second=deepcopy(cash);second.id=UUID('22222222-2222-4222-8222-222222222222');second.applied_base=D('.33');tenders.insert(1,second);tenders[-1].applied_base=tenders[-1].applied_original=D(1)
  before=deepcopy([vars(t) for t in tenders]);value=await validate_original(db,sale,items,proof);self.assertIsNone(value['discount_amount']);self.assertEqual([vars(t) for t in tenders],before)
  cash.applied_base=D('.33');second.applied_base=D('.34')
  with self.assertRaises(HTTPException):await validate_original(db,sale,items,proof)
 async def test_malformed_known_components_frozen_totals_native_change_and_source_proof_fail(self):
  for failure in ['negative_line','unfunded_line','negative_wide','unfunded_wide','wrong_total_discount','tax','change','credit_precision','source_proof']:
   db,sale,items,proof,tenders=self.evidence()
   if failure=='negative_line':items[0].line_discount_amount=D(-1)
   if failure=='unfunded_line':items[0].line_discount_amount=D(1)
   if failure=='negative_wide':sale.sale_discount_amount=D(-1)
   if failure=='unfunded_wide':sale.sale_discount_amount=D(1)
   if failure=='wrong_total_discount':sale.discount_amount=D(1)
   if failure=='tax':items[0].tax_amount=D(1)
   if failure=='change':tenders[0].change_original=D(1)
   if failure=='credit_precision':tenders[1].currency_places=1
   if failure=='source_proof':proof.client_sale_id=uuid4()
   with self.subTest(failure=failure),self.assertRaises(HTTPException):await validate_original(db,sale,items,proof)
