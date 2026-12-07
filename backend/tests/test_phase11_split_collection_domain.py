"""New pure allocation/schema contract only; not a refund service or real payout."""
import copy,unittest
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from uuid import UUID,uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.accounting.split_collection_refunds import split_collection_refund_plan
from app.sales.split_collection_schema import SplitCollectionCreate,SplitCollectionReview

def uid(n):return str(UUID(int=n))
def fixture():
 c,s,r=uid(100),uid(200),uid(300);rate_id=uid(400)
 def leg(n,method,base,native,code,places,rate,change='0'):
  return dict(id=uid(n),company_id=c,sale_id=s,method=method,currency_code=code,currency_places=places,applied_base=Decimal(base),applied_original=Decimal(native),tendered_original=Decimal(native)+Decimal(change) if method=='cash' else Decimal(0),change_original=Decimal(change),exchange_rate_id=None if code=='USD' else rate_id,exchange_rate_snapshot=Decimal(rate))
 collection=dict(id=uid(30),company_id=c,receivable_id=r,payment_method='cash',base_currency_code='USD',base_places_snapshot=2,payment_currency_code='EUR',payment_places_snapshot=4,amount=Decimal('20'),original_amount=Decimal('60.0000'),tendered_amount_original=Decimal('65.0000'),change_amount_original=Decimal('5.0000'),exchange_rate_id=rate_id,exchange_rate_snapshot=Decimal('3'),command_hash='c'*64,received_at=datetime(2026,12,5,tzinfo=timezone.utc))
 return dict(company_id=c,original_sale_id=s,original_command_hash='a'*64,base_currency_code='USD',original_total='100.00',requested_total='100.00',receivable=dict(id=r,company_id=c,sale_id=s,currency_code='USD',original_amount='30.00',amount_settled='20.00',amount_credited='0.00',outstanding_balance='10.00'),tenders=[leg(1,'cash','60','180','JPY',0,'3','12'),leg(2,'cash','10','12.3456','GBP',4,'1.23456'),leg(3,'credit','30','30','USD',2,'1')],collections=[collection],legacy_allocations=[],combined_headers=[],combined_allocations=[],debt_note_total='0.00',refunded_total='0.00')

def record(evidence,plan,n=500):
 result=copy.deepcopy(evidence);refund=uid(n);debt=Decimal(plan['debt_reduction_base']);recv=result['receivable'];recv['amount_credited']=str(Decimal(recv['amount_credited'])+debt);recv['outstanding_balance']=str(Decimal(recv['outstanding_balance'])-debt);result['debt_note_total']=recv['amount_credited'];result['refunded_total']=str(Decimal(result['refunded_total'])+Decimal(plan['requested_base']))
 result['combined_headers'].append(dict(refund_sale_id=refund,company_id=result['company_id'],original_sale_id=result['original_sale_id'],receivable_id=recv['id'],credit_tender_id=uid(3),base_currency_code='USD',base_places_snapshot=2,total_base=plan['requested_base'],debt_reduction_base=plan['debt_reduction_base'],cash_tender_base=plan['original_cash_base'],cash_collection_base=plan['collected_cash_base']))
 for row in plan['allocations']:result['combined_allocations'].append({**row,'id':str(uuid4()),'refund_sale_id':refund,'company_id':result['company_id'],'exchange_rate_snapshot':Decimal(row['exchange_rate_snapshot'])})
 return result

class SplitCollectionDomainTests(unittest.TestCase):
 def test_three_components_conserve_base_not_unlike_native_amounts(self):
  p=split_collection_refund_plan(**fixture());self.assertEqual([p[k] for k in ['requested_base','debt_reduction_base','original_cash_base','collected_cash_base']],['100.00','10.00','70.00','20.00']);self.assertEqual([a['amount_original'] for a in p['allocations']],['180','12.3456','60.0000']);self.assertTrue(all(a['provider_confirmed'] is False for a in p['allocations']));self.assertFalse(p['posting_enabled'])
 def test_debt_only_then_partial_final_preserves_independent_exact_residuals(self):
  e=fixture();e['requested_total']='1.00';first=split_collection_refund_plan(**e);self.assertEqual(first['allocations'],[]);e=record(e,first);e['requested_total']='99.00';final=split_collection_refund_plan(**e);self.assertEqual(final['debt_reduction_base'],'9.00');self.assertEqual(final['collected_cash_base'],'20.00');e=record(e,final,501);e['requested_total']='.01'
  with self.assertRaises(HTTPException):split_collection_refund_plan(**e)
 def test_legacy_partial_then_new_final_four_place_cash_residual(self):
  e=fixture();e['receivable'].update(amount_settled='30',outstanding_balance='0');e['collections'][0].update(amount=Decimal(30),original_amount=Decimal(90),tendered_amount_original=Decimal(95));leg=e['tenders'][0];leg.update(currency_code='FX4',currency_places=4,applied_original=Decimal('60.0001'),tendered_original=Decimal('65.0001'),change_original=Decimal(5),exchange_rate_snapshot=Decimal('1.0000016667'));e['legacy_allocations']=[dict(refund_sale_id=uid(600),tender_id=leg['id'],company_id=e['company_id'],refund_original_sale_id=e['original_sale_id'],kind='paid_refund',amount_base='.01',amount_original='.0100')];e['refunded_total']='.01';e['requested_total']='99.99';p=split_collection_refund_plan(**e);self.assertEqual(p['allocations'][0]['amount_original'],'59.9901');self.assertEqual(Decimal('.0100')+Decimal(p['allocations'][0]['amount_original']),Decimal('60.0001'))
 def test_new_partial_then_final_each_collection_precision(self):
  for places in range(5):
   with self.subTest(places=places):
    e=fixture();e['receivable'].update(amount_settled='30.00',outstanding_balance='0.00');c=e['collections'][0];c.update(amount=Decimal(30),original_amount=Decimal(90),tendered_amount_original=Decimal(96),change_amount_original=Decimal(6),payment_places_snapshot=places);e['requested_total']='75.00';p=split_collection_refund_plan(**e);self.assertEqual(p['collected_cash_base'],'5.00');e=record(e,p);e['requested_total']='25.00';q=split_collection_refund_plan(**e);self.assertEqual(Decimal(p['allocations'][-1]['amount_original'])+Decimal(q['allocations'][-1]['amount_original']),Decimal(90))
 def test_source_order_is_stable_tender_uuid_then_chronological_collection(self):
  e=fixture();e['receivable'].update(amount_settled='30.00',outstanding_balance='0.00');older=copy.deepcopy(e['collections'][0]);older.update(id=uid(99),amount=Decimal(10),original_amount=Decimal(30),tendered_amount_original=Decimal(30),change_amount_original=Decimal(0),received_at=older['received_at']-timedelta(days=1));e['collections'].insert(0,older);e['tenders'].reverse();e['requested_total']='75.00';p=split_collection_refund_plan(**e);self.assertEqual([(r['source_kind'],r['source_id']) for r in p['allocations']],[('tender',uid(1)),('tender',uid(2)),('collection',uid(99))])
 def test_zero_native_does_not_skip_to_another_source_or_claim_paid_base(self):
  e=fixture();e['receivable'].update(amount_settled='30',outstanding_balance='0');e['collections'][0].update(amount=Decimal(30),original_amount=Decimal(90),tendered_amount_original=Decimal(95));e['tenders'][0].update(applied_original=Decimal(1),tendered_original=Decimal(1),change_original=Decimal(0),exchange_rate_snapshot=Decimal('0.0166666667'));e['requested_total']='.01'
  with self.assertRaises(HTTPException) as caught:split_collection_refund_plan(**e)
  self.assertIn('original native units',caught.exception.detail)
 def test_original_change_is_not_an_extra_refund_budget(self):
  e=fixture();e['requested_total']='100.01'
  with self.assertRaises(HTTPException):split_collection_refund_plan(**e)
  e=fixture();e['collections'][0]['change_amount_original']=Decimal(4)
  with self.assertRaises(HTTPException):split_collection_refund_plan(**e)
 def test_wrong_scope_unknown_precision_proof_rate_and_orphan_history_fail(self):
  mutations=[lambda e:e['receivable'].update(company_id=uid(999)),lambda e:e['tenders'][0].update(sale_id=uid(999)),lambda e:e['collections'][0].update(payment_places_snapshot=None),lambda e:e['collections'][0].update(command_hash='unknown'),lambda e:e['collections'][0].update(exchange_rate_snapshot=Decimal('NaN')),lambda e:e.update(debt_note_total='1'),lambda e:e.update(refunded_total='1'),lambda e:e['tenders'][0].update(method='card')]
  for mutation in mutations:
   with self.subTest(mutation=mutation):
    e=fixture();mutation(e)
    with self.assertRaises(HTTPException):split_collection_refund_plan(**e)
 def test_prior_new_components_proofs_and_cumulative_native_budgets_are_checked(self):
  e=fixture();e['requested_total']='90';p=split_collection_refund_plan(**e);history=record(e,p);history['requested_total']='10'
  for mutation in [lambda e:e['combined_headers'][0].update(total_base='89'),lambda e:e['combined_allocations'][0].update(source_command_hash='b'*64),lambda e:e['combined_allocations'][0].update(payment_places_snapshot=4),lambda e:e['combined_allocations'][0].update(amount_original='181'),lambda e:e['combined_allocations'][0].update(refund_sale_id=uid(999))]:
   with self.subTest(mutation=mutation):
    broken=copy.deepcopy(history);mutation(broken)
    with self.assertRaises(HTTPException):split_collection_refund_plan(**broken)
 def test_caller_evidence_is_not_mutated_and_non_cash_collection_is_not_paid_as_cash(self):
  e=fixture();before=copy.deepcopy(e);split_collection_refund_plan(**e);self.assertEqual(e,before);e['collections'][0].update(payment_method='card',tendered_amount_original=Decimal(60),change_amount_original=Decimal(0))
  with self.assertRaises(HTTPException):split_collection_refund_plan(**e)
 def test_strict_new_schema_requires_base_components_and_keeps_legacy_override_unavailable(self):
  e=fixture();p=split_collection_refund_plan(**e);review=dict(contract_version='split-collection-refund-v1',request_id=uuid4(),company_id=e['company_id'],original_sale_id=e['original_sale_id'],branch_id=uid(700),device_id=uid(701),assignment_revision=1,shift_id=uid(702),reason='Synthetic original goods return',items=[{'sale_item_id':uid(703),'quantity':'1'}]);allocation_keys={'source_kind','source_id','source_command_hash','payment_currency_code','payment_places_snapshot','exchange_rate_id','exchange_rate_snapshot','amount_base','amount_original'};body={**review,'expected_total':p['requested_base'],'expected_debt_reduction':p['debt_reduction_base'],'expected_original_cash_base':p['original_cash_base'],'expected_collected_cash_base':p['collected_cash_base'],'allocations':[{k:v for k,v in a.items() if k in allocation_keys} for a in p['allocations']]};SplitCollectionReview(**review);SplitCollectionCreate(**body)
  for change in [dict(expected_collected_cash_base='21'),dict(employee_id=uid(999)),dict(refund_method='cash'),dict(payment_currency_code='USD'),dict(offline=True),dict(allocations=body['allocations']*2)]:
   with self.subTest(change=change):
    with self.assertRaises(ValidationError):SplitCollectionCreate(**{**body,**change})
