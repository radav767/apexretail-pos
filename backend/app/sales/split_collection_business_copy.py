"""New-method adapter only: committed accounting sources, never fiscal/settlement claims."""
import re
from decimal import Decimal,ROUND_HALF_UP,localcontext
from sqlalchemy import select
from fastapi import HTTPException
from app.models import SaleTender,CreditSettlement,CreditRefundAdjustment,CreditReceivable,SaleCommandReceipt
from app.models.split_collection_refund import SplitCollectionRefund,SplitCollectionAllocation
from .split_collection_receipts import snapshot
from app.accounting.planning import tenders as original_tender_plan

def unavailable():raise HTTPException(409,'Original combined business-copy journal requires review')

def number(value):
    if value is None:unavailable()
    value=Decimal(value)
    if not value.is_finite():unavailable()
    return value

async def validate_original(db,sale,items,proof):
    """Only the original parent of a NEW combined credit note may use this.

    Missing legacy discount components remain NULL. Known components must fit
    frozen unit-price/net budgets; no missing residual is assigned to a position.
    Generic invoice/other credit-note validators remain unchanged.
    """
    if sale.original_sale_id or sale.payment_method!='split' or not sale.branch_id or not sale.base_currency_code or not items or len(items)>5000:unavailable()
    if not proof or proof.sale_id!=sale.id or proof.company_id!=sale.company_id or proof.branch_id!=sale.branch_id or proof.device_id!=sale.device_id or proof.client_sale_id!=sale.client_sale_id or not re.fullmatch('[a-f0-9]{64}',proof.payload_hash or ''):unavailable()
    total,subtotal,tax=(number(getattr(sale,k)) for k in ['total_amount','subtotal_amount','tax_amount'])
    if total<=0 or subtotal<0 or tax<0 or total!=subtotal+tax or sum((number(i.tax_amount) for i in items),Decimal(0))!=tax or sum((number(i.line_total) for i in items),Decimal(0))!=(total if sale.tax_inclusive else subtotal):unavailable()
    seen=set();gross_total=Decimal(0);known_lines=Decimal(0);line_evidence=[];missing=[]
    for item in items:
        key=(item.product_id,item.variant_id);quantity=number(item.quantity);price=number(item.unit_price);net=number(item.line_total)
        if key in seen or quantity<=0 or price<0 or net<=0 or item.tax_rate_snapshot is None or number(item.tax_rate_snapshot)<0 or type(item.tax_exempt_snapshot) is not bool or not item.selling_unit or not item.product_name or item.variant_id and not item.variant_name_snapshot:unavailable()
        seen.add(key)
        with localcontext() as context:
            context.prec=60;gross=(price*quantity).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        if gross<=0 or net>gross:unavailable()
        gross_total+=gross
        line_discount=None if item.line_discount_amount is None else number(item.line_discount_amount)
        if line_discount is None:missing.append('item:'+str(item.id)+':line_discount_amount')
        else:
            if line_discount<0 or line_discount>=gross or line_discount>gross-net or line_discount!=line_discount.quantize(Decimal('.01')):unavailable()
            known_lines+=line_discount
        line_evidence.append({'original_item_id':str(item.id),'line_discount_amount':str(line_discount) if line_discount is not None else None})
    total_discount=None if sale.discount_amount is None else number(sale.discount_amount)
    wide=None if sale.sale_discount_amount is None else number(sale.sale_discount_amount)
    net_reduction=gross_total-(total if sale.tax_inclusive else subtotal)
    if total_discount is None:missing.append('sale:discount_amount')
    elif total_discount<0 or total_discount!=net_reduction or total_discount!=total_discount.quantize(Decimal('.01')):unavailable()
    if wide is None:missing.append('sale:sale_discount_amount')
    elif wide<0 or wide!=wide.quantize(Decimal('.01')):unavailable()
    known=known_lines+(wide if wide is not None else Decimal(0))
    if known>(total_discount if total_discount is not None else net_reduction):unavailable()
    if not missing and known!=total_discount:unavailable()
    tenders=(await db.execute(select(SaleTender).where(SaleTender.company_id==sale.company_id,SaleTender.sale_id==sale.id).order_by(SaleTender.id).limit(21))).scalars().all()
    if not 2<=len(tenders)<=20 or sum((number(t.applied_base) for t in tenders),Decimal(0))!=total or sum(t.method=='credit' for t in tenders)!=1 or not any(t.method=='cash' for t in tenders):unavailable()
    frozen_inputs=[]
    for tender in tenders:
        base,native,rate=(number(getattr(tender,k)) for k in ['applied_base','applied_original','exchange_rate_snapshot']);places=tender.currency_places
        if tender.method not in {'cash','credit'} or base<=0 or native<=0 or rate<=0 or type(places) is not int or not 0<=places<=4 or not re.fullmatch('[A-Z0-9]{1,8}',tender.currency_code or '') or native!=native.quantize(Decimal(1).scaleb(-places)):unavailable()
        if tender.method=='credit':
            if tender.currency_code!=sale.base_currency_code or places!=2 or native!=base or rate!=1 or tender.exchange_rate_id is not None or number(tender.tendered_original)!=0 or number(tender.change_original)!=0:unavailable()
        else:
            paid,change=number(tender.tendered_original),number(tender.change_original)
            if paid<native or change<0 or paid-change!=native:unavailable()
            if tender.currency_code==sale.base_currency_code and (places!=2 or rate!=1 or tender.exchange_rate_id is not None) or tender.currency_code!=sale.base_currency_code and tender.exchange_rate_id is None:unavailable()
        # Re-run the exact original bounded whole-tender integer/Fraction planner.
        # Cash allocation may retain largest-remainder FX variance; no per-leg
        # zero-variance assertion, epsilon or current currency lookup is used.
        frozen_inputs.append({'id':tender.id,'method':tender.method,'currency':tender.currency_code,'places':places,'applied':native,'tendered':number(tender.tendered_original) if tender.method=='cash' else native,'rate':rate,'quoted_base':base})
    try:original_tender_plan(total,2,frozen_inputs)
    except HTTPException:unavailable()
    return {'version':'combined-original-discount-evidence-v1','discount_amount':str(total_discount) if total_discount is not None else None,'sale_discount_amount':str(wide) if wide is not None else None,'line_components':line_evidence,'unretained_fields':missing,'all_components_retained':not missing,'notice':'Original discount components were not separately retained where null; no zero or component allocation is inferred.' if missing else 'Original retained discount components checked against frozen source totals.'}

async def extend(db,sale,source,*,refund):
    if not refund or sale.payment_method!='split_collection_refund':unavailable()
    metadata=await snapshot(db,sale)
    header=(await db.execute(select(SplitCollectionRefund).where(SplitCollectionRefund.company_id==sale.company_id,SplitCollectionRefund.refund_sale_id==sale.id))).scalar_one_or_none()
    if not header or header.request_id!=sale.client_sale_id or header.original_sale_id!=sale.original_sale_id:unavailable()
    proof=(await db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.company_id==sale.company_id,SaleCommandReceipt.sale_id==sale.original_sale_id))).scalar_one_or_none()
    if not proof or proof.payload_hash!=header.source_command_hash:unavailable()
    receivable=await db.get(CreditReceivable,header.receivable_id)
    if not receivable or receivable.company_id!=sale.company_id or receivable.sale_id!=sale.original_sale_id:unavailable()
    notes=(await db.execute(select(CreditRefundAdjustment).where(CreditRefundAdjustment.company_id==sale.company_id,CreditRefundAdjustment.refund_sale_id==sale.id))).scalars().all()
    if len(notes)>1 or any(n.receivable_id!=header.receivable_id for n in notes) or sum((n.amount for n in notes),Decimal(0))!=header.debt_reduction_base:unavailable()
    allocations=(await db.execute(select(SplitCollectionAllocation).where(SplitCollectionAllocation.company_id==sale.company_id,SplitCollectionAllocation.refund_sale_id==sale.id).order_by(SplitCollectionAllocation.source_kind,SplitCollectionAllocation.id).limit(521))).scalars().all()
    if len(allocations)!=len(metadata['legs']) or len(allocations)>520:unavailable()
    commands=[]
    for allocation in allocations:
        if allocation.receivable_id!=header.receivable_id or not re.fullmatch('[a-f0-9]{64}',allocation.source_command_hash):unavailable()
        if allocation.source_kind=='tender':
            original=await db.get(SaleTender,allocation.tender_id)
            if not original or original.company_id!=sale.company_id or original.sale_id!=sale.original_sale_id or original.method!='cash' or allocation.source_command_hash!=proof.payload_hash:unavailable()
            commands.append({'source_kind':'tender','source_id':str(original.id),'original_sale_command_hash':proof.payload_hash,'original_amount':str(original.applied_original),'amount_base':str(original.applied_base),'rate':str(original.exchange_rate_snapshot),'currency':original.currency_code,'precision':original.currency_places})
        elif allocation.source_kind=='collection':
            original=await db.get(CreditSettlement,allocation.collection_id)
            if not original or original.company_id!=sale.company_id or original.receivable_id!=header.receivable_id or original.payment_method!='cash' or allocation.source_command_hash!=original.command_hash:unavailable()
            commands.append({'source_kind':'collection','source_id':str(original.id),'original_collection_command_hash':original.command_hash,'receipt_number':original.receipt_number,'original_amount':str(original.original_amount),'amount_base':str(original.amount),'rate':str(original.exchange_rate_snapshot),'currency':original.payment_currency_code,'precision':original.payment_places_snapshot})
        else:unavailable()
    source['split_allocations']=None;source['collection_allocations']=None
    source['split_collection_allocations']=metadata
    source['split_collection_response_proof']={'request_id':str(header.request_id),'result_sha256':header.result_sha256,'original_sale_command_hash':header.source_command_hash}
    source['original_cash_source_commands']=commands
    source['debt_reductions']=[{'id':str(n.id),'receivable_id':str(n.receivable_id),'amount':str(n.amount)} for n in notes]
    return source
