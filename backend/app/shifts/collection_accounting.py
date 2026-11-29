"""Original-collection cash journal only; unpaid debt notes never move drawer cash."""
from sqlalchemy import text

SQL = text("""
 SELECT COALESCE(sum(a.amount_base),0) cash_refund_base,
 COALESCE(sum(a.amount_original) FILTER (WHERE CAST(:code AS text) IS NULL OR a.payment_currency_code=:code),0) cash_refund_original
 FROM credit_collection_refunds a
 JOIN sales s ON s.id=a.refund_sale_id AND s.company_id=a.company_id
 JOIN cashier_shifts h ON h.id=s.shift_id AND h.company_id=s.company_id
 WHERE s.shift_id=:shift AND s.payment_method='collection_refund'
""")

async def activity(db, shift, code=None):
    return (await db.execute(SQL, {'shift': shift, 'code': code})).mappings().one()
