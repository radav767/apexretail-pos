"""Frozen three-source receipt facts; no current settings, repricing or provider facts."""
import hashlib,json,re
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from app.models.split_collection_refund import SplitCollectionRefund

def disclosure(accounting,original_sale_id,total):
    base=accounting['base_currency_code'];debt=Decimal(accounting['debt_reduction_base']);original=Decimal(accounting['original_cash_base']);collected=Decimal(accounting['collected_cash_base'])
    if not re.fullmatch('[A-Z0-9]{1,8}',base) or not all(r.is_finite() for r in [debt,original,collected,Decimal(total)]) or min(debt,original,collected)<0 or debt+original+collected!=-Decimal(total) or type(accounting['allocations']) is not list or len(accounting['allocations'])>520:raise HTTPException(409,'Original combined receipt base components differ')
    rows=[['Payment','SPLIT CREDIT REFUND'],['Scope','Recorded accounting only'],['Debt reduction',format(debt,'.2f')+' '+base],['Original cash reversal',format(original,'.2f')+' '+base],['Collected-credit cash reversal',format(collected,'.2f')+' '+base]];legs=[];seen=set();by_kind={'tender':Decimal(0),'collection':Decimal(0)}
    for r in accounting['allocations']:
        key=(r['source_kind'],r['source_id']);places=r['payment_places_snapshot'];code=r['payment_currency_code'];native=Decimal(r['amount_original']);applied=Decimal(r['amount_base']);rate=Decimal(r['exchange_rate_snapshot'])
        if key in seen or key[0] not in by_kind or not re.fullmatch('[0-9a-f-]{36}',key[1]) or not re.fullmatch('[A-Z0-9]{1,8}',code) or type(places) is not int or not 0<=places<=4 or not native.is_finite() or not applied.is_finite() or not rate.is_finite() or min(native,applied,rate)<=0 or native!=native.quantize(Decimal(1).scaleb(-places)):raise HTTPException(409,'Original combined receipt source proof requires review')
        seen.add(key);by_kind[key[0]]+=applied;label='Original cash tender' if key[0]=='tender' else 'Original cash collection'
        rows.extend([[label,format(native,f'.{places}f')+' '+code],['Base reversal',format(applied,'.2f')+' '+base],['Original source',key[1]]])
        if code!=base:rows.append(['Rate 1 '+base,format(rate,'f')+' '+code])
        legs.append({'source_kind':key[0],'source_id':key[1],'currency_code':code,'currency_places':places,'amount_base':str(applied),'amount_original':str(native),'rate':str(rate)})
    if by_kind['tender']!=original or by_kind['collection']!=collected or len(legs)>520:raise HTTPException(409,'Original combined receipt allocations differ')
    return {'version':'split-collection-receipt-v1','scope':'recorded accounting only','provider_confirmed':False,'original_sale_id':str(original_sale_id),'base_code':base,'debt_reduction_base':str(debt),'original_cash_refund_base':str(original),'collected_cash_refund_base':str(collected),'legs':legs,'rows':rows}

async def snapshot(db,sale):
    if sale.payment_method!='split_collection_refund':return None
    row=(await db.execute(select(SplitCollectionRefund).where(SplitCollectionRefund.company_id==sale.company_id,SplitCollectionRefund.refund_sale_id==sale.id))).scalar_one_or_none()
    if not row or hashlib.sha256(row.result_json.encode()).hexdigest()!=row.result_sha256:raise HTTPException(409,'Original combined receipt proof missing or changed')
    try:
        body=json.loads(row.result_json)
        if body['contract_version']!='split-collection-refund-v1' or body['sale']['id']!=str(sale.id) or body['request_id']!=str(row.request_id) or body['provider_invoked'] is not False:raise ValueError()
        expected=disclosure(body['accounting'],row.original_sale_id,sale.total_amount)
        if body['sale'].get('split_collection_accounting')!=expected:raise ValueError()
        return expected
    except (KeyError,TypeError,ValueError,ArithmeticError):raise HTTPException(409,'Original combined receipt proof requires review') from None
