"""Original C10/C11 three-source allocation math; never posting/payout authority.

The caller must lock and validate actual original rows/current actor/shift and
compare original-item refund evidence. No present currency/catalogue setting is
an input. All sums conserve base minor units, never unlike native currencies.
"""
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import re
from .planning import amount,money,half_up
from .collection_refunds import identity,currency,reject

def units(value,places):
    if isinstance(value,bool):reject('Original monetary units require review')
    return amount(value,places)

def hash_value(value):
    if not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value):reject('Original command proof requires review')
    return value

def source(kind,row,company,sale,receivable,base_code,command_hash):
    key=identity(row['id'])
    if identity(row['company_id'])!=company:reject('Original source tenant differs')
    if kind=='tender':
        if identity(row['sale_id'])!=sale:reject('Original tender sale differs')
        method=row['method'];places=row['currency_places'];code=currency(row['currency_code'])
        applied=row['applied_base'];native=row['applied_original'];at=None;proof=command_hash
    else:
        if identity(row['receivable_id'])!=receivable:reject('Original collection receivable differs')
        method=row['payment_method'];places=row['payment_places_snapshot'];code=currency(row['payment_currency_code'])
        applied=row['amount'];native=row['original_amount'];at=row['received_at'];proof=hash_value(row['command_hash'])
        if (row['base_places_snapshot']!=2 or type(row['base_places_snapshot']) is not int or currency(row['base_currency_code'])!=base_code
                or not isinstance(at,datetime) or at.tzinfo is None or at.utcoffset() is None):reject('Original collection base precision or order requires review')
    if type(places) is not int or not 0<=places<=4:reject('Original source precision is unknown')
    rate=row['exchange_rate_snapshot'];rate_id=identity(row['exchange_rate_id']) if row['exchange_rate_id'] else None
    if not isinstance(rate,Decimal) or not rate.is_finite() or not 0<rate<=Decimal('10000000000') or rate.as_tuple().exponent < -10 or len(rate.as_tuple().digits)>20:reject('Original source frozen rate requires review')
    base,native=units(applied,2),units(native,places)
    tender,change=units(row['tendered_original'] if kind=='tender' else row['tendered_amount_original'],places),units(row['change_original'] if kind=='tender' else row['change_amount_original'],places)
    if base<=0 or native<=0 or code==base_code and (places!=2 or rate!=1 or rate_id is not None):reject('Original source base/native currency proof differs')
    if method=='credit':
        if kind!='tender' or code!=base_code or base!=native or tender!=0 or change!=0:reject('Original unpaid credit leg is not cash')
    elif method not in {'cash','card','mobile'} or tender-change!=native or change<0 or method!='cash' and change!=0:reject('Original cash applied/tender/change evidence differs')
    if kind=='tender' and method not in {'cash','credit'}:reject('Combined refund supports only original cash/credit split sources')
    if kind=='collection' and base!=half_up(Fraction(native,10**places)/Fraction(rate)*100) and native!=half_up(Fraction(base,100)*Fraction(rate)*10**places):reject('Original collection has no valid rounding provenance')
    return {'id':key,'kind':kind,'method':method,'base':base,'native':native,'places':places,'code':code,'rate':rate,'rate_id':rate_id,'proof':proof,'at':at,'used_base':0,'used_native':0}

def use(saved,base,native):
    base,native=units(base,2),units(native,saved['places'])
    if base<=0 or native<=0:reject('Prior source allocation must be positive')
    saved['used_base']+=base;saved['used_native']+=native
    return base

def complete_budget(saved):
    if (saved['used_base']>saved['base'] or saved['used_native']>saved['native']
            or saved['used_native']!=half_up(Fraction(saved['native']*saved['used_base'],saved['base']))):reject('Prior cumulative original source budget differs')

def allocate(saved,take):
    native=half_up(Fraction(saved['native']*(saved['used_base']+take),saved['base']))-saved['used_native']
    if take<=0 or native<=0 or native>saved['native']-saved['used_native']:reject('Positive base payout is below original native units; review the allocation')
    converted=half_up(Fraction(native,10**saved['places'])/Fraction(saved['rate'])*100)
    return {'source_kind':saved['kind'],'source_id':saved['id'],'source_command_hash':saved['proof'],
            'payment_currency_code':saved['code'],'payment_places_snapshot':saved['places'],'exchange_rate_id':saved['rate_id'],
            'exchange_rate_snapshot':format(saved['rate'],'f'),'amount_base':money(take,2),'amount_original':money(native,saved['places']),
            'allocation_variance_base':money(take-converted,2),'provider_confirmed':False}

def _plan(*,company_id,original_sale_id,original_command_hash,base_currency_code,original_total,requested_total,receivable,
          tenders,collections,legacy_allocations,combined_headers,combined_allocations,debt_note_total,refunded_total):
    company,sale=identity(company_id),identity(original_sale_id);base_code=currency(base_currency_code);proof=hash_value(original_command_hash)
    recv=identity(receivable['id'])
    if identity(receivable['company_id'])!=company or identity(receivable['sale_id'])!=sale or currency(receivable['currency_code'])!=base_code:reject('Original credit receivable ownership differs')
    for rows,bound in [(tenders,20),(collections,500),(legacy_allocations,2000),(combined_headers,2000),(combined_allocations,4000)]:
        if not isinstance(rows,(list,tuple)) or len(rows)>bound:reject('Original source history exceeds bounded review')
    total,target,previous,note_total=map(lambda v:units(v,2),[original_total,requested_total,refunded_total,debt_note_total])
    if total<=0 or target<=0 or min(previous,note_total)<0 or previous+target>total or not 2<=len(tenders)<=20:reject('Original item/refund base budget differs')
    original={}
    for row in tenders:
        value=source('tender',row,company,sale,recv,base_code,proof)
        if value['id'] in original:reject('Duplicate original tender identity')
        original[value['id']]=value
    credits=[s for s in original.values() if s['method']=='credit'];cash=[s for s in original.values() if s['method']=='cash']
    if len(credits)!=1 or not cash or sum(s['base'] for s in original.values())!=total:reject('Original cash/credit tender ownership differs')
    credit=credits[0];orig,collected,credited,due=map(lambda v:units(v,2),[receivable['original_amount'],receivable['amount_settled'],receivable['amount_credited'],receivable['outstanding_balance']])
    if orig!=credit['base'] or min(collected,credited,due)<0 or collected+credited+due!=orig or note_total!=credited:reject('Original debt and immutable note projection differs')
    collected_sources={}
    for row in collections:
        value=source('collection',row,company,sale,recv,base_code,proof)
        if value['id'] in collected_sources:reject('Duplicate original collection identity')
        collected_sources[value['id']]=value
    if sum(s['base'] for s in collected_sources.values())!=collected:reject('Original collected inflow differs from settled credit')
    legacy_total=legacy_debt=0;seen=set()
    for row in legacy_allocations:
        key=(identity(row['refund_sale_id']),identity(row['tender_id']))
        if key in seen or key[1] not in original or identity(row['company_id'])!=company or identity(row['refund_original_sale_id'])!=sale:reject('Legacy refund source ownership differs')
        seen.add(key);saved=original[key[1]]
        if row['kind']!=('debt_reduction' if saved['method']=='credit' else 'paid_refund'):reject('Legacy refund tender kind differs')
        applied=use(saved,row['amount_base'],row['amount_original']);legacy_total+=applied
        if saved['method']=='credit':legacy_debt+=applied
    headers={};new_debt=new_total=0
    for row in combined_headers:
        key=identity(row['refund_sale_id'])
        if key in headers or identity(row['company_id'])!=company or identity(row['original_sale_id'])!=sale or identity(row['receivable_id'])!=recv or identity(row['credit_tender_id'])!=credit['id'] or currency(row['base_currency_code'])!=base_code or type(row['base_places_snapshot']) is not int or row['base_places_snapshot']!=2:reject('Combined refund header ownership differs')
        total_base,debt,cash_paid,collection_paid=map(lambda v:units(v,2),[row['total_base'],row['debt_reduction_base'],row['cash_tender_base'],row['cash_collection_base']])
        if total_base<=0 or min(debt,cash_paid,collection_paid)<0 or debt+cash_paid+collection_paid!=total_base:reject('Prior combined refund does not conserve base units')
        headers[key]={'cash':cash_paid,'collection':collection_paid,'used_cash':0,'used_collection':0};new_debt+=debt;new_total+=total_base
    if legacy_debt+new_debt!=credited:reject('All original debt notes must bind original legacy/combined refund evidence')
    seen=set()
    for row in combined_allocations:
        refund=identity(row['refund_sale_id']);kind=row['source_kind'];key=identity(row['source_id']);identity_key=(refund,kind,key)
        if refund not in headers or identity_key in seen or identity(row['company_id'])!=company or kind not in {'tender','collection'}:reject('Prior combined allocation has no unique original header')
        seen.add(identity_key);saved=(original if kind=='tender' else collected_sources).get(key)
        if not saved or saved['method']!='cash':reject('Combined payout is not an original cash source')
        if (row['source_command_hash']!=saved['proof'] or row['payment_currency_code']!=saved['code'] or type(row['payment_places_snapshot']) is not int or row['payment_places_snapshot']!=saved['places'] or row['exchange_rate_snapshot']!=saved['rate'] or (identity(row['exchange_rate_id']) if row['exchange_rate_id'] else None)!=saved['rate_id']):reject('Prior payout changed original currency/rate/precision/proof')
        applied=use(saved,row['amount_base'],row['amount_original']);headers[refund]['used_cash' if kind=='tender' else 'used_collection']+=applied
    for header in headers.values():
        if header['cash']!=header['used_cash'] or header['collection']!=header['used_collection']:reject('Prior combined payout component sum differs')
    for saved in [*original.values(),*collected_sources.values()]:complete_budget(saved)
    if legacy_total+new_total!=previous or credited+sum(s['used_base'] for s in collected_sources.values())>orig:reject('Original refund/item/credit totals do not conserve original source')
    if due and any(s['used_base'] for s in [*cash,*collected_sources.values()]):reject('Prior cash refund contradicts the original debt-first order')
    debt=min(target,due);remaining=target-debt;allocations=[];cash_paid=collection_paid=0
    for saved in sorted(cash,key=lambda r:r['id']):
        take=min(remaining,saved['base']-saved['used_base'])
        if take:allocations.append(allocate(saved,take));cash_paid+=take;remaining-=take
        if not remaining:break
    for saved in sorted(collected_sources.values(),key=lambda r:(r['at'],r['id'])):
        if not remaining:break
        if saved['method']!='cash':continue
        take=min(remaining,saved['base']-saved['used_base'])
        if take:allocations.append(allocate(saved,take));collection_paid+=take;remaining-=take
    if remaining:reject('Refund exceeds eligible original cash/credit sources; noncash/provider review is required')
    return {'contract_version':'split-collection-refund-plan-v1','review_only':True,'posting_enabled':False,'provider_invoked':False,
            'base_currency_code':base_code,'base_places_snapshot':2,'requested_base':money(target,2),'debt_reduction_base':money(debt,2),
            'original_cash_base':money(cash_paid,2),'collected_cash_base':money(collection_paid,2),'remaining_debt_base':money(due-debt,2),
            'allocations':allocations}

def split_collection_refund_plan(**evidence):
    try:return _plan(**evidence)
    except (KeyError,TypeError,AttributeError,ArithmeticError):reject('Incomplete original split/collection refund evidence requires review')
