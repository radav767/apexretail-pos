"""Versioned PO terms around actual GRN/return ownership; no invoice/payment fabrication."""
import asyncio,unittest
from unittest.mock import patch
from uuid import uuid4,UUID
from decimal import Decimal as D
from datetime import datetime,timedelta,timezone
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import CompanyCurrency,CurrencyExchangeRate,CompanySetting,CompanySubscription,WorkflowRecord,WorkflowCommand,InventoryMovement,User
from app.auth.dependencies import AuthActor
from app.workflows.procurement import ProcurementService
from app.workflows.schema import ReceiveInput,POInput,SupplierReturnInput
from app.workflows.purchase_terms import POInputV2
from app.sales.commands import fingerprint
import test_phase11_procurement as fixtures

class PurchaseTermsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        from app.core.config import get_settings
        mode=patch.object(get_settings(),'purchase_terms_mode','test');mode.start();self.addCleanup(mode.stop)
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    async def draft(self,foreign=False):
        supplier=await self.post('/suppliers',{'name':'Synthetic terms supplier'})
        self.line=str(uuid4());self.terms={'expected_delivery_on':'2026-12-20','currency_code':'USD','currency_places':2,'base_currency_code':'USD','exchange_rate_id':None,'exchange_rate_snapshot':'1','tax_rate':'15','tax_inclusive':False,'inventory_cost_basis':'net','prices':[{'line_id':self.line,'unit_price':'1.00'}]}
        if foreign:
            settings=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();settings.multi_currency_enabled=True
            currency=CompanyCurrency(company_id=self.c,code='X4',display_name='Synthetic purchasing',symbol='X',decimal_places=4,active=True,is_base=False);self.db.add(currency);await self.db.flush()
            rate=CurrencyExchangeRate(company_id=self.c,currency_id=currency.id,currency_code='X4',foreign_units_per_base=3,effective_at=datetime.now(timezone.utc)-timedelta(days=1));self.db.add(rate);await self.db.commit()
            self.currency_id=currency.id;self.terms.update(currency_code='X4',currency_places=4,exchange_rate_id=str(rate.id),exchange_rate_snapshot='3',tax_rate='0',prices=[{'line_id':self.line,'unit_price':'1.0001'}])
        self.body={'request_id':str(uuid4()),'contract_version':'purchase-terms-v2','supplier_id':supplier['id'],'branch_id':str(self.b),'lines':[{'line_id':self.line,'product_id':str(self.p),'quantity':'3','unit':'each','unit_cost':'.33' if foreign else '1.00'}],'terms':self.terms}
        return await self.post('/purchase-orders/v2',self.body)
    async def test_draft_approval_partial_final_return_snapshots_and_legacy_replay(self):
        draft=await self.draft();self.assertEqual(await self.stock(),100)
        self.assertEqual(draft['payload']['financial_terms']['totals']['gross_original'],'3.45')
        approve={'request_id':str(uuid4()),'version':draft['version']};approved=await self.post(f"/purchase-orders/{draft['id']}/approve",approve);self.assertEqual(await self.stock(),100)
        values=[]
        for index in range(3):
            received=await self.post(f"/purchase-orders/{draft['id']}/receive",{'version':approved['version'] if index==0 else received['order']['version'],'reference':'SYN-'+str(index),'lines':[{'line_id':self.line,'quantity':'1'}]});values.append(received['financial_allocations']['rows'][0])
        for key,total in [('net_original','3.00'),('tax_original','.45'),('gross_original','3.45')]:self.assertEqual(sum((D(r[key]) for r in values),D(0)),D(total))
        self.assertEqual(await self.stock(),103)
        returned=await self.post(f"/purchase-orders/{draft['id']}/returns",{'receipt_id':received['request_id'],'line_id':self.line,'quantity':'1','reason':'Synthetic damaged goods'})
        self.assertEqual(returned['financial_claim']['allocation']['gross_original'],'1.15');self.assertFalse(returned['financial_claim']['supplier_credit_acknowledged']);self.assertEqual(await self.stock(),102)
        self.assertEqual((await self.post('/purchase-orders/v2',self.body)),draft)
        await self.post('/purchase-orders',self.body,422)
        self.assertEqual((await self.post(f"/purchase-orders/{draft['id']}/approve",approve)),approved)
    async def test_frozen_foreign_currency_final_residual_and_config_drift(self):
        draft=await self.draft(True);approved=await self.post(f"/purchase-orders/{draft['id']}/approve",{'version':draft['version']})
        currency=await self.db.get(CompanyCurrency,self.currency_id);currency.decimal_places=0;currency.active=False;await self.db.commit()
        amounts=[]
        for i in range(3):
            receipt=await self.post(f"/purchase-orders/{draft['id']}/receive",{'version':approved['version'] if i==0 else receipt['order']['version'],'reference':'FX-'+str(i),'lines':[{'line_id':self.line,'quantity':'1'}]});amounts.append(receipt['financial_allocations']['rows'][0]['gross_original'])
        self.assertEqual(amounts,['1.0001','1.0001','1.0001']);self.assertEqual(await self.stock(),103)
        # Partial supplier returns use the original receipt allocation, not current currency config.
        shares=[]
        for quantity in ['.333','.333','.334']:
            value=await self.post(f"/purchase-orders/{draft['id']}/returns",{'receipt_id':receipt['request_id'],'line_id':self.line,'quantity':quantity,'reason':'Synthetic original lot claim'});shares.append(D(value['financial_claim']['allocation']['gross_original']))
        self.assertEqual(sum(shares,D(0)),D('1.0001'));self.assertEqual(await self.stock(),102)
    async def test_tax_cost_mismatch_stale_legacy_edit_and_cancel_fence_have_no_effects(self):
        draft=await self.draft()
        legacy={k:v for k,v in self.body.items() if k not in ['contract_version','terms','request_id']};legacy['version']=draft['version']
        response=await self.client.put(f"/api/inventory/workflows/purchase-orders/{draft['id']}",json={**legacy,'company_id':str(self.c),'request_id':str(uuid4())});self.assertEqual(response.status_code,409,response.text)
        wrong={**self.body,'request_id':str(uuid4()),'terms':{**self.terms,'inventory_cost_basis':'gross'}};await self.post('/purchase-orders/v2',wrong,409)
        pending={**self.body,'company_id':str(self.c),'request_id':str(uuid4())}
        cancelled=await self.client.post(f"/api/inventory/workflows/commands/{pending['request_id']}/cancel",json={'company_id':str(self.c),'request_id':pending['request_id'],'original_kind':'po_create','original_payload':pending,'reason':'Synthetic cancellation'})
        self.assertEqual(cancelled.status_code,200,cancelled.text);await self.post('/purchase-orders/v2',pending,409);self.assertEqual(await self.stock(),100)

    async def test_independent_receipt_return_races_and_stock_financial_rollback(self):
        draft=await self.draft();po=await self.post(f"/purchase-orders/{draft['id']}/approve",{'version':draft['version']})
        body={'company_id':str(self.c),'request_id':str(uuid4()),'version':po['version'],'reference':'Synthetic independent GRN','lines':[{'line_id':self.line,'quantity':'3'}]}
        original_finish=ProcurementService.finish
        async def fail(service,*args,**kwargs):await service.db.flush();raise RuntimeError('Synthetic financial receipt failure')
        with patch.object(ProcurementService,'finish',new=fail):await self.post(f"/purchase-orders/{po['id']}/receive",body,500)
        self.assertEqual(await self.stock(),100);self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        await self.db.commit();await self.transaction.commit()
        async def command(data,kind):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                svc=ProcurementService(db,actor)
                try:return await (svc.receive(UUID(po['id']),ReceiveInput(**data)) if kind=='receipt' else svc.supplier_return(UUID(po['id']),SupplierReturnInput(**data)))
                except Exception as error:return error
        receipts=await asyncio.wait_for(asyncio.gather(command(body,'receipt'),command(body,'receipt')),15)
        self.assertTrue(all(isinstance(r,dict) for r in receipts),str(receipts));self.assertEqual(receipts[0],receipts[1]);self.assertEqual(receipts[0]['financial_allocations']['rows'][0]['gross_original'],'3.45')
        returned={'company_id':str(self.c),'request_id':str(uuid4()),'receipt_id':body['request_id'],'line_id':self.line,'quantity':'2','reason':'Synthetic independent return'}
        other_return={**returned,'request_id':str(uuid4())}
        await fixtures.ProcurementTests.prepare_return_plan(self,po['id'],returned)
        await fixtures.ProcurementTests.prepare_return_plan(self,po['id'],other_return)
        values=await asyncio.wait_for(asyncio.gather(command(returned,'return'),command(other_return,'return')),15)
        self.assertEqual(sum(isinstance(r,dict) for r in values),1,str(values))
        async with AsyncSession(self.engine) as db:
            stock=(await db.execute(select(fixtures.InventoryBalance.quantity).where(fixtures.InventoryBalance.company_id==self.c,fixtures.InventoryBalance.product_id==self.p))).scalar_one()
            self.assertEqual(stock,101)
            movement_count=(await db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one();self.assertEqual(movement_count,2)

    async def test_all_saved_precisions_inclusive_exclusive_cumulative_components(self):
        from app.workflows.purchase_terms import PurchaseTerms,calculate,allocation
        from app.workflows.schema import POLine
        await self.draft()
        for places in range(5):
            for inclusive in [True,False]:
                unit=D(1).scaleb(-places);price=D(7)+unit
                terms=PurchaseTerms(**{**self.terms,'currency_places':places,'tax_rate':'17.5','tax_inclusive':inclusive,'prices':[{'line_id':self.line,'unit_price':str(price)}]})
                quantity=D('3');cost=(price/(D('1.175') if inclusive else 1)).quantize(D('.01'),rounding='ROUND_HALF_UP')
                row=calculate([POLine(line_id=self.line,product_id=self.p,quantity=quantity,unit='each',unit_cost=cost)],terms)['rows'][0]
                allocations=[allocation(row,D(i),D(1),places) for i in range(3)]
                for key in ['net_original','tax_original','gross_original','net_base','tax_base','gross_base','inventory_value_base']:
                    self.assertEqual(sum((D(a[key]) for a in allocations),D(0)),D(row[key]),(places,inclusive,key))
                for a in allocations:self.assertEqual(D(a['gross_original']),D(a['net_original'])+D(a['tax_original']))

    async def test_production_cannot_accept_test_mode(self):
        from app.core.config import Settings
        from pydantic import ValidationError
        with self.assertRaises(ValidationError) as error:Settings(_env_file=None,app_env='production',purchase_terms_mode='test')
        self.assertIn('Purchase terms test mode requires APP_ENV=test',str(error.exception))

    async def test_terms_review_derives_decimal_cost_without_mutation_and_expired_denial(self):
        await self.draft(True)
        body={**self.body,'company_id':str(self.c),'request_id':str(uuid4()),'lines':[{**self.body['lines'][0],'unit_cost':'99'}]}
        quote=await self.post('/purchase-orders/v2/review',body)
        self.assertTrue(quote['review_only']);self.assertTrue(quote['reserves_nothing']);self.assertEqual(quote['lines'][0]['unit_cost'],'0.33')
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual(await self.stock(),100)
        caps=await self.client.get(f'/api/inventory/workflows/capabilities/{self.c}/current');self.assertTrue(caps.json()['purchase_terms_available'])
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        await self.post('/purchase-orders/v2/review',body,402)

    async def test_large_native_total_cannot_create_an_unrepresentable_supplier_payable(self):
        from app.workflows.purchase_terms import PurchaseTerms,calculate
        from app.workflows.schema import POLine
        from fastapi import HTTPException
        await self.draft()
        terms=PurchaseTerms(**{**self.terms,'currency_code':'X4','currency_places':4,'exchange_rate_snapshot':'1000000000','exchange_rate_id':str(uuid4()),'tax_rate':'0','prices':[{'line_id':self.line,'unit_price':'100000000'}]})
        with self.assertRaises(HTTPException) as error:calculate([POLine(line_id=self.line,product_id=self.p,quantity='1000000',unit='each',unit_cost='.10')],terms)
        self.assertEqual(error.exception.status_code,422);self.assertIn('original supplier-ledger bound',error.exception.detail)
