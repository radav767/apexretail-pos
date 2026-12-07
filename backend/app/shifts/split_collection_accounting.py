"""Recorded new cash refund outflows; no sale/collection duplication or provider claim."""
from sqlalchemy import text
SQL=text('''SELECT
 CASE WHEN CAST(:code AS text) IS NULL THEN NULL ELSE COALESCE(sum(a.amount_original) FILTER(WHERE a.payment_currency_code=:code),0) END cash_refund_original,
 COALESCE(sum(a.amount_base),0) cash_refund_base,
 COALESCE(sum(a.amount_base) FILTER(WHERE a.source_kind='tender'),0) original_cash_refund_base,
 COALESCE(sum(a.amount_base) FILTER(WHERE a.source_kind='collection'),0) collected_cash_refund_base
 FROM split_collection_allocations a JOIN split_collection_refunds h ON h.refund_sale_id=a.refund_sale_id AND h.company_id=a.company_id
 JOIN sales s ON s.id=h.refund_sale_id AND s.company_id=h.company_id
 WHERE s.shift_id=:shift AND s.payment_method='split_collection_refund' ''')
async def activity(db,shift,code=None):return (await db.execute(SQL,{'shift':shift,'code':code})).mappings().one()
