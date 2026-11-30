"""Versioned PO estimates and original cumulative receipt/return allocations; no payment."""
from datetime import date
from decimal import Decimal,ROUND_HALF_UP,localcontext
from fractions import Fraction
from typing import Literal
from uuid import UUID
from pydantic import Field,model_validator
from fastapi import HTTPException
from sqlalchemy import select
from app.models import CompanyCurrency,CurrencyExchangeRate,CompanySetting
from app.accounting.planning import half_up,money
from .schema import Strict,POInput

class OriginalPrice(Strict):
    line_id:UUID
    unit_price:Decimal=Field(ge=0,max_digits=18,decimal_places=4)
class PurchaseTerms(Strict):
    expected_delivery_on:date|None
    currency_code:str=Field(pattern=r'^[A-Z0-9]{1,8}$')
    currency_places:int=Field(ge=0,le=4)
    base_currency_code:str=Field(pattern=r'^[A-Z0-9]{1,8}$')
    exchange_rate_id:UUID|None
    exchange_rate_snapshot:Decimal=Field(gt=0,max_digits=20,decimal_places=10)
    tax_rate:Decimal=Field(ge=0,le=100,max_digits=7,decimal_places=4)
    tax_inclusive:bool
    inventory_cost_basis:Literal['net','gross']
    prices:list[OriginalPrice]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def distinct(self):
        if len({r.line_id for r in self.prices})!=len(self.prices):raise ValueError('Original purchase price identities must be distinct')
        return self
class POInputV2(POInput):
    contract_version:Literal['purchase-terms-v2']
    terms:PurchaseTerms
class POEditV2(POInputV2):version:int=Field(ge=1)

def rounded(n,places):return n.quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP)
def text(n,places):return format(rounded(n,places),f'.{places}f')

def require_posting():
    from app.core.config import get_settings
    settings=get_settings()
    if settings.purchase_terms_mode!='test' or settings.app_env!='test':
        raise HTTPException(503,'Versioned purchasing remains unavailable pending complete release qualification')

async def freeze(db,data):
    require_posting()
    terms=data.terms
    currencies=(await db.execute(select(CompanyCurrency).where(CompanyCurrency.company_id==data.company_id).execution_options(populate_existing=True))).scalars().all()
    base=next((r for r in currencies if r.is_base),None);currency=next((r for r in currencies if r.code==terms.currency_code),None)
    if not base or not currency or not currency.active or base.code!=terms.base_currency_code or base.decimal_places!=2 or currency.decimal_places!=terms.currency_places:
        raise HTTPException(409,'Configured original currency/base/precision differs; explicitly review revised terms')
    if currency.is_base:
        if terms.exchange_rate_id or terms.exchange_rate_snapshot!=1:raise HTTPException(409,'Base-currency purchase requires rate1 without a foreign rate identity')
    else:
        settings=(await db.execute(select(CompanySetting).where(CompanySetting.company_id==data.company_id,CompanySetting.deleted.is_(False)))).scalar_one_or_none()
        if not settings or not settings.multi_currency_enabled:raise HTTPException(409,'Configured multi-currency purchasing is unavailable')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(db,data.company_id,features=('multi_currency',))
        rate=await db.get(CurrencyExchangeRate,terms.exchange_rate_id) if terms.exchange_rate_id else None
        if not rate or rate.company_id!=data.company_id or rate.currency_id!=currency.id or rate.currency_code!=currency.code or rate.foreign_units_per_base!=terms.exchange_rate_snapshot:
            raise HTTPException(409,'Use the actual immutable configured currency/rate evidence')
    return calculate(data.lines,terms)

def calculate(lines,terms):
    prices={r.line_id:r.unit_price for r in terms.prices}
    if set(prices)!={r.line_id for r in lines}:raise HTTPException(422,'Every stock line requires exactly one original currency price')
    rows=[];p=terms.currency_places;rate=terms.exchange_rate_snapshot
    with localcontext() as ctx:
        ctx.prec=60
        for line in lines:
            price=prices[line.line_id]
            if rounded(price,p)!=price:raise HTTPException(422,'Original price exceeds the declared saved currency precision')
            basis=line.quantity*price;tax_factor=1+terms.tax_rate/100
            if terms.tax_inclusive:
                gross=rounded(basis,p);net=rounded(gross/tax_factor,p);tax=gross-net
                unit_net=price/tax_factor;unit_gross=price
            else:
                net=rounded(basis,p);tax=rounded(net*terms.tax_rate/100,p);gross=net+tax
                unit_net=price;unit_gross=price*tax_factor
            if price>0 and gross==0:raise HTTPException(409,'Positive purchase rounds to zero original units; review quantity/price')
            expected_cost=rounded((unit_net if terms.inventory_cost_basis=='net' else unit_gross)/rate,2)
            if line.unit_cost!=expected_cost:raise HTTPException(409,'Base inventory unit cost differs from the explicit original price/tax/rate/cost basis')
            net_base=rounded(net/rate,2);gross_base=rounded(gross/rate,2);tax_base=gross_base-net_base
            inventory=rounded(line.quantity*line.unit_cost,2)
            if max(net_base,gross_base,inventory)>Decimal('9999999999.99'):raise HTTPException(422,'Purchase line exceeds the supported base-ledger bound')
            rows.append({'line_id':str(line.line_id),'quantity':str(line.quantity),'unit_price_original':text(price,p),
                'net_original':text(net,p),'tax_original':text(tax,p),'gross_original':text(gross,p),
                'net_base':text(net_base,2),'tax_base':text(tax_base,2),'gross_base':text(gross_base,2),'inventory_value_base':text(inventory,2),
                'inventory_rounding_difference_base':text(inventory-(net_base if terms.inventory_cost_basis=='net' else gross_base),2)})
        totals={k:text(sum((Decimal(r[k]) for r in rows),Decimal(0)),p if k.endswith('_original') else 2) for k in ['net_original','tax_original','gross_original','net_base','tax_base','gross_base','inventory_value_base','inventory_rounding_difference_base']}
        if Decimal(totals['gross_original'])>Decimal('99999999999999.9999'):raise HTTPException(422,'Purchase exceeds the supported original supplier-ledger bound')
        if Decimal(totals['gross_base'])>Decimal('9999999999.99'):raise HTTPException(422,'Purchase exceeds the supported total base-ledger bound')
    return {'version':'purchase-terms-v2','input':terms.model_dump(mode='json'),'currency_code':terms.currency_code,'currency_places':p,
        'base_currency_code':terms.base_currency_code,'exchange_rate_id':str(terms.exchange_rate_id) if terms.exchange_rate_id else None,'exchange_rate_snapshot':str(rate),
        'expected_delivery_on':terms.expected_delivery_on.isoformat() if terms.expected_delivery_on else None,'tax_rate':str(terms.tax_rate),'tax_inclusive':terms.tax_inclusive,'inventory_cost_basis':terms.inventory_cost_basis,
        'rows':rows,'totals':totals,'scope':'purchase commitment estimate; not invoice/payable/payment','payment_moved':False}

def allocation(line,before,quantity,places):
    """Allocate net/tax independently, derive gross; final cumulative residual is exact."""
    total=Decimal(line['quantity']);before=Decimal(before);quantity=Decimal(quantity)
    if before<0 or quantity<=0 or before+quantity>total:raise HTTPException(409,'Original financial allocation quantity exceeds its source')
    result={'line_id':line['line_id'],'quantity':str(quantity)}
    for field in ['net_original','tax_original','net_base','tax_base','inventory_value_base']:
        p=places if field.endswith('_original') else 2
        budget=Decimal(line[field]);units=int(budget*10**p)
        old=half_up(Fraction(units)*Fraction(before)/Fraction(total));new=half_up(Fraction(units)*Fraction(before+quantity)/Fraction(total))
        result[field]=money(new-old,p)
    for suffix,p in [('original',places),('base',2)]:result['gross_'+suffix]=text(Decimal(result['net_'+suffix])+Decimal(result['tax_'+suffix]),p)
    return result

async def review(svc,data):
    """Current-authority Decimal cost review; no command identity/reservation/effect."""
    try:
        await svc.current_context(data.company_id,data.branch_id);svc.authorize(data.company_id,owner=True);svc.costs(data.company_id)
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(svc.db,data.company_id);require_posting()
        await svc.branch(data.company_id,data.branch_id)
        supplier=await svc.record(data.company_id,data.supplier_id,'supplier')
        if supplier.state!='active':raise HTTPException(409,'Supplier is inactive')
        prices={p.line_id:p.unit_price for p in data.terms.prices};normalized=[]
        if set(prices)!={line.line_id for line in data.lines}:raise HTTPException(422,'Every stock line requires exactly one original price')
        with localcontext() as ctx:
            ctx.prec=60
            for line in data.lines:
                price=prices[line.line_id];factor=1+data.terms.tax_rate/100
                basis=price/factor if data.terms.tax_inclusive and data.terms.inventory_cost_basis=='net' else price*factor if not data.terms.tax_inclusive and data.terms.inventory_cost_basis=='gross' else price
                try:normalized.append(type(line).model_validate({**line.model_dump(),'unit_cost':rounded(basis/data.terms.exchange_rate_snapshot,2)}))
                except ValueError:raise HTTPException(422,'Reviewed base unit cost exceeds supported stock-ledger precision or bounds') from None
        normalized=data.model_copy(update={'lines':normalized})
        terms=await freeze(svc.db,normalized);await svc.freeze_lines(normalized)
        return {'review_only':True,'reserves_nothing':True,'financial_terms':terms,'lines':[line.model_dump(mode='json') for line in normalized.lines]}
    finally:await svc.db.rollback()
