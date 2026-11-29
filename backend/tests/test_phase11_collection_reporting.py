"""Internal journal reporting/shift qualification; NOT stock/payout workflow acceptance."""
import unittest
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import UUID,uuid4
from fastapi import HTTPException
from sqlalchemy import select,text
from app.models import Sale,CashierShift,CurrencyExchangeRate,Employee,CreditSettlement,CreditCollectionRefund
from app.auth.security import hash_session_token
from app.shifts.repository import ShiftRepository
from app.shifts.service import ShiftService
from app.accounting.tender_flows import report
import test_phase11_collection_journal as fixtures
import test_phase11_collection_precision as precision

class CollectionReportingTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.CollectionJournalTests.cleanup
    sell=fixtures.CollectionJournalTests.sell
    debt=fixtures.CollectionJournalTests.debt
    asyncSetUp=fixtures.CollectionJournalTests.asyncSetUp
    async def seed(self,paid='10',cashier=True):
        if not cashier:return await fixtures.CollectionJournalTests.seed(self,paid)
        employee=await self.db.get(Employee,self.employee.id)
        employee.permissions={**employee.permissions,'shifts_open':True,'shifts_close':True,'credit_settlements':True}
        self.pos_token='synthetic-reporting-'+uuid4().hex
        self.session.token_hash=hash_session_token(self.pos_token);await self.db.commit()
        response=await self.client.post('/api/shifts/open',headers={'Authorization':'Bearer '+self.pos_token},json={'opening_balances':[{'currency_code':'USD','amount':'100'}],'idempotency_key':str(uuid4())})
        self.assertEqual(response.status_code,200,response.text);self.shift_id=UUID(response.json()['id'])
        value=await self.collect_cash(amount=paid);self.collection_id=UUID(value['id']);return value

    async def collect_cash(self,**values):
        body={'company_id':str(self.company_id),'branch_id':str(self.branch_id),'receivable_id':str(self.receivable.id),'payment_method':'cash','idempotency_key':str(uuid4()),**values}
        response=await self.client.post('/api/credit/settlements',headers={'Authorization':'Bearer '+self.pos_token},json=body)
        self.assertEqual(response.status_code,200,response.text)
        repeated=await self.client.post('/api/credit/settlements',headers={'Authorization':'Bearer '+self.pos_token},json=body)
        self.assertEqual(repeated.status_code,200);self.assertEqual(repeated.json(),response.json())
        self.assertEqual(response.json()['shift_id'],str(self.shift_id));return response.json()
    stage=fixtures.CollectionJournalTests.stage
    foreign=precision.CollectionPrecisionTests.foreign

    async def flow(self,start=None,end=None,**values):
        return await report(self.db,self.owner,self.company_id,start or self.original.created_at,end or datetime.now(timezone.utc)+timedelta(days=1),**values)

    async def test_debt_note_cash_refund_revenue_and_pagination_never_multiply(self):
        await self.seed('10');first=await self.stage(self.db,total='25',base='5',native='5',note='20')
        second=await self.stage(self.db,total='5',base='5',native='5')
        result=await self.flow();self.assertEqual(result['event_count'],5)
        self.assertEqual(D(result['revenue'][0]['billed']),0)
        self.assertEqual(sum(D(r['debt_delta']) for r in result['totals']),0)
        cash=next(r for r in result['totals'] if r['method']=='cash')
        self.assertEqual(D(cash['applied_base']),0);self.assertEqual(D(cash['known_drawer_valuation']),0)
        self.assertEqual(len([e for e in result['events'] if e['kind']=='paid_refund']),2)
        note=next(e for e in result['events'] if e['event_id'].startswith('collection-debt-note:'))
        self.assertEqual((note['method'],D(note['debt_delta']),D(note['applied_base'])),('credit',D('-20'),D(0)))
        self.assertIsNone(note['original_net']);self.assertFalse(note['unknown_provenance'])
        pages=[(await self.flow(limit=1,offset=i))['events'][0]['event_id'] for i in range(5)]
        self.assertEqual(pages,[e['event_id'] for e in result['events']]);self.assertEqual(len(set(pages)),5)
        self.assertEqual(await self.flow(start=datetime.fromisoformat(result['start_inclusive']),end=datetime.fromisoformat(result['end_exclusive'])),result)
        response=await self.client.get(f'/api/reports/tender-flows/{self.company_id}',params={'start':result['start_inclusive'],'end':result['end_exclusive']})
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json(),result)
        at=(await self.db.get(Sale,first)).created_at
        window=await self.flow(start=at,end=at+timedelta(microseconds=1))
        self.assertEqual({e['source_id'] for e in window['events']},{str(first)})
        self.assertEqual(D(window['revenue'][0]['billed']),-25)
        self.assertEqual(sum(D(r['debt_delta']) for r in window['totals']),-20)
        self.assertEqual((await self.flow(end=at))['event_count'],2)
        with self.assertRaises(HTTPException) as missing:await self.flow(shift=uuid4())
        self.assertEqual(missing.exception.status_code,404)
        shift=await self.db.get(CashierShift,self.shift_id);service=ShiftService(ShiftRepository(self.db))
        view=await service.view(shift);usd=next(c for c in view['currencies'] if c['currency_code']=='USD')
        self.assertEqual((D(usd['cash_refunds']),D(usd['cash_settlements']),D(usd['expected_cash'])),(10,10,100))
        summary=await service._base_summary(self.shift_id)
        self.assertEqual((summary['refunds_base'],summary['cash_refunds_base'],summary['cash_paid_out_base']),(30,10,10))
        self.assertEqual(summary['net_sales_base'],-30) # Original sale predates this shift; collections are not revenue.
        self.assertEqual((await service._currency_activity(uuid4(),'USD'))[1],0)

    async def test_saved_foreign_precision_change_and_native_payouts_stay_separate(self):
        currencies=[]
        for places in range(5):
            row=await self.foreign(places)
            self.db.add(CurrencyExchangeRate(company_id=self.company_id,currency_id=row.id,currency_code=row.code,foreign_units_per_base=3,effective_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
            currencies.append(row)
        await self.db.commit();await self.seed('5');usd_collection=self.collection_id
        for row in currencies:
            value=await self.collect_cash(payment_currency_code=row.code,original_amount='15',tendered_amount_original='16');self.collection_id=UUID(value['id'])
            row.decimal_places=(row.decimal_places+1)%5;row.active=False;await self.db.commit()
        # Debt must be completely settled before collection-backed payout-only fixtures.
        for row in currencies:
            collection=(await self.db.execute(select(CreditSettlement).where(CreditSettlement.company_id==self.company_id,CreditSettlement.payment_currency_code==row.code))).scalar_one()
            self.collection_id=collection.id;await self.stage(self.db,total='5',base='5',native='15')
        self.collection_id=usd_collection;await self.stage(self.db,total='5',base='5',native='5')
        result=await self.flow();self.assertEqual(D(result['revenue'][0]['billed']),0)
        self.assertEqual(result['event_count'],13) # Credit origination, six collections, six journal allocations.
        service=ShiftService(ShiftRepository(self.db))
        for row in currencies:
            currency=next(c for c in result['cash_original_units'] if c['currency_code']==row.code)
            self.assertEqual((D(currency['known_tender']),D(currency['known_change']),D(currency['known_net'])),(1,1,0))
            refunds=[e for e in result['events'] if e['kind']=='paid_refund' and e['currency_code']==row.code]
            self.assertEqual(len(refunds),1);self.assertEqual(D(refunds[0]['original_net']),-15);self.assertEqual(D(refunds[0]['rate']),3)
            activity=await service._currency_activity(self.shift_id,row.code)
            self.assertEqual((activity[1],activity[2]),(15,15))
        summary=await service._base_summary(self.shift_id);self.assertEqual((summary['cash_refunds_base'],summary['cash_settlements_base']),(30,30))

    async def test_outside_shift_collection_is_not_fabricated_as_till_receipt(self):
        await self.seed('10',cashier=False)
        await self.stage(self.db,total='25',base='5',native='5',note='20');await self.stage(self.db,total='5',base='5',native='5')
        service=ShiftService(ShiftRepository(self.db));view=await service.view(await self.db.get(CashierShift,self.shift_id))
        usd=next(c for c in view['currencies'] if c['currency_code']=='USD')
        self.assertEqual((D(usd['cash_settlements']),D(usd['cash_refunds']),D(usd['expected_cash'])),(0,10,90))

    async def test_actual_shift_close_freezes_journal_totals_and_exact_retry(self):
        await self.seed('10')
        await self.stage(self.db,total='25',base='5',native='5',note='20');await self.stage(self.db,total='5',base='5',native='5')
        body={'counted_balances':[{'currency_code':'USD','amount':'100'}],'confirmed':True,'idempotency_key':str(uuid4())}
        url=f'/api/shifts/{self.shift_id}/close';headers={'Authorization':'Bearer '+self.pos_token}
        closed=await self.client.post(url,json=body,headers=headers);self.assertEqual(closed.status_code,200,closed.text)
        repeated=await self.client.post(url,json=body,headers=headers);self.assertEqual(repeated.status_code,200,repeated.text);self.assertEqual(repeated.json(),closed.json())
        usd=next(c for c in closed.json()['currencies'] if c['currency_code']=='USD')
        self.assertEqual((D(usd['cash_refunds']),D(usd['cash_settlements']),D(usd['expected_cash']),D(usd['variance'])),(10,10,100,0))

    async def test_multiple_original_collections_on_one_refund_do_not_multiply_revenue(self):
        await self.seed('15');first=self.collection_id
        value=await self.collect_cash(amount='15');second=UUID(value['id'])
        await self.db.execute(text('SET CONSTRAINTS ALL DEFERRED'))
        original=await self.db.get(Sale,self.original.id)
        refund=Sale(id=uuid4(),client_sale_id=uuid4(),company_id=self.company_id,shop_id=original.shop_id,branch_id=self.branch_id,device_id=self.device.id,employee_id=self.employee.id,
            original_sale_id=original.id,customer_id=original.customer_id,shift_id=self.shift_id,receipt_number='MULTI-'+uuid4().hex,payment_method='collection_refund',status='refunded',
            base_currency_code='USD',subtotal_amount=-30,tax_amount=0,tax_inclusive=False,total_amount=-30,amount_received=0,change_due=0,created_at=datetime.now(timezone.utc))
        self.db.add(refund);await self.db.flush([refund])
        for identity in [first,second]:
            collection=await self.db.get(CreditSettlement,identity)
            self.db.add(CreditCollectionRefund(id=uuid4(),company_id=self.company_id,refund_sale_id=refund.id,receivable_id=self.receivable.id,collection_id=identity,collection_command_hash=collection.command_hash,
                base_currency_code=collection.base_currency_code,payment_currency_code=collection.payment_currency_code,base_places_snapshot=collection.base_places_snapshot,payment_places_snapshot=collection.payment_places_snapshot,
                exchange_rate_id=collection.exchange_rate_id,exchange_rate_snapshot=collection.exchange_rate_snapshot,amount_base=15,amount_original=15))
        await self.db.flush();await self.db.execute(text('SET CONSTRAINTS ALL IMMEDIATE'));await self.db.execute(text('SET CONSTRAINTS ALL DEFERRED'))
        result=await self.flow();self.assertEqual(result['event_count'],5)
        self.assertEqual((result['revenue'][0]['receipts'],D(result['revenue'][0]['billed'])),(2,0))
        refunds=[e for e in result['events'] if e['kind']=='paid_refund'];self.assertEqual(len(refunds),2)
        self.assertEqual({e['source_id'] for e in refunds},{str(refund.id)})
        self.assertEqual(sum(D(e['applied_base']) for e in refunds),-30)
        service=ShiftService(ShiftRepository(self.db));self.assertEqual((await service._base_summary(self.shift_id))['cash_refunds_base'],30)
