"""Actual first-party API persistence for new original C10/C11 funding path.
Only a coordinator-provisioned disposable database/env may run this module.
"""
import asyncio,json,unittest
from uuid import UUID,uuid4
from decimal import Decimal as D
from unittest.mock import patch
from sqlalchemy import select,func,text,update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import DBAPIError
from app.main import app
from app.models import Customer,Employee,PosSession,InventoryBalance,InventoryMovement,Sale,SaleItem,CreditReceivable,CreditSettlement,CreditRefundAdjustment,RefundCommandReceipt
from app.models.split_collection_refund import SplitCollectionRefund,SplitCollectionAllocation
from app.auth.security import hash_session_token
from app.auth.dependencies import AuthActor
from app.employees.permissions import normalize_permissions
from app.core.config import get_settings
from app.sales import split_collection_refunds as subject
from app.sales.split_collection_schema import SplitCollectionCreate
import test_phase11_procurement as fixtures

class SplitCollectionAPITests(unittest.IsolatedAsyncioTestCase):
 cleanup=fixtures.ProcurementTests.cleanup
 async def asyncSetUp(self):
  await fixtures.ProcurementTests.asyncSetUp(self)
  self.c,self.b,self.p,self.e,self.did,self.sid=self.company.id,self.branch.id,self.product.id,self.employee.id,self.device.id,self.session.id
  self.employee.permissions={**self.employee.permissions,'sales_process':True,'sales_refund':True,'sales_history_view':True,'credit_sales':True,'credit_settlements':True,'shifts_open':True,'shifts_close':True}
  token='synthetic-combined-'+uuid4().hex;self.session.token_hash=hash_session_token(token);self.headers={'Authorization':'Bearer '+token}
  customer=Customer(company_id=self.c,customer_code='COMBINED',name='Synthetic combined debtor',credit_enabled=True,unlimited_credit=False,credit_limit=100);self.db.add(customer);await self.db.commit();self.cid=customer.id
  opened=await self.client.post('/api/shifts/open',headers=self.headers,json={'opening_balances':[{'currency_code':'USD','amount':'100'}],'idempotency_key':str(uuid4())});self.assertEqual(opened.status_code,200,opened.text);self.shift_id=UUID(opened.json()['id'])
  body={'contract_version':'split-v2','company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.did),'assignment_revision':1,'shift_id':str(self.shift_id),'currency_config_version':1,'client_sale_id':str(uuid4()),'customer_id':str(self.cid),'expected_total':'12.00','items':[{'product_id':str(self.p),'quantity':'1'}],'tenders':[{'id':str(uuid4()),'method':'cash','currency_code':'USD','applied_original':'8','tendered_original':'10','applied_base':'8','exchange_rate_snapshot':'1'},{'id':str(uuid4()),'method':'credit','currency_code':'USD','applied_original':'4','applied_base':'4','exchange_rate_snapshot':'1'}]}
  sold=await self.client.post('/api/sales/v2/split',headers=self.headers,json=body);self.assertEqual(sold.status_code,200,sold.text);self.orig=UUID(sold.json()['sale']['id']);self.original_sale_body=body;self.item_id=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.orig))).scalar_one();self.recv=(await self.db.execute(select(CreditReceivable.id).where(CreditReceivable.sale_id==self.orig))).scalar_one()
  self.collection_body={'company_id':str(self.c),'branch_id':str(self.b),'receivable_id':str(self.recv),'amount':'2','payment_method':'cash','idempotency_key':str(uuid4())};collected=await self.client.post('/api/credit/settlements',headers=self.headers,json=self.collection_body);self.assertEqual(collected.status_code,200,collected.text);self.collection_id=UUID(collected.json()['id'])
  await self.db.commit();await self.transaction.commit() # Genuine source commit, not deferred constraints hidden by rollback fixture.
  self.url='/api/sales/v4/split-credit-refunds'
 def review_body(self,quantity='1'):
  return dict(contract_version='split-collection-refund-v1',request_id=str(uuid4()),company_id=str(self.c),branch_id=str(self.b),device_id=str(self.did),assignment_revision=1,shift_id=str(self.shift_id),original_sale_id=str(self.orig),reason='Synthetic original returned goods',items=[{'sale_item_id':str(self.item_id),'quantity':quantity}])
 async def command(self,quantity='1'):
  body=self.review_body(quantity);r=await self.client.post(self.url+'/review',headers=self.headers,json=body);self.assertEqual(r.status_code,200,r.text);p=r.json();keys={'source_kind','source_id','source_command_hash','payment_currency_code','payment_places_snapshot','exchange_rate_id','exchange_rate_snapshot','amount_base','amount_original'}
  return {**body,'expected_total':p['requested_base'],'expected_debt_reduction':p['debt_reduction_base'],'expected_original_cash_base':p['original_cash_base'],'expected_collected_cash_base':p['collected_cash_base'],'allocations':[{k:v for k,v in row.items() if k in keys} for row in p['allocations']]}
 async def post(self,body,code=200):
  r=await self.client.post(self.url,headers=self.headers,json=body);self.assertEqual(r.status_code,code,r.text);return r
 async def stock(self):return (await self.db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.c,InventoryBalance.product_id==self.p))).scalar_one()
 async def count(self,model):return (await self.db.execute(select(func.count()).select_from(model).where(model.company_id==self.c))).scalar_one()
 async def test_full_three_source_post_owns_stock_debt_native_cash_and_exact_response(self):
  body=await self.command();self.assertEqual([body[k] for k in ['expected_total','expected_debt_reduction','expected_original_cash_base','expected_collected_cash_base']],['12.00','2.00','8.00','2.00'])
  first=await self.post(body);value=first.json();self.assertFalse(value['provider_invoked']);self.assertFalse(value['release_enabled']);self.assertTrue(value['accounting']['recorded_cash_accounting']);self.assertEqual(await self.stock(),100)
  self.assertEqual(await self.count(SplitCollectionRefund),1);self.assertEqual(await self.count(SplitCollectionAllocation),2);self.assertEqual(await self.count(CreditRefundAdjustment),1);self.assertEqual(await self.count(CreditSettlement),1)
  recv=await self.db.get(CreditReceivable,self.recv,populate_existing=True);self.assertEqual((recv.original_amount,recv.amount_settled,recv.amount_credited,recv.outstanding_balance),(D(4),D(2),D(2),D(0)))
  await self.db.commit();self.assertEqual((await self.post(body)).content,first.content)
  old=get_settings().split_collection_refund_mode;get_settings().split_collection_refund_mode='disabled'
  try:self.assertEqual((await self.post(body)).content,first.content)
  finally:get_settings().split_collection_refund_mode=old
  fetched=await self.client.get(self.url+f'/receipt/{self.c}/{value["sale"]["id"]}');self.assertEqual(fetched.status_code,200,fetched.text);self.assertEqual(fetched.content,first.content)
 async def test_partial_final_residuals_and_original_request_not_replaced(self):
  first=await self.command('.5');a=await self.post(first);self.assertEqual(await self.stock(),D('99.5'));self.assertEqual(first['expected_debt_reduction'],'2.00');self.assertEqual(first['expected_original_cash_base'],'4.00');self.assertEqual(first['expected_collected_cash_base'],'0.00')
  second=await self.command('.5');b=await self.post(second);self.assertEqual((second['expected_debt_reduction'],second['expected_original_cash_base'],second['expected_collected_cash_base']),('0.00','4.00','2.00'));self.assertEqual(await self.stock(),100);self.assertEqual((await self.post(first)).content,a.content);self.assertEqual((await self.post(second)).content,b.content)
  changed={**first,'reason':'Changed retained body'};await self.post(changed,409)
 async def test_post_flush_result_failure_rolls_every_new_effect_back(self):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement);original=subject.response_bytes
  async def fail(*args):await original(*args);raise RuntimeError('Synthetic after allocation/header flush failure')
  with patch.object(subject,'response_bytes',new=fail):await self.post(body,500)
  self.assertEqual(await self.stock(),before);self.assertEqual(await self.count(InventoryMovement),moves);self.assertEqual(await self.count(SplitCollectionRefund),0);self.assertEqual(await self.count(SplitCollectionAllocation),0);self.assertIsNone(await self.db.get(RefundCommandReceipt,UUID(body['request_id'])));await self.db.commit();await self.post(body)
 async def test_current_identity_role_mode_and_unknown_original_sources_fail_before_effects(self):
  body=await self.command();await self.post({**body,'company_id':str(uuid4())},403);await self.post({**body,'assignment_revision':2},403)
  old=get_settings().split_collection_refund_mode;get_settings().split_collection_refund_mode='disabled'
  try:await self.post(body,503)
  finally:get_settings().split_collection_refund_mode=old
  employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_refund':False};await self.db.commit();await self.post(body,403);self.assertEqual(await self.stock(),99);self.assertEqual(await self.count(SplitCollectionRefund),0)
 async def test_independent_duplicate_post_returns_one_original_response(self):
  body=await self.command();await self.db.commit()
  async def work():
   async with AsyncSession(self.engine,expire_on_commit=False) as db:
    from app.auth.dependencies import resolve_auth_actor
    actor=await resolve_auth_actor(self.headers['Authorization'][7:],db)
    try:return await subject.create(db,actor,SplitCollectionCreate(**body))
    except Exception as e:return e
  rows=await asyncio.wait_for(asyncio.gather(work(),work()),30);self.assertTrue(all(hasattr(r,'body') for r in rows),str(rows));self.assertEqual(rows[0].body,rows[1].body);self.assertEqual(await self.stock(),100);self.assertEqual(await self.count(SplitCollectionRefund),1)
