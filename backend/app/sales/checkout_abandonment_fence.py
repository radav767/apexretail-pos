"""Common new-writer fence. Legitimate committed replay must precede it."""
from fastapi import HTTPException
from app.models.checkout_abandonment import CheckoutAbandonment


async def require_not_abandoned(db, client_sale_id):
    if client_sale_id is not None and await db.get(CheckoutAbandonment, client_sale_id) is not None:
        raise HTTPException(409, detail={
            'code': 'original_checkout_permanently_abandoned',
            'message': 'Original transaction was permanently abandoned; retain its original evidence.',
        })
