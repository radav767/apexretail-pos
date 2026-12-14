"""Original cost-free first-party snapshot, frozen inside the native transaction."""
from fastapi import HTTPException
from sqlalchemy import select
from app.models import Company,CompanySetting,Sale,SaleItem,SaleTender
from .split_receipts import snapshot as original_split_snapshot
from .split_capture_proof import canonical

CONTRACT='capture-receipt-v1'
SCOPE='original captured sale; not current refund budget'

def string(value):return None if value is None else str(value)
def address(value):
    allowed={'address_line_1','address_line_2','city','state_province','country','phone','tax_vat_number'}
    if value is None:return None
    if not isinstance(value,dict) or set(value)-allowed or any(not isinstance(v,(str,type(None))) for v in value.values()):raise HTTPException(409,'Original shop address evidence requires review')
    return dict(value)

async def freeze(db,sale):
    if sale.payment_method!='split' or sale.original_sale_id is not None or sale.status!='completed':raise HTTPException(409,'Original capture receipt requires its committed native source')
    await db.refresh(sale)
    company=await db.get(Company,sale.company_id)
    settings=(await db.execute(select(CompanySetting).where(CompanySetting.company_id==sale.company_id,CompanySetting.deleted.is_(False)).execution_options(populate_existing=True))).scalar_one_or_none()
    if company is None or settings is None or not company.name:raise HTTPException(409,'Original receipt display configuration is unavailable')
    items=(await db.execute(select(SaleItem).where(SaleItem.sale_id==sale.id).order_by(SaleItem.id).execution_options(populate_existing=True))).scalars().all()
    if not 1<=len(items)<=100 or any(row.tax_amount is None or row.tax_rate_snapshot is None or row.tax_exempt_snapshot is None for row in items) or sum(row.tax_amount for row in items)!=sale.tax_amount:raise HTTPException(409,'Original item tax evidence does not reconcile')
    # Refresh the existing native rows so Decimal strings retain saved precision;
    # the existing disclosure helper owns its original allocation formatting.
    tender_rows=(await db.execute(select(SaleTender).where(SaleTender.sale_id==sale.id,SaleTender.company_id==sale.company_id).order_by(SaleTender.id).execution_options(populate_existing=True))).scalars().all()
    if not 2<=len(tender_rows)<=20:raise HTTPException(409,'Original capture tender evidence is unavailable')
    split=await original_split_snapshot(db,sale)
    snapshot={
      'id':str(sale.id),'receipt_number':sale.receipt_number,'company_id':str(sale.company_id),'device_id':string(sale.device_id),'shop_id':string(sale.shop_id),'shop_name':sale.shop_name_snapshot,'shop_address':address(sale.shop_address_snapshot),'branch_id':string(sale.branch_id),'branch_name':sale.branch_name_snapshot,'business_name':company.name,'pos_name':sale.pos_name_snapshot,'pos_number':sale.pos_number_snapshot,'receipt_header':settings.receipt_header,'receipt_footer':sale.receipt_footer_snapshot,'created_at':sale.created_at.isoformat(),'shift_id':string(sale.shift_id),'cashier_name':sale.cashier_name,'customer_name':sale.customer_name_snapshot,'customer_code':sale.customer_code_snapshot,
      'subtotal_amount':string(sale.subtotal_amount),'discount_amount':string(sale.discount_amount),'sale_discount_amount':string(sale.sale_discount_amount),'tax_name':sale.tax_name,'tax_rate':string(sale.tax_rate),'tax_amount':string(sale.tax_amount),'tax_inclusive':sale.tax_inclusive,'total_amount':string(sale.total_amount),'amount_received':string(sale.amount_received),'change_due':string(sale.change_due),'payment_method':sale.payment_method,'split_accounting':split,'base_currency_code':sale.base_currency_code,'payment_currency_code':sale.payment_currency_code,'exchange_rate_id':string(sale.exchange_rate_id),'exchange_rate_snapshot':string(sale.exchange_rate_snapshot),'payment_amount_original':string(sale.payment_amount_original),'tendered_amount_original':string(sale.tendered_amount_original),'change_amount_original':string(sale.change_amount_original),'status':sale.status,
      'items':[{'product_id':str(row.product_id),'variant_id':string(row.variant_id),'product_name':row.product_name,'variant_name':row.variant_name_snapshot,'name':row.product_name+(f' ({row.variant_name_snapshot})' if row.variant_name_snapshot else ''),'quantity':string(row.quantity),'selling_unit':row.selling_unit,'unit_price':string(row.unit_price),'line_total':string(row.line_total),'line_discount_amount':string(row.line_discount_amount),'tax_rate_snapshot':string(row.tax_rate_snapshot),'tax_amount':string(row.tax_amount),'tax_exempt_snapshot':row.tax_exempt_snapshot,'price_level_name_snapshot':row.price_level_name_snapshot} for row in items]}
    result={'contract_version':CONTRACT,'provider_confirmed':False,'scope':SCOPE,'snapshot':snapshot}
    canonical(result) # Existing full-proof bound is also enforced by caller.
    return result
