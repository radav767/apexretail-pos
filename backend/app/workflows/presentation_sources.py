"""Business copies of committed journals; no current catalog/rate/debt inference."""
import re,hashlib,json
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from app.models import (Sale,SaleItem,SaleCommandReceipt,RefundCommandReceipt,InventoryMovement,SaleItemComponent,CreditReceivable,CreditRefundAdjustment,CreditCollectionRefund,CreditSettlement,CollectionRefundResult)
from .documents import canonical,digest
SHA=re.compile(r'^[0-9a-f]{64}$')

def unavailable(message='Committed business-document source evidence is unavailable; review the original receipt'):
    raise HTTPException(409,message)

def number(value):
    if value is None:unavailable()
    result=Decimal(value)
    if not result.is_finite():unavailable()
    return result

def scalar(value):
    if value is None:return None
    return str(value)

def row_values(row,fields):return {field:scalar(getattr(row,field)) for field in fields}
SALE_FIELDS=('id','client_sale_id','receipt_number','branch_id','device_id','shift_id','created_at','base_currency_code','payment_currency_code','exchange_rate_id','exchange_rate_snapshot','payment_amount_original','tendered_amount_original','change_amount_original','payment_method','amount_received','change_due','tax_name','subtotal_amount','tax_amount','tax_rate','total_amount','discount_amount','sale_discount_amount','customer_name_snapshot','customer_code_snapshot','shop_name_snapshot','branch_name_snapshot','pos_name_snapshot','pos_number_snapshot','original_sale_id','refund_reason')
ITEM_FIELDS=('id','product_id','variant_id','variant_name_snapshot','product_name','quantity','selling_unit','unit_price','line_total','line_discount_amount','tax_rate_snapshot','tax_amount','tax_exempt_snapshot','original_sale_item_id')

def validate_financials(sale,items,*,refund):
    if not sale.branch_id or not sale.base_currency_code or not items or len(items)>5000:unavailable()
    total,subtotal,tax=(number(getattr(sale,k)) for k in ('total_amount','subtotal_amount','tax_amount'))
    if total!=subtotal+tax or (total>=0 if refund else total<=0):unavailable()
    if sum((number(i.tax_amount) for i in items),Decimal(0))!=tax:unavailable()
    expected=total if sale.tax_inclusive else subtotal
    if sum((number(i.line_total) for i in items),Decimal(0))!=expected:unavailable()
    keys=[]
    for item in items:
        if number(item.quantity)<=0 or item.tax_rate_snapshot is None or item.tax_exempt_snapshot is None or not item.selling_unit or not item.product_name:unavailable()
        if (number(item.line_total)>=0 if refund else number(item.line_total)<=0):unavailable()
        if item.variant_id and not item.variant_name_snapshot:unavailable()
        keys.append((item.product_id,item.variant_id))
    if len(set(keys))!=len(keys):unavailable('Repeated effective positions need separately qualified document mapping')
    if not refund:
        discount=number(sale.discount_amount);wide=number(sale.sale_discount_amount)
        if discount<0 or wide<0 or sum((number(i.line_discount_amount) for i in items),Decimal(0))+wide!=discount:unavailable()

def validate_movements(sale,items,movements,*,refund):
    allowed={'refund','variant_refund'} if refund else {'sale','variant_sale'}
    expected={(i.product_id,i.variant_id) for i in items};seen=set();result=[]
    if len(movements)!=len(items):unavailable('Original stock movement ownership is incomplete or ambiguous')
    for movement in movements:
        key=(movement.product_id,movement.variant_id)
        if key not in expected or key in seen or movement.movement_type not in allowed or movement.branch_id!=sale.branch_id or movement.company_id!=sale.company_id or movement.reference!=sale.receipt_number:unavailable()
        quantity=number(movement.quantity)
        if quantity<=0 or number(movement.after_qty)-number(movement.before_qty)!=(quantity if refund else -quantity):unavailable()
        seen.add(key);result.append(row_values(movement,('id','product_id','variant_id','movement_type','quantity','before_qty','after_qty','reference')))
    return result

async def committed_source(db,company,sale_id,*,refund,_combined_parent=False):
    sale=(await db.execute(select(Sale).where(Sale.id==sale_id,Sale.company_id==company).execution_options(populate_existing=True))).scalar_one_or_none()
    if not sale or bool(sale.original_sale_id)!=refund:raise HTTPException(404,'Matching original business-document source not found')
    kind=RefundCommandReceipt if refund else SaleCommandReceipt
    proof=(await db.execute(select(kind).where(kind.sale_id==sale.id,kind.company_id==company))).scalar_one_or_none()
    key=getattr(proof,'request_id',None) if refund else getattr(proof,'client_sale_id',None)
    if not proof or not sale.client_sale_id or sale.client_sale_id!=key or not SHA.fullmatch(proof.payload_hash or '') or proof.branch_id!=sale.branch_id or proof.device_id!=sale.device_id:unavailable()
    items=(await db.execute(select(SaleItem).where(SaleItem.sale_id==sale.id).order_by(SaleItem.id).limit(5001))).scalars().all()
    if (await db.execute(select(SaleItemComponent.id).where(SaleItemComponent.sale_item_id.in_([i.id for i in items])).limit(1))).first():unavailable('Recipe business-document presentation remains unqualified')
    discount_evidence=None
    if _combined_parent:
        if refund:unavailable()
        from app.sales.split_collection_business_copy import validate_original
        discount_evidence=await validate_original(db,sale,items,proof)
    else:
        validate_financials(sale,items,refund=refund)
    movements=(await db.execute(select(InventoryMovement).where(InventoryMovement.company_id==company,InventoryMovement.reference==sale.receipt_number).order_by(InventoryMovement.id).limit(5001))).scalars().all()
    movement_values=validate_movements(sale,items,movements,refund=refund)
    source={'version':'committed-business-source-v1','sale':row_values(sale,SALE_FIELDS),'tax_inclusive':sale.tax_inclusive,'seller_address':sale.shop_address_snapshot,'items':[row_values(i,ITEM_FIELDS) for i in items],'command':{'request_id':str(key),'payload_hash':proof.payload_hash,'actor_type':proof.actor_type,'actor_id':str(proof.actor_id),'device_id':scalar(proof.device_id),'assignment_revision':proof.assignment_revision},'stock_movements':movement_values,'external_payment_confirmed':False,'fiscal_confirmation':'Not established by this business copy'}
    if discount_evidence is not None:source['discount_component_evidence']=discount_evidence
    return sale,items,source

async def financial_journals(db,sale,source,*,refund):
    if sale.payment_method=="split_collection_refund":
        from app.sales.split_collection_business_copy import extend
        return await extend(db,sale,source,refund=refund)
    from app.sales.split_receipts import snapshot as split_snapshot
    from app.sales.collection_receipts import snapshot as collection_snapshot
    split=await split_snapshot(db,sale);collection=await collection_snapshot(db,sale)
    notes=(await db.execute(select(CreditRefundAdjustment).where(CreditRefundAdjustment.company_id==sale.company_id,CreditRefundAdjustment.refund_sale_id==sale.id))).scalars().all() if refund else []
    source['split_allocations']=split;source['collection_allocations']=collection
    source['debt_reductions']=[row_values(r,('id','receivable_id','amount')) for r in notes]
    if len(notes)>1:unavailable()
    if not split and not collection:
        if sale.payment_method not in {'cash','credit','card','mobile'}:unavailable()
        if sale.payment_method=='credit':
            if refund and sum((number(r.amount) for r in notes),Decimal(0))!=-number(sale.total_amount):unavailable()
        else:
            for field in ['payment_amount_original','tendered_amount_original','change_amount_original','exchange_rate_snapshot']:number(getattr(sale,field))
            if not sale.payment_currency_code or number(sale.exchange_rate_snapshot)<=0:unavailable()
            if not refund and number(sale.tendered_amount_original)-number(sale.payment_amount_original)!=number(sale.change_amount_original):unavailable()
            source['native_precision']='Original display precision not separately retained; exact stored amounts shown without conversion or rounding'
    if refund:
        debt=sum((number(r.amount) for r in notes),Decimal(0))
        expected=Decimal(collection['debt_reduction_base']) if collection else sum((Decimal(r['applied_base']) for r in split['legs'] if r['kind']=='debt_reduction'),Decimal(0)) if split else -number(sale.total_amount) if sale.payment_method=='credit' else Decimal(0)
        if debt!=expected:unavailable()
        if not split and not collection and sale.payment_method!='credit' and (number(sale.payment_amount_original)>=0 or number(sale.tendered_amount_original)!=number(sale.payment_amount_original) or number(sale.change_amount_original)!=0):unavailable()
    if collection:
        receipt=(await db.execute(select(CollectionRefundResult).where(CollectionRefundResult.company_id==sale.company_id,CollectionRefundResult.sale_id==sale.id))).scalar_one_or_none()
        if not receipt or receipt.request_id!=sale.client_sale_id or hashlib.sha256(receipt.result_json.encode('utf8')).hexdigest()!=receipt.result_sha256:unavailable()
        try:saved=json.loads(receipt.result_json)
        except (ValueError,TypeError):unavailable()
        if saved.get('request_id')!=str(sale.client_sale_id) or saved.get('sale',{}).get('id')!=str(sale.id) or saved.get('sale',{}).get('collection_accounting')!=collection:unavailable()
        source['collection_response_proof']={'request_id':str(receipt.request_id),'result_sha256':receipt.result_sha256}
        allocations=(await db.execute(select(CreditCollectionRefund,CreditSettlement).join(CreditSettlement,CreditSettlement.id==CreditCollectionRefund.collection_id).where(CreditCollectionRefund.company_id==sale.company_id,CreditCollectionRefund.refund_sale_id==sale.id,CreditSettlement.company_id==sale.company_id).order_by(CreditCollectionRefund.collection_id))).all()
        if len(allocations)!=len(collection['legs']):unavailable()
        source['original_collection_commands']=[]
        for allocation,settlement in allocations:
            receivable=await db.get(CreditReceivable,allocation.receivable_id)
            if not receivable or receivable.company_id!=sale.company_id or receivable.sale_id!=sale.original_sale_id or settlement.receivable_id!=receivable.id or not SHA.fullmatch(settlement.command_hash or '') or allocation.collection_command_hash!=settlement.command_hash:unavailable()
            source['original_collection_commands'].append({'collection_id':str(settlement.id),'command_hash':settlement.command_hash,'receipt_number':settlement.receipt_number,'original_amount':str(settlement.original_amount),'amount_base':str(settlement.amount),'rate':str(settlement.exchange_rate_snapshot),'currency':settlement.payment_currency_code,'precision':settlement.payment_places_snapshot})
    return source

async def sale_presentation(db,company,source_id,purpose):
    refund=purpose=='customer_credit_note';sale,items,source=await committed_source(db,company,source_id,refund=refund)
    original=None
    if refund:
        parent,original_items,parent_source=await committed_source(db,company,sale.original_sale_id,refund=False,_combined_parent=sale.payment_method=="split_collection_refund")
        by_id={i.id:i for i in original_items}
        for item in items:
            parent_item=by_id.get(item.original_sale_item_id)
            if not parent_item or (parent_item.product_id,parent_item.variant_id)!=(item.product_id,item.variant_id) or number(item.quantity)>number(parent_item.quantity):unavailable()
        original=parent_source;source['original_sale']=original
    await financial_journals(db,sale,source,refund=refund)
    if refund:
        for note in source['debt_reductions']:
            from uuid import UUID
            receivable=await db.get(CreditReceivable,UUID(note['receivable_id']))
            if not receivable or receivable.company_id!=company or receivable.sale_id!=sale.original_sale_id:unavailable()
    else:
        receivables=(await db.execute(select(CreditReceivable).where(CreditReceivable.company_id==company,CreditReceivable.sale_id==sale.id))).scalars().all()
        credit=number(sale.total_amount) if sale.payment_method=='credit' else sum((Decimal(r['applied_base']) for r in (source['split_allocations'] or {}).get('legs',[]) if r['method']=='credit'),Decimal(0))
        if credit:
            if len(receivables)!=1 or number(receivables[0].original_amount)!=credit:unavailable()
        elif receivables:unavailable()
        source['original_receivable']={'id':str(receivables[0].id),'original_amount':str(receivables[0].original_amount),'currency_code':receivables[0].currency_code} if receivables else None
    reference=('CN-' if refund else 'BI-')+str(sale.id)
    totals={'Business copy reference':reference,'Original receipt':sale.receipt_number,'Currency':sale.base_currency_code,'Subtotal':str(sale.subtotal_amount),'Tax':str(sale.tax_amount),'Total':str(sale.total_amount),'Scope':'Original recorded accounting; no external money movement or fiscal confirmation'}
    totals.update({'Frozen seller':sale.shop_name_snapshot or 'Unavailable (not retained)','Frozen seller address':canonical(sale.shop_address_snapshot) if sale.shop_address_snapshot else 'Unavailable (not retained)','Frozen branch':sale.branch_name_snapshot or 'Unavailable (not retained)','Frozen customer':sale.customer_name_snapshot or 'Unavailable (not retained)','Frozen customer code':sale.customer_code_snapshot or 'Unavailable (not retained)','Fiscal status':'Not confirmed by this business copy'})
    if refund:totals.update({'Original sale':original['sale']['receipt_number'],'Original sale ID':str(sale.original_sale_id),'Original sale discount':original['sale']['discount_amount'],'Refund discount component':'Not separately retained; signed committed net/tax shown','Debt reduction':str(sum((Decimal(r['amount']) for r in source['debt_reductions']),Decimal(0)))})
    else:totals.update({'Original discount':str(sale.discount_amount),'Original sale-wide discount':str(sale.sale_discount_amount),'Original unpaid credit principal':str(credit)})
    if refund and sale.payment_method=='split_collection_refund':
        evidence=original.get('discount_component_evidence')
        if not evidence:unavailable()
        totals['Original sale discount']=evidence['discount_amount'] if evidence['discount_amount'] is not None else 'Not separately retained'
        totals['Original sale-wide discount']=evidence['sale_discount_amount'] if evidence['sale_discount_amount'] is not None else 'Not separately retained'
        totals['Original discount component evidence']=evidence['notice']
    payment=(source.get('split_collection_allocations') or source['collection_allocations'] or source['split_allocations'] or {}).get('rows',[])
    if not payment:payment=[['Recorded method',sale.payment_method],['Original base amount received',str(sale.amount_received)],['Original base change',str(sale.change_due)],['Original native applied amount',str(sale.payment_amount_original)],['Original native tendered amount',str(sale.tendered_amount_original)],['Original native change',str(sale.change_amount_original)],['Original native currency',str(sale.payment_currency_code)],['Frozen rate as recorded',str(sale.exchange_rate_snapshot)],['Native display precision',source.get('native_precision','Not separately retained')]]
    rows=[{'name':i.product_name+(' / '+i.variant_name_snapshot if i.variant_name_snapshot else '')+' [item '+str(i.id)+(' / original '+str(i.original_sale_item_id) if refund else '')+']','quantity':str(i.quantity)+' '+i.selling_unit,'amount':'Recorded line '+str(i.line_total)+'; tax '+str(i.tax_amount)+'; line discount '+(str(i.line_discount_amount) if i.line_discount_amount is not None else 'not separately retained')} for i in items]
    rows += [{'name':'Original stock movement '+r['id'],'quantity':r['quantity']+' stock base quantity (unit symbol not retained)','amount':r['movement_type']+'; original source '+r['reference']} for r in source['stock_movements']]
    snapshot={'title':'Customer credit note — business copy' if refund else 'Customer invoice — business copy','identity':reference,'source_id':str(sale.id),'notice':'COPY OF COMMITTED ACCOUNTING ONLY. Not fiscal/tax authority or provider confirmation. Rendering creates no sale, receivable, return, stock movement, cash transfer or payout. Original recorded source references govern.','rows':rows,'totals':totals,'payment_rows':payment,'business_source':source,'business_source_digest':digest(canonical(source))}
    return sale.branch_id,snapshot
