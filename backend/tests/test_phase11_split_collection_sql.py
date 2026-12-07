"""New AU guard qualification; coordinator-only isolated persistence fixture."""
import unittest,json,hashlib
from decimal import Decimal as D
from unittest.mock import patch
from sqlalchemy import text,event
from sqlalchemy.exc import DBAPIError
from app.models import InventoryMovement,RefundCommandReceipt
from app.models.split_collection_refund import SplitCollectionRefund,SplitCollectionAllocation
import test_phase11_split_collection_api as fixtures
from app.sales import split_collection_refunds as subject

class SplitCollectionSQLTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count

 async def assert_no_new_effect(self,body,before,moves):
  self.assertEqual(await self.stock(),before)
  self.assertEqual(await self.count(InventoryMovement),moves)
  self.assertEqual(await self.count(SplitCollectionRefund),0)
  self.assertEqual(await self.count(SplitCollectionAllocation),0)
  from uuid import UUID
  self.assertIsNone(await self.db.get(RefundCommandReceipt,UUID(body['request_id'])))

 async def test_deferred_guard_rejects_corrupt_native_allocation_and_rolls_back(self):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement)
  original=SplitCollectionAllocation.__init__
  def corrupt(instance,**values):
   values['amount_original']+=D('.01')
   original(instance,**values)
  with patch.object(SplitCollectionAllocation,'__init__',new=corrupt):await self.post(body,409)
  await self.assert_no_new_effect(body,before,moves)

 async def test_deferred_sale_guard_rejects_missing_new_proof_even_without_response_builder(self):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement);observed=[]
  def database_failure(context):observed.append('Combined refund requires its own immutable proof' in str(context.original_exception))
  async def omitted(*args,**kwargs):return '{}'
  event.listen(self.engine.sync_engine,'handle_error',database_failure)
  try:
   with patch.object(subject,'response_bytes',new=omitted):await self.post(body,409)
  finally:event.remove(self.engine.sync_engine,'handle_error',database_failure)
  self.assertTrue(any(observed),'Expected actual deferred PostgreSQL missing-proof guard')
  await self.assert_no_new_effect(body,before,moves)

 async def test_deferred_guard_binds_saved_receipt_total_to_actual_refund(self):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement)
  original=SplitCollectionRefund.__init__;observed=[]
  def database_failure(context):observed.append('Combined saved receipt differs from original committed refund evidence' in str(context.original_exception))
  def corrupt(instance,**values):
   value=json.loads(values['result_json']);value['sale']['total_amount']='-999'
   values['result_json']=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
   values['result_sha256']=hashlib.sha256(values['result_json'].encode()).hexdigest();original(instance,**values)
  event.listen(self.engine.sync_engine,'handle_error',database_failure)
  try:
   with patch.object(SplitCollectionRefund,'__init__',new=corrupt):await self.post(body,409)
  finally:event.remove(self.engine.sync_engine,'handle_error',database_failure)
  self.assertTrue(any(observed),'Expected actual deferred PostgreSQL original-receipt guard, not application prevalidation')
  await self.assert_no_new_effect(body,before,moves)

 async def test_deferred_guard_binds_display_rows_after_trusted_projection_and_digest(self):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement)
  original=SplitCollectionRefund.__init__;observed=[]
  def database_failure(context):observed.append('Combined receipt disclosure differs from immutable original source allocations' in str(context.original_exception))
  def corrupt(instance,**values):
   value=json.loads(values['result_json']);value['sale']['split_collection_accounting']['rows'][2][1]='999.00 USD'
   values['result_json']=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
   values['result_sha256']=hashlib.sha256(values['result_json'].encode()).hexdigest();original(instance,**values)
  event.listen(self.engine.sync_engine,'handle_error',database_failure)
  try:
   with patch.object(SplitCollectionRefund,'__init__',new=corrupt):await self.post(body,409)
  finally:event.remove(self.engine.sync_engine,'handle_error',database_failure)
  self.assertTrue(any(observed),'Expected actual deferred PostgreSQL new disclosure guard')
  await self.assert_no_new_effect(body,before,moves)

 async def test_committed_header_and_allocations_cannot_be_mutated(self):
  await self.post(await self.command());await self.db.commit()
  for table in ['split_collection_refunds','split_collection_allocations']:
   for operation in ['UPDATE '+table+' SET company_id=company_id','DELETE FROM '+table]:
    with self.assertRaises(DBAPIError):
     async with self.db.begin_nested():
      await self.db.execute(text(operation+' WHERE company_id=:company'),{'company':self.c})
  self.assertEqual(await self.count(SplitCollectionRefund),1)
  self.assertEqual(await self.count(SplitCollectionAllocation),2)
