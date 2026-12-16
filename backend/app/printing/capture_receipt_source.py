"""Frozen captured-receipt payload only; caller owns all printing authority."""
from copy import deepcopy
import json
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import select
from app.models import SaleCommandReceipt
from app.models.split_capture import SplitCaptureOrigin
from app.sales.split_capture_saved_read import require_proof

SNAPSHOT_KEYS=frozenset('id receipt_number company_id device_id shop_id shop_name shop_address branch_id branch_name business_name pos_name pos_number receipt_header receipt_footer created_at shift_id cashier_name customer_name customer_code subtotal_amount discount_amount sale_discount_amount tax_name tax_rate tax_amount tax_inclusive total_amount amount_received change_due payment_method split_accounting base_currency_code payment_currency_code exchange_rate_id exchange_rate_snapshot payment_amount_original tendered_amount_original change_amount_original status items'.split())
ITEM_KEYS=frozenset('product_id variant_id product_name variant_name name quantity selling_unit unit_price line_total line_discount_amount tax_rate_snapshot tax_amount tax_exempt_snapshot price_level_name_snapshot'.split())

def original_snapshot(row,command,sale):
    """Validate immutable linkage, using original scope, never a current grant."""
    if row.outcome!='captured':raise HTTPException(409,'Original capture is not a committed receipt')
    context={'actor_type':row.actor_type,'actor_id':row.actor_id,'device_id':row.device_id,'assignment_revision':row.assignment_revision}
    require_proof(row,SimpleNamespace(wrapper_sha256=row.wrapper_sha256),context,command,sale)
    try:
        result=json.loads(row.result_json);receipt=result['capture_receipt'];snap=receipt['snapshot']
        if set(receipt)!={'contract_version','provider_confirmed','scope','snapshot'} or receipt['contract_version']!='capture-receipt-v1' or receipt['provider_confirmed'] is not False or receipt['scope']!='original captured sale; not current refund budget':raise ValueError()
        if set(snap)!=SNAPSHOT_KEYS or snap['status']!='completed' or snap['payment_method']!='split' or not isinstance(snap['items'],list) or not 1<=len(snap['items'])<=100:raise ValueError()
        if any(not isinstance(item,dict) or set(item)!=ITEM_KEYS for item in snap['items']):raise ValueError()
        saved=result['sale']
        if saved['employee_id']!=str(row.actor_id):raise ValueError()
        for key in ('id','company_id','device_id','branch_id','receipt_number','total_amount','subtotal_amount','tax_amount','discount_amount','sale_discount_amount','amount_received','change_due','payment_method','base_currency_code'):
            if snap[key]!=saved[key]:raise ValueError()
        split=snap['split_accounting']
        if set(split)!={'version','provider_confirmed','scope','original_sale_id','base_code','legs','rows'}:raise ValueError()
        if split['version']!='split-receipt-v2' or split['provider_confirmed'] is not False or split['scope']!='recorded accounting only' or split['original_sale_id'] is not None:raise ValueError()
        if {leg['id'] for leg in split['legs']}!={leg['id'] for leg in result['tenders']}:raise ValueError()
        tenders={leg['id']:leg for leg in result['tenders']}
        for leg in split['legs']:
            if set(leg)!={'id','kind','method','currency_code','currency_places','applied_base','applied_original','tendered_original','change_original','rate','currency_config_version'}:raise ValueError()
            tender=tenders[leg['id']]
            for key in ('method','currency_code','currency_places','applied_base','applied_original','currency_config_version'):
                if leg[key]!=tender[key]:raise ValueError()
            if leg['rate']!=tender['exchange_rate_snapshot'] or leg['kind']!=('unpaid_credit' if leg['method']=='credit' else 'cash_payment'):raise ValueError()
            for key in ('tendered_original','change_original'):
                if leg[key]!=(tender[key] if leg['method']=='cash' else None):raise ValueError()
        if not isinstance(split['rows'],list) or len(split['rows'])>102 or any(not isinstance(row,list) or len(row)!=2 or any(not isinstance(value,str) for value in row) for row in split['rows']):raise ValueError()
    except (KeyError,TypeError,ValueError):raise HTTPException(409,'Original frozen capture receipt requires review') from None
    return deepcopy(receipt)

async def captured_receipt_payload(db,sale,*,reprint):
    """None preserves legacy behavior; matching malformed origins never fallback.

    Call only after normal current printing authorization and cached-job lookup.
    This function performs no authorization, reservation, mutation or calculation.
    """
    if sale.payment_method!='split' or sale.original_sale_id is not None:return None
    row=(await db.execute(select(SplitCaptureOrigin).where(SplitCaptureOrigin.client_sale_id==sale.client_sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
    if row is None:return None
    command=(await db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.client_sale_id==row.client_sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
    receipt=original_snapshot(row,command,sale)
    return {**deepcopy(receipt['snapshot']),'capture_receipt':receipt,'title':'SALES RECEIPT','order_number':receipt['snapshot']['receipt_number'],'reprint':reprint,'is_duplicate':reprint}
