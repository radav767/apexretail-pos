"""Conservation of original collections; math is never posting/payout approval."""
import copy
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from uuid import UUID,uuid4
import unittest
from fastapi import HTTPException
from app.accounting.collection_refunds import collection_refund_plan

class CollectionRefundPlanTests(unittest.TestCase):
    def setUp(self):
        self.company,self.recv=uuid4(),uuid4();self.now=datetime(2026,11,29,tzinfo=timezone.utc)
    def row(self,base='40',native='400',places=2,method='cash',**changes):
        return {'id':uuid4(),'company_id':self.company,'receivable_id':self.recv,'base_currency_code':'USD','payment_currency_code':'FX',
            'base_places_snapshot':2,'payment_places_snapshot':places,'command_hash':'a'*64,'received_at':self.now,
            'amount':D(base),'original_amount':D(native),'tendered_amount_original':D(native)+1 if method=='cash' else D(native),
            'change_amount_original':D('1') if method=='cash' else D(0),'payment_method':method,'exchange_rate_snapshot':D('10'),**changes}
    def plan(self,collections,payouts=None,**changes):
        values={'company_id':self.company,'receivable_id':self.recv,'base_currency_code':'USD','original':D('100'),'collected':D('40'),'credited':D(0),'outstanding':D('60'),'refunded_total':D(0),'requested':D('70'),'collections':collections,'payouts':payouts or [],**changes}
        return collection_refund_plan(**values)
    def prior(self,row,base,native):
        return {'id':uuid4(),'company_id':self.company,'receivable_id':self.recv,'collection_id':row['id'],'amount_base':D(base),'amount_original':D(native),
            'payment_currency_code':row['payment_currency_code'],'payment_places_snapshot':row['payment_places_snapshot'],'exchange_rate_snapshot':row['exchange_rate_snapshot']}
    def test_debt_first_and_cash_change_never_increases_paid_refund_budget(self):
        row=self.row();original=copy.deepcopy(row);value=self.plan([row])
        self.assertEqual((value['debt_reduction_base'],value['cash_payout_base'],value['remaining_debt_base']),('60.00','10.00','0.00'))
        self.assertEqual(value['allocations'][0]['amount_original'],'100.00');self.assertEqual(row,original)
        full=self.plan([row],requested=D('100'));self.assertEqual(full['allocations'][0]['amount_original'],'400.00')
        self.assertNotEqual(full['allocations'][0]['amount_original'],'401.00')
        self.assertTrue(value['review_only']);self.assertFalse(value['posting_enabled']);self.assertFalse(value['provider_invoked']);self.assertFalse(value['allocations'][0]['provider_confirmed'])
    def test_chronological_then_uuid_order_independent_of_input_order_and_offsets(self):
        one=self.row('20','200',id=UUID(int=2));two=self.row('20','200',id=UUID(int=1),received_at=self.now.astimezone(timezone(timedelta(hours=2))))
        first=self.plan([one,two]);second=self.plan([two,one]);self.assertEqual(first,second);self.assertEqual(first['allocations'][0]['collection_id'],str(two['id']))
        one['received_at']=self.now-timedelta(seconds=1);self.assertEqual(self.plan([two,one])['allocations'][0]['collection_id'],str(one['id']))
    def test_partial_final_native_residuals_across_all_saved_precisions(self):
        for places in range(5):
            native=D(1).scaleb(-places);rate=(native/D('.03')).quantize(D('.0000000001'));row=self.row('.03',str(native),places,exchange_rate_snapshot=rate)
            # A partial payout may be below its saved minor unit; it must fail.
            common={'original':D('.03'),'collected':D('.03'),'outstanding':D(0),'requested':D('.01')}
            with self.subTest(places=places),self.assertRaises(HTTPException):self.plan([row],**common)
            initial=self.plan([row],**{**common,'requested':D('.02')});self.assertEqual(D(initial['allocations'][0]['amount_original']),native)
            prior=self.prior(row,'.02',str(native))
            # Remaining base cannot fabricate another native-unit payout.
            with self.assertRaises(HTTPException):self.plan([row],[prior],**{**common,'refunded_total':D('.02')})
            full=self.plan([row],**{**common,'requested':D('.03')});self.assertEqual(D(full['allocations'][0]['amount_original']),native)
            # A representable three-part reversal consumes the exact original.
            row=self.row('.03',str(native*3),places,exchange_rate_snapshot=(native*3/D('.03')).quantize(D('.0000000001')));old=[]
            amounts=[]
            for index in range(3):
                result=self.plan([row],old,**{**common,'refunded_total':D('.01')*index})
                take=result['allocations'][0];amounts.append(D(take['amount_original']));old.append(self.prior(row,take['amount_base'],take['amount_original']))
            self.assertEqual(sum(amounts),native*3)
    def test_collections_and_prior_payouts_remain_distinct_from_debt_credits(self):
        row=self.row();prior=self.prior(row,'10','100')
        result=self.plan([row],[prior],credited=D('60'),outstanding=D(0),refunded_total=D('70'),requested=D('30'))
        self.assertEqual(result['debt_reduction_base'],'0.00');self.assertEqual(result['allocations'][0]['amount_original'],'300.00')
        with self.assertRaises(HTTPException):self.plan([row],[prior],credited=D('60'),outstanding=D(0),refunded_total=D('70'),requested=D('30.01'))
        for changes in [{'collected':D('39')},{'credited':D('1')},{'refunded_total':D('0')}]:
            with self.subTest(changes=changes),self.assertRaises(HTTPException):self.plan([row],[prior],**changes)
    def test_tampered_cumulative_proof_unknown_precision_and_wrong_context_rejected(self):
        row=self.row('.03','1',2,exchange_rate_snapshot=D('33.3333333333'));prior=self.prior(row,'.01','.33')
        base={'original':D('.03'),'collected':D('.03'),'outstanding':D(0),'requested':D('.01'),'refunded_total':D('.01')}
        self.assertEqual(self.plan([row],[prior],**base)['allocations'][0]['amount_original'],'0.34')
        for changed in [{'amount_original':D('.34')},{'payment_places_snapshot':3},{'exchange_rate_snapshot':D(2)},{'company_id':uuid4()}]:
            with self.subTest(changed=changed),self.assertRaises(HTTPException):self.plan([row],[{**prior,**changed}],**base)
        for changed in [{'payment_places_snapshot':None},{'base_places_snapshot':0},{'command_hash':None},{'company_id':uuid4()},{'receivable_id':uuid4()},{'original_amount':D(0)},{'change_amount_original':D(0)}]:
            with self.subTest(changed=changed),self.assertRaises(HTTPException):self.plan([{**row,**changed}],**base)
    def test_provider_collections_cannot_become_cash_or_fake_provider_confirmation(self):
        for method in ['card','mobile']:
            row=self.row(method=method)
            with self.subTest(method=method),self.assertRaises(HTTPException):self.plan([row])
            debt_only=self.plan([row],requested=D('60'));self.assertEqual(debt_only['allocations'],[])
        cash=self.row('10','100');card=self.row('30','300',method='card');value=self.plan([card,cash]);self.assertEqual(value['cash_payout_base'],'10.00')
        with self.assertRaises(HTTPException):self.plan([card,cash],requested=D('70.01'))
    def test_invalid_shapes_duplicate_ids_resource_bounds_and_nonfinite_values_fail(self):
        row=self.row()
        for collections,payouts in [([row,row],[]),([row]*501,[]),([row],[self.prior(row,'1','10')]*2001),([{}],[])]:
            with self.subTest(rows=len(collections)),self.assertRaises(HTTPException):self.plan(collections,payouts)
        for value in [D('NaN'),D('Infinity'),D('-1'),D('0'),True,1.0]:
            with self.subTest(value=str(value)),self.assertRaises(HTTPException):self.plan([row],requested=value)
        for changes in [{'received_at':self.now.replace(tzinfo=None)},{'exchange_rate_snapshot':D('NaN')},{'payment_currency_code':'<svg>'},{'payment_places_snapshot':True}]:
            with self.subTest(changes=changes),self.assertRaises(HTTPException):self.plan([{**row,**changes}])
        with self.assertRaises(HTTPException):self.plan([row],provider_confirmed=True)

    def test_legitimate_full_settlement_fx_rounding_is_disclosed_without_current_rate(self):
        row=self.row('.03','1',0,exchange_rate_snapshot=D('20'))
        result=self.plan([row],original=D('.03'),collected=D('.03'),outstanding=D(0),requested=D('.03'))
        self.assertEqual(result['allocations'][0]['amount_original'],'1')
        self.assertEqual(result['allocations'][0]['allocation_variance_base'],'-0.02')
        self.assertEqual(result['allocations'][0]['exchange_rate_snapshot'],'20')
        with self.assertRaises(HTTPException):self.plan([{**row,'exchange_rate_snapshot':D('1')}],original=D('.03'),collected=D('.03'),outstanding=D(0),requested=D('.03'))
