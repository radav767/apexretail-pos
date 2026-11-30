"""Frozen collection refund disclosures; never read current debt or currency settings."""
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from app.models import CreditCollectionRefund,CreditRefundAdjustment

async def snapshot(db,sale):
    if sale.payment_method!='collection_refund':return None
    notes=(await db.execute(select(CreditRefundAdjustment).where(CreditRefundAdjustment.refund_sale_id==sale.id,CreditRefundAdjustment.company_id==sale.company_id))).scalars().all()
    allocations=(await db.execute(select(CreditCollectionRefund).where(CreditCollectionRefund.refund_sale_id==sale.id,CreditCollectionRefund.company_id==sale.company_id).order_by(CreditCollectionRefund.collection_id))).scalars().all()
    debt=sum((r.amount for r in notes),Decimal(0));cash=sum((r.amount_base for r in allocations),Decimal(0))
    if debt+cash!=-sale.total_amount or len(notes)>1 or len(allocations)>500:
        raise HTTPException(409,'Original collected-credit receipt evidence requires review')
    rows=[['Payment','COLLECTED CREDIT REFUND'],['Scope','Recorded accounting only'],['Debt reduction',format(debt,'.2f')+' '+sale.base_currency_code]]
    legs=[]
    for r in allocations:
        rows.extend([['Cash refund',format(r.amount_original,f'.{r.payment_places_snapshot}f')+' '+r.payment_currency_code],['Base reversal',format(r.amount_base,'.2f')+' '+r.base_currency_code],['Original collection',str(r.collection_id)]])
        if r.payment_currency_code!=r.base_currency_code:rows.append(['Rate 1 '+r.base_currency_code,format(r.exchange_rate_snapshot,'f')+' '+r.payment_currency_code])
        legs.append({'collection_id':str(r.collection_id),'currency_code':r.payment_currency_code,'currency_places':r.payment_places_snapshot,'amount_base':str(r.amount_base),'amount_original':str(r.amount_original),'rate':str(r.exchange_rate_snapshot)})
    return {'version':'collection-receipt-v1','scope':'recorded accounting only','provider_confirmed':False,'original_sale_id':str(sale.original_sale_id),'base_code':sale.base_currency_code,
        'debt_reduction_base':str(debt),'cash_refund_base':str(cash),'legs':legs,'rows':rows}
