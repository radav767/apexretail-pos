"""Actual original C10 largest-remainder tender proof in new C11 credit note."""
import unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import UUID,uuid4
from sqlalchemy import select
from app.models import CompanySetting,CompanyCurrency,CurrencyExchangeRate,SaleItem,CreditReceivable,SaleTender
import test_phase11_split_collection_api as fixtures

class SplitCollectionParentResidualTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count
 async def test_actual_original_fx_residual_and_unknown_discounts_survive_credit_note(self):
  close=await self.client.post(f'/api/shifts/{self.shift_id}/close',headers=self.headers,json={'counted_balances':[{'currency_code':'USD','amount':'110'}],'confirmed':True,'idempotency_key':str(uuid4())});self.assertEqual(close.status_code,200,close.text)
  settings=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();settings.tax_enabled=False;settings.tax_rate=0;settings.multi_currency_enabled=True;settings.currency_config_version+=1;version=settings.currency_config_version;self.product.selling_price=D('1.67')
  currency=CompanyCurrency(company_id=self.c,code='FX0',display_name='Synthetic frozen residual',symbol='F',decimal_places=0,cash_accepted=True,active=True,is_base=False);self.db.add(currency);await self.db.flush();rate=CurrencyExchangeRate(company_id=self.c,currency_id=currency.id,currency_code=currency.code,foreign_units_per_base=3,effective_at=datetime.now(timezone.utc)-timedelta(days=1));self.db.add(rate);await self.db.commit()
  opened=await self.client.post('/api/shifts/open',headers=self.headers,json={'opening_balances':[{'currency_code':'USD','amount':'100'},{'currency_code':'FX0','amount':'0'}],'idempotency_key':str(uuid4())});self.assertEqual(opened.status_code,200,opened.text);self.shift_id=UUID(opened.json()['id'])
  first,second=sorted([uuid4(),uuid4()],key=str)
  cash=lambda key,base:{'id':str(key),'method':'cash','currency_code':'FX0','applied_original':'1','tendered_original':'1','applied_base':base,'exchange_rate_id':str(rate.id),'exchange_rate_snapshot':'3'}
  body={'contract_version':'split-v2','company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.did),'assignment_revision':1,'shift_id':str(self.shift_id),'currency_config_version':version,'client_sale_id':str(uuid4()),'customer_id':str(self.cid),'expected_total':'1.67','items':[{'product_id':str(self.p),'quantity':'1'}],'tenders':[cash(first,'.34'),cash(second,'.33'),{'id':str(uuid4()),'method':'credit','currency_code':'USD','applied_original':'1','applied_base':'1','exchange_rate_snapshot':'1'}]}
  sold=await self.client.post('/api/sales/v2/split',headers=self.headers,json=body);self.assertEqual(sold.status_code,200,sold.text);self.orig=UUID(sold.json()['sale']['id']);self.item_id=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.orig))).scalar_one();self.recv=(await self.db.execute(select(CreditReceivable.id).where(CreditReceivable.sale_id==self.orig))).scalar_one()
  collected=await self.client.post('/api/credit/settlements',headers=self.headers,json={'company_id':str(self.c),'branch_id':str(self.b),'receivable_id':str(self.recv),'amount':'.50','payment_method':'cash','idempotency_key':str(uuid4())});self.assertEqual(collected.status_code,200,collected.text)
  query=select(SaleTender).where(SaleTender.sale_id==self.orig).order_by(SaleTender.id)
  original=[(t.id,t.applied_base,t.applied_original,t.currency_places,t.exchange_rate_snapshot,t.tendered_original,t.change_original) for t in (await self.db.execute(query)).scalars()]
  self.assertEqual({t[0]:t[1] for t in original if t[0] in {first,second}},{first:D('.34'),second:D('.33')})
  currency.active=False;currency.decimal_places=4;settings.currency_config_version+=1;await self.db.commit()
  returned=await self.post(await self.command());self.assertEqual(D(returned.json()['accounting']['original_cash_base']),D('.67'))
  async def request(path,**values):
   response=await self.client.post('/api/inventory/workflows'+path,json={'company_id':str(self.c),'request_id':str(uuid4()),**values});self.assertEqual(response.status_code,200,response.text);return response.json()
  template=await request('/templates',paper='80mm',blocks=[{'kind':'title','text':'Synthetic original residual credit note'},{'kind':'items'},{'kind':'totals'}])
  document=await request('/business-documents',contract_version='business-document-copy-v1',purpose='customer_credit_note',source_kind='refund',source_id=returned.json()['sale']['id'],template_id=template['id'])
  evidence=document['payload']['source_snapshot']['business_source']['original_sale']['discount_component_evidence'];self.assertIsNone(evidence['discount_amount']);self.assertIsNone(evidence['sale_discount_amount']);self.assertFalse(evidence['all_components_retained']);self.assertIn('Not separately retained',document['payload']['html'])
  after=[(t.id,t.applied_base,t.applied_original,t.currency_places,t.exchange_rate_snapshot,t.tendered_original,t.change_original) for t in (await self.db.execute(query)).scalars()];self.assertEqual(original,after)
