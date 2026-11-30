"""Actual stock/debt/journal/command/result orchestration, synthetic cash only."""
import asyncio,json,unittest
from decimal import Decimal as D
from uuid import UUID,uuid4
from unittest.mock import patch
from sqlalchemy import select,func,text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import DBAPIError
from app.models import (Sale,SaleItem,InventoryBalance,InventoryMovement,CreditReceivable,CreditCollectionRefund,CollectionRefundResult,RefundCommandReceipt,Employee,PosSession)
from app.sales import collection_refunds as subject
from app.sales.collection_schema import CollectionRefundCreate
from app.auth.dependencies import AuthActor
import test_phase11_collection_reporting as fixtures

class CollectionAtomicTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CollectionReportingTests.cleanup
    sell=fixtures.CollectionReportingTests.sell
    debt=fixtures.CollectionReportingTests.debt
    seed=fixtures.CollectionReportingTests.seed
    collect_cash=fixtures.CollectionReportingTests.collect_cash
    async def asyncSetUp(self):
        await fixtures.CollectionReportingTests.asyncSetUp(self)
        self.mode=patch.object(subject.settings,'collection_refund_mode','test');self.mode.start();self.addCleanup(self.mode.stop)
        employee=await self.db.get(Employee,self.employee.id);employee.permissions={**employee.permissions,'sales_refund':True};await self.db.commit()
        await self.seed('10');self.orig=self.original.id;self.pid=self.product.id;self.recv=self.receivable.id;self.emp=self.employee.id;self.sid=self.session.id;self.did=self.device.id
        self.item_id=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.orig))).scalar_one()
        self.headers={'Authorization':'Bearer '+self.pos_token}
        self.url='/api/sales/v3/collection-refunds'
    def review_body(self,quantity='3'):
        return {'contract_version':'collection-refund-v1','request_id':str(uuid4()),'company_id':str(self.company_id),'branch_id':str(self.branch_id),'device_id':str(self.did),'assignment_revision':1,'shift_id':str(self.shift_id),'original_sale_id':str(self.orig),'reason':'Synthetic returned goods','items':[{'sale_item_id':str(self.item_id),'quantity':quantity}]}
    async def command(self,quantity='3'):
        body=self.review_body(quantity)
        response=await self.client.post(self.url+'/review',json=body,headers=self.headers);self.assertEqual(response.status_code,200,response.text)
        result=response.json();return {**body,'expected_total':result['requested_base'],'expected_debt_reduction':result['debt_reduction_base'],
            'allocations':[{k:r[k] for k in ['collection_id','payment_currency_code','payment_places_snapshot','exchange_rate_snapshot','amount_base','amount_original']} for r in result['allocations']]}
    async def post(self,body):return await self.client.post(self.url,json=body,headers=self.headers)
    async def quantity(self):return (await self.db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.company_id,InventoryBalance.product_id==self.pid))).scalar_one()
    async def count(self,model):return (await self.db.execute(select(func.count()).select_from(model).where(model.company_id==self.company_id))).scalar_one()

    async def test_actual_partial_final_stock_debt_cash_receipt_and_byte_exact_recovery(self):
        before=await self.quantity();movements=await self.count(InventoryMovement)
        partial=await self.command('1');first=await self.post(partial);self.assertEqual(first.status_code,200,first.text)
        value=first.json();self.assertEqual(D(value['sale']['total_amount']),-10)
        self.assertEqual(D(value['sale']['collection_accounting']['debt_reduction_base']),10)
        self.assertEqual(value['sale']['collection_accounting']['legs'],[])
        final=await self.command('2');last=await self.post(final);self.assertEqual(last.status_code,200,last.text)
        last_id=last.json()['sale']['id'];self.assertEqual(D(last.json()['sale']['collection_accounting']['cash_refund_base']),10)
        self.assertEqual(await self.quantity(),before+3);self.assertEqual(await self.count(InventoryMovement),movements+2)
        receivable=await self.db.get(CreditReceivable,self.recv,populate_existing=True)
        self.assertEqual((receivable.amount_settled,receivable.amount_credited,receivable.outstanding_balance),(10,20,0))
        self.assertEqual(await self.count(CreditCollectionRefund),1);self.assertEqual(await self.count(CollectionRefundResult),2)
        # Later return/reprint/current mode changes cannot rewrite original response bytes.
        reprint=await self.client.get(f'/api/sales/receipt/{self.company_id}/{last_id}',headers=self.headers);self.assertEqual(reprint.status_code,200,reprint.text)
        subject.settings.collection_refund_mode='disabled'
        for body,original in [(partial,first),(final,last)]:
            retry=await self.post(body);self.assertEqual(retry.status_code,200,retry.text);self.assertEqual(retry.content,original.content)
        self.assertEqual(await self.quantity(),before+3)
        old=await self.client.post('/api/sales/refunds',json=final,headers=self.headers);self.assertEqual(old.status_code,422)
        for statement in ['UPDATE collection_refund_results SET result_json=result_json WHERE request_id=:id','DELETE FROM collection_refund_results WHERE request_id=:id']:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():await self.db.execute(text(statement),{'id':UUID(final['request_id'])})

    async def test_failure_after_stock_and_journal_flush_rolls_every_effect_back(self):
        body=await self.command();before=await self.quantity();moves=await self.count(InventoryMovement)
        from app.sales.service import SalesService
        with patch.object(SalesService,'get_sale_receipt',side_effect=RuntimeError('synthetic result-stage failure')):
            with self.assertRaises(RuntimeError):await self.post(body)
        self.assertEqual(await self.quantity(),before);self.assertEqual(await self.count(InventoryMovement),moves)
        self.assertEqual(await self.count(CreditCollectionRefund),0);self.assertEqual(await self.count(CollectionRefundResult),0)
        self.assertIsNone(await self.db.get(RefundCommandReceipt,UUID(body['request_id'])))
        recv=await self.db.get(CreditReceivable,self.recv);self.assertEqual((recv.amount_credited,recv.outstanding_balance),(0,20))
        retry=await self.post(body);self.assertEqual(retry.status_code,200,retry.text)

    async def test_changed_expected_allocation_permissions_revocation_and_disabled_posting(self):
        body=await self.command();wrong=json.loads(json.dumps(body));wrong['allocations'][0]['amount_original']='9'
        self.assertEqual((await self.post(wrong)).status_code,409)
        subject.settings.collection_refund_mode='disabled';self.assertEqual((await self.post(body)).status_code,503);subject.settings.collection_refund_mode='test'
        employee=await self.db.get(Employee,self.emp);employee.permissions={**employee.permissions,'sales_refund':False};await self.db.commit()
        self.assertEqual((await self.post(body)).status_code,403)
        await self.db.refresh(employee);employee.permissions={**employee.permissions,'sales_refund':True};await self.db.commit()
        result=await self.post(body);self.assertEqual(result.status_code,200,result.text)
        session=await self.db.get(PosSession,self.sid);from datetime import datetime,timezone
        session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
        self.assertEqual((await self.post(body)).status_code,401)

    async def test_duplicate_and_distinct_concurrent_actual_refunds_own_stock_once(self):
        body=await self.command();before=await self.quantity()
        await self.db.commit();await self.transaction.commit()
        async def call(command):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                employee=await db.get(Employee,self.emp);session=await db.get(PosSession,self.sid)
                actor=AuthActor(actor_type='employee',company_id=self.company_id,role=employee.role,employee=employee,permissions=employee.permissions,pos_session=session,authenticated_session_version=employee.session_version)
                try:return (await subject.create(db,actor,CollectionRefundCreate(**command))).body
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(call(body),call(body)),15)
        self.assertTrue(all(isinstance(r,bytes) for r in values),str(values));self.assertEqual(values[0],values[1])
        changed={**body,'request_id':str(uuid4())};failure=await call(changed);self.assertFalse(isinstance(failure,bytes))
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.company_id,InventoryBalance.product_id==self.pid))).scalar_one(),before+3)
            self.assertEqual((await db.execute(select(func.count()).select_from(CollectionRefundResult).where(CollectionRefundResult.company_id==self.company_id))).scalar_one(),1)

    async def independent_actor(self,db):
        employee=await db.get(Employee,self.emp);session=await db.get(PosSession,self.sid)
        return AuthActor(actor_type='employee',company_id=self.company_id,role=employee.role,employee=employee,permissions=employee.permissions,pos_session=session,authenticated_session_version=employee.session_version)

    async def race_refund(self,body):
        async with AsyncSession(self.engine,expire_on_commit=False) as db:
            try:return (await subject.create(db,await self.independent_actor(db),CollectionRefundCreate(**body))).body
            except Exception as error:return error

    async def test_distinct_independent_refunds_conflict_without_stock_or_cash_duplication(self):
        body=await self.command();other={**body,'request_id':str(uuid4())};before=await self.quantity()
        await self.db.commit();await self.transaction.commit()
        results=await asyncio.wait_for(asyncio.gather(self.race_refund(body),self.race_refund(other)),15)
        self.assertEqual(sum(isinstance(r,bytes) for r in results),1,str(results))
        from fastapi import HTTPException
        self.assertTrue(any(isinstance(r,HTTPException) and r.status_code in [400,409] for r in results),str(results))
        async with AsyncSession(self.engine) as db:
            self.assertEqual((await db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.company_id,InventoryBalance.product_id==self.pid))).scalar_one(),before+3)
            self.assertEqual((await db.execute(select(func.sum(CreditCollectionRefund.amount_base)).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),10)

    async def test_independent_collection_and_refund_serialize_stale_expectations(self):
        body=await self.command();await self.db.commit();await self.transaction.commit()
        async def collect():
            from app.credit.service import CreditService
            from app.credit.repository import CreditRepository
            from app.credit.schema import SettlementCreate
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:
                    value=await CreditService(CreditRepository(db)).create_settlement(SettlementCreate(company_id=self.company_id,branch_id=self.branch_id,receivable_id=self.recv,amount=5,payment_method='cash',idempotency_key=str(uuid4())),await self.independent_actor(db))
                    await db.commit();return value
                except Exception as error:await db.rollback();return error
        results=await asyncio.wait_for(asyncio.gather(self.race_refund(body),collect()),15)
        from fastapi import HTTPException
        self.assertEqual(sum(isinstance(r,HTTPException) and r.status_code in [400,409] for r in results),1,str(results))
        async with AsyncSession(self.engine) as db:
            recv=await db.get(CreditReceivable,self.recv)
            self.assertIn((recv.amount_settled,recv.amount_credited,recv.outstanding_balance),[(D(10),D(20),D(0)),(D(15),D(0),D(15))])

    async def test_independent_shift_close_fences_new_refund_and_freezes_actual_cash(self):
        body=await self.command();await self.db.commit();await self.transaction.commit()
        async def close():
            from app.shifts.service import ShiftService
            from app.shifts.repository import ShiftRepository
            from app.shifts.schema import ShiftClose
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                return await ShiftService(ShiftRepository(db)).close(self.shift_id,ShiftClose(counted_balances=[{'currency_code':'USD','amount':'110'}],confirmed=True,idempotency_key=str(uuid4())),await self.independent_actor(db))
        results=await asyncio.wait_for(asyncio.gather(self.race_refund(body),close()),15)
        view=results[1];usd=next(r for r in view['currencies'] if r['currency_code']=='USD')
        passed=isinstance(results[0],bytes)
        self.assertEqual(D(usd['cash_refunds']),10 if passed else 0)
        self.assertEqual(D(usd['expected_cash']),100 if passed else 110)
        if not passed:
            from fastapi import HTTPException
            self.assertIsInstance(results[0],HTTPException);self.assertEqual(results[0].status_code,409)
        async with AsyncSession(self.engine) as db:
            from app.models import CashierShift
            self.assertEqual((await db.get(CashierShift,self.shift_id)).status,'closed')

    async def test_result_disclosure_binding_failure_rolls_back_real_stock_and_cash(self):
        body=await self.command();before=await self.quantity()
        from app.sales.service import SalesService
        original=SalesService.get_sale_receipt
        async def wrong_receipt(service,*args,**kwargs):
            value=await original(service,*args,**kwargs);value['total_amount']=D('-999');return value
        with patch.object(SalesService,'get_sale_receipt',new=wrong_receipt):
            failed=await self.post(body);self.assertEqual(failed.status_code,409,failed.text)
        self.assertEqual(await self.quantity(),before);self.assertEqual(await self.count(CreditCollectionRefund),0);self.assertIsNone(await self.db.get(RefundCommandReceipt,UUID(body['request_id'])))
        self.assertEqual((await self.post(body)).status_code,200)


    async def test_current_tenant_branch_register_and_strict_contract_are_checked_before_effects(self):
        body=await self.command();before=await self.quantity()
        for field,value in [('company_id',str(uuid4())),('branch_id',str(uuid4())),('device_id',str(uuid4())),('assignment_revision',2),('shift_id',str(uuid4()))]:
            with self.subTest(field=field):
                failed=await self.post({**body,field:value});self.assertIn(failed.status_code,[403,409],failed.text)
                self.assertEqual(await self.quantity(),before)
        invalid=await self.post({**body,'offline_shift_token':'synthetic-unusable'});self.assertEqual(invalid.status_code,422)
        result=await self.post(body);self.assertEqual(result.status_code,200,result.text)
        from app.models import Device
        device=await self.db.get(Device,self.did);device.assignment_revision+=1;await self.db.commit()
        self.assertEqual((await self.post(body)).status_code,403)
        self.assertEqual(await self.count(CollectionRefundResult),1)

    def test_test_mode_cannot_become_production_posting(self):
        from app.core.config import Settings
        from pydantic import ValidationError
        with self.assertRaises(ValidationError) as failure:Settings(_env_file=None,app_env='production',collection_refund_mode='test')
        self.assertIn('Collection refund test mode requires APP_ENV=test',str(failure.exception))


    async def test_new_refund_documents_pdf_and_template_versions_preserve_original_bytes(self):
        body=await self.command();returned=await self.post(body);self.assertEqual(returned.status_code,200,returned.text)
        receipt=returned.json()['sale'];before=await self.quantity();moves=await self.count(InventoryMovement)
        async def workflow(path,**values):
            result=await self.client.post('/api/inventory/workflows'+path,json={'company_id':str(self.company_id),'request_id':str(uuid4()),**values})
            self.assertEqual(result.status_code,200,result.text);return result.json()
        template=await workflow('/templates',paper='80mm',blocks=[{'kind':'title','text':'Synthetic recorded refund'}])
        document=await workflow('/documents',template_id=template['id'],source_kind='sale',source_id=receipt['id'])
        self.assertEqual(document['payload']['source_snapshot']['collection_accounting'],receipt['collection_accounting'])
        html=document['payload']['html'];self.assertIn('COLLECTED CREDIT REFUND',html);self.assertIn('20.00 USD',html);self.assertIn('10.00 USD',html)
        output=await workflow('/outputs',document_id=document['id'],format='pdf')
        url=f"/api/inventory/workflows/outputs/{self.company_id}/{output['id']}/download"
        pdf=await self.client.get(url);self.assertEqual(pdf.status_code,200)
        import io,hashlib
        from pypdf import PdfReader
        text='\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
        self.assertIn('COLLECTED CREDIT REFUND',text);self.assertIn('Debt reduction',text);self.assertIn('10.00 USD',text)
        self.assertEqual(hashlib.sha256(pdf.content).hexdigest(),output['payload']['content_digest'])
        await workflow('/templates',previous_id=template['id'],paper='58mm',blocks=[{'kind':'title','text':'Changed future template'}])
        self.assertEqual((await workflow('/outputs',document_id=document['id'],format='pdf'))['id'],output['id'])
        self.assertEqual((await self.client.get(url)).content,pdf.content)
        self.assertEqual((await self.client.get(f"/api/inventory/workflows/documents/{self.company_id}/{document['id']}/html")).text,html)
        self.assertEqual(await self.quantity(),before);self.assertEqual(await self.count(InventoryMovement),moves)

class ForeignAtomicTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CollectionReportingTests.cleanup
    sell=fixtures.CollectionReportingTests.sell
    debt=fixtures.CollectionReportingTests.debt
    collect_cash=fixtures.CollectionReportingTests.collect_cash
    review_body=CollectionAtomicTests.review_body
    command=CollectionAtomicTests.command
    post=CollectionAtomicTests.post
    quantity=CollectionAtomicTests.quantity
    count=CollectionAtomicTests.count
    async def asyncSetUp(self):
        await fixtures.CollectionReportingTests.asyncSetUp(self)
        self.mode=patch.object(subject.settings,'collection_refund_mode','test');self.mode.start();self.addCleanup(self.mode.stop)
        from app.auth.security import hash_session_token
        from app.models import CurrencyExchangeRate
        from datetime import datetime,timedelta,timezone
        self.currencies={}
        for places in range(5):
            row=await fixtures.CollectionReportingTests.foreign(self,places);self.currencies[places]=row.id
            self.db.add(CurrencyExchangeRate(company_id=self.company_id,currency_id=row.id,currency_code=row.code,foreign_units_per_base=3,effective_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
        employee=await self.db.get(Employee,self.employee.id);employee.permissions={**employee.permissions,'sales_refund':True,'credit_settlements':True,'shifts_open':True,'shifts_close':True}
        self.pos_token='synthetic-native-atomic-'+uuid4().hex;self.session.token_hash=hash_session_token(self.pos_token);await self.db.commit()
        self.headers={'Authorization':'Bearer '+self.pos_token};self.url='/api/sales/v3/collection-refunds'
        opened=await self.client.post('/api/shifts/open',headers=self.headers,json={'opening_balances':[{'currency_code':'USD','amount':'100'}],'idempotency_key':str(uuid4())})
        self.assertEqual(opened.status_code,200,opened.text);self.shift_id=UUID(opened.json()['id'])
        self.orig=self.original.id;self.pid=self.product.id;self.recv=self.receivable.id;self.emp=self.employee.id;self.sid=self.session.id;self.did=self.device.id
        self.item_id=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.orig))).scalar_one()

    async def test_foreign_partial_final_residual_stock_catalog_change_and_expired_recovery(self):
        value=await self.collect_cash(payment_currency_code='X4',original_amount='1.0001',tendered_amount_original='2.0000')
        self.assertEqual(D(value['amount']),D('.33'));before=await self.quantity()
        first=await self.post(await self.command('2.99'));self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(D(first.json()['sale']['collection_accounting']['legs'][0]['amount_original']),D('.6970'))
        from app.models import CompanyCurrency,CurrencyExchangeRate,Product,CompanySubscription
        from datetime import datetime,timezone
        row=await self.db.get(CompanyCurrency,self.currencies[4]);row.decimal_places=0;row.active=False
        self.db.add(CurrencyExchangeRate(company_id=self.company_id,currency_id=row.id,currency_code=row.code,foreign_units_per_base=99,effective_at=datetime.now(timezone.utc)))
        product=await self.db.get(Product,self.pid);product.selling_price=99;await self.db.commit()
        final_body=await self.command('.01');last=await self.post(final_body);self.assertEqual(last.status_code,200,last.text)
        leg=last.json()['sale']['collection_accounting']['legs'][0]
        self.assertEqual((D(leg['amount_original']),D(leg['rate']),leg['currency_places']),(D('.3031'),D(3),4))
        self.assertEqual(await self.quantity(),before+3)
        self.assertEqual((await self.db.execute(select(func.sum(CreditCollectionRefund.amount_original)).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),D('1.0001'))
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.company_id))).scalar_one();sub.status='expired';await self.db.commit();subject.settings.collection_refund_mode='disabled'
        retried=await self.post(final_body);self.assertEqual(retried.status_code,200,retried.text);self.assertEqual(retried.content,last.content)

def native_case(places):
    async def test(self):
        await self.collect_cash(payment_currency_code='X'+str(places),original_amount='3',tendered_amount_original='4')
        before=await self.quantity();body=await self.command();result=await self.post(body);self.assertEqual(result.status_code,200,result.text)
        leg=result.json()['sale']['collection_accounting']['legs'][0]
        self.assertEqual((leg['currency_places'],D(leg['amount_base']),D(leg['amount_original']),D(leg['rate'])),(places,D(1),D(3),D(3)))
        self.assertEqual(D(result.json()['sale']['collection_accounting']['debt_reduction_base']),29)
        self.assertEqual(await self.quantity(),before+3);self.assertEqual((await self.post(body)).content,result.content)
    return test
for native_places in range(5):setattr(ForeignAtomicTests,'test_full_original_native_precision_'+str(native_places),native_case(native_places))
