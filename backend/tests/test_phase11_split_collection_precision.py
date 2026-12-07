"""Actual original source precision0–4, changed catalog and final residuals."""
import unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import UUID,uuid4
from sqlalchemy import select
from app.models import Customer,CompanyCurrency,CompanySetting,CurrencyExchangeRate,SaleItem,CreditReceivable
from app.auth.security import hash_session_token
import test_phase11_procurement as procurement
import test_phase11_split_collection_api as fixture

class SplitCollectionPrecisionTests(unittest.IsolatedAsyncioTestCase):
 cleanup=procurement.ProcurementTests.cleanup
 command=fixture.SplitCollectionAPITests.command
 review_body=fixture.SplitCollectionAPITests.review_body
 post=fixture.SplitCollectionAPITests.post
 stock=fixture.SplitCollectionAPITests.stock
 count=fixture.SplitCollectionAPITests.count
 async def asyncSetUp(self):
  await procurement.ProcurementTests.asyncSetUp(self)
  self.c,self.b,self.p,self.e,self.did=self.company.id,self.branch.id,self.product.id,self.employee.id,self.device.id
  self.places=int(self._testMethodName[-1]);p=self.places
  self.employee.permissions={**self.employee.permissions,'sales_process':True,'sales_refund':True,'sales_history_view':True,'credit_sales':True,'credit_settlements':True,'shifts_open':True,'shifts_close':True}
  token='synthetic-combined-precision-'+uuid4().hex;self.session.token_hash=hash_session_token(token);self.headers={'Authorization':'Bearer '+token}
  settings=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();settings.multi_currency_enabled=True;settings.currency_config_version=2
  cash=CompanyCurrency(company_id=self.c,code='T'+str(p)+'X',display_name='Synthetic original tender',symbol='T',decimal_places=p,cash_accepted=True,active=True,is_base=False)
  col=CompanyCurrency(company_id=self.c,code='C'+str(p)+'X',display_name='Synthetic genuine collection',symbol='C',decimal_places=p,cash_accepted=True,active=True,is_base=False)
  self.db.add_all([cash,col]);await self.db.flush()
  self.cash_native='8.0001' if p==4 else '24';cash_rate='1.0000125' if p==4 else '3';self.collection_native='4.0001' if p==4 else '4';col_rate='2.00005' if p==4 else '2'
  rates=[CurrencyExchangeRate(company_id=self.c,currency_id=row.id,currency_code=row.code,foreign_units_per_base=D(rate),effective_at=datetime.now(timezone.utc)-timedelta(days=1)) for row,rate in [(cash,cash_rate),(col,col_rate)]];self.db.add_all(rates)
  customer=Customer(company_id=self.c,customer_code='COMBINED',name='Synthetic frozen FX debtor',credit_enabled=True,unlimited_credit=False,credit_limit=100);self.db.add(customer);await self.db.commit();self.cid=customer.id;self.cash_code,self.collection_code=cash.code,col.code
  opened=await self.client.post('/api/shifts/open',headers=self.headers,json={'opening_balances':[{'currency_code':'USD','amount':'100'},{'currency_code':cash.code,'amount':'0'},{'currency_code':col.code,'amount':'0'}],'idempotency_key':str(uuid4())});self.assertEqual(opened.status_code,200,opened.text);self.shift_id=UUID(opened.json()['id'])
  body={'contract_version':'split-v2','company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.did),'assignment_revision':1,'shift_id':str(self.shift_id),'currency_config_version':2,'client_sale_id':str(uuid4()),'customer_id':str(self.cid),'expected_total':'12.00','items':[{'product_id':str(self.p),'quantity':'1'}],'tenders':[{'id':str(uuid4()),'method':'cash','currency_code':cash.code,'applied_original':self.cash_native,'tendered_original':'10.0001' if p==4 else '30','applied_base':'8','exchange_rate_id':str(rates[0].id),'exchange_rate_snapshot':cash_rate},{'id':str(uuid4()),'method':'credit','currency_code':'USD','applied_original':'4','applied_base':'4','exchange_rate_snapshot':'1'}]}
  sold=await self.client.post('/api/sales/v2/split',headers=self.headers,json=body);self.assertEqual(sold.status_code,200,sold.text);self.orig=UUID(sold.json()['sale']['id']);self.item_id=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.orig))).scalar_one();self.recv=(await self.db.execute(select(CreditReceivable.id).where(CreditReceivable.sale_id==self.orig))).scalar_one()
  collected=await self.client.post('/api/credit/settlements',headers=self.headers,json={'company_id':str(self.c),'branch_id':str(self.b),'receivable_id':str(self.recv),'amount':'2','payment_method':'cash','payment_currency_code':col.code,'original_amount':self.collection_native,'tendered_amount_original':'6.0001' if p==4 else '6','exchange_rate_id':str(rates[1].id),'exchange_rate_snapshot':col_rate,'currency_config_version':2,'idempotency_key':str(uuid4())});self.assertEqual(collected.status_code,200,collected.text)
  # Current catalog cannot replace saved original rates/precision/opening snapshots.
  cash.decimal_places=(p+1)%5;col.decimal_places=(p+1)%5;cash.active=False;col.active=False;settings.currency_config_version=3
  for row in [cash,col]:self.db.add(CurrencyExchangeRate(company_id=self.c,currency_id=row.id,currency_code=row.code,foreign_units_per_base=99,effective_at=datetime.now(timezone.utc)))
  await self.db.commit();await self.transaction.commit();self.url='/api/sales/v4/split-credit-refunds'
 async def verify(self):
  first=await self.command('.9');self.assertEqual([first[k] for k in ['expected_total','expected_debt_reduction','expected_original_cash_base','expected_collected_cash_base']],['10.80','2.00','8.00','0.80'])
  a=await self.post(first);second=await self.command('.1');self.assertEqual([second[k] for k in ['expected_total','expected_debt_reduction','expected_original_cash_base','expected_collected_cash_base']],['1.20','0.00','0.00','1.20']);b=await self.post(second)
  self.assertEqual(await self.stock(),100)
  rows=first['allocations']+second['allocations'];self.assertTrue(all(r['payment_places_snapshot']==self.places for r in rows));self.assertTrue(all(D(r['exchange_rate_snapshot'])!=99 for r in rows))
  self.assertEqual(sum((D(r['amount_original']) for r in rows if r['source_kind']=='tender'),D(0)),D(self.cash_native));self.assertEqual(sum((D(r['amount_original']) for r in rows if r['source_kind']=='collection'),D(0)),D(self.collection_native))
  if self.places==4:self.assertEqual([r['amount_original'] for r in rows if r['source_kind']=='collection'],['1.6000','2.4001'])
  self.assertEqual((await self.post(first)).content,a.content);self.assertEqual((await self.post(second)).content,b.content)
 async def test_saved_foreign_precision_p0(self):await self.verify()
 async def test_saved_foreign_precision_p1(self):await self.verify()
 async def test_saved_foreign_precision_p2(self):await self.verify()
 async def test_saved_foreign_precision_p3(self):await self.verify()
 async def test_saved_foreign_precision_p4(self):await self.verify()
