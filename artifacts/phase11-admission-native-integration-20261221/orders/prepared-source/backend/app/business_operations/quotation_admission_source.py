"""Unlocked immutable quotation snapshot checks for short admission only.

Financial settlement MUST retain its original full require_conversion check
under the existing lineage/order locks; this helper never authorizes posting.
"""
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models import CommerceOrder
from .quotations import state


async def require_accepted_snapshot(db, row, payment, *, final=False, own_sale_id=None):
    if not row.quotation_terms or row.quotation_status != 'accepted':
        raise HTTPException(409, 'Only accepted quotations with frozen terms may convert')
    # Match the existing state()/require_conversion expiry boundary for admission.
    # The financial writer itself repeats the full check before create_sale.
    if not final and state(row) != 'accepted':
        raise HTTPException(409, 'Only accepted, unexpired quotations with frozen terms may convert')
    if any(Decimal(getattr(payment, key, None) or 0) for key in ('discount_amount', 'sale_discount_amount')):
        raise HTTPException(409, 'Quotation discount terms are frozen')
    root = row.quotation_root_id or row.id
    lineage = (CommerceOrder.company_id == row.company_id,
               func.coalesce(CommerceOrder.quotation_root_id, CommerceOrder.id) == root)
    if (await db.execute(select(CommerceOrder.id).where(*lineage,
        CommerceOrder.quotation_revision > row.quotation_revision,
        CommerceOrder.quotation_terms.is_not(None)).limit(1))).first():
        raise HTTPException(409, 'A later sent revision supersedes these terms; retain the original and review the latest quotation')
    converted = (await db.execute(select(CommerceOrder.id, CommerceOrder.sale_id).where(
        *lineage, CommerceOrder.sale_id.is_not(None)))).all()
    for value in converted:
        # Only the actual own settled journal may be ignored in final source
        # validation. Never ignore another revision or an arbitrary existing sale.
        if not final or value.id != row.id or own_sale_id is None or value.sale_id != own_sale_id:
            raise HTTPException(409, 'This quotation lineage already owns a converted sale')
