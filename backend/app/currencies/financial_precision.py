"""Advisory availability for bounded new financial contracts, never ledger mutation."""
from app.currencies.repository import CurrencyRepository


async def financial_precision_profile(db, company_id):
    base = await CurrencyRepository(db).base(company_id)
    supported = base is not None and base.decimal_places == 2
    return {
        'contract_version': 'bounded-financial-precision-v1',
        'base_currency_code': base.code if base else None,
        'base_decimal_places': int(base.decimal_places) if base else None,
        'required_base_decimal_places': 2,
        'supported_foreign_decimal_places': [0, 1, 2, 3, 4],
        'supported': supported,
        'reason': None if supported else (
            'New saved-quotation pricing, split checkout, collected-credit refunds '
            'and versioned purchasing require a configured two-decimal base currency. '
            'Existing transactions and original request recovery remain retained; '
            'do not change the base currency to bypass this limit.'
        ),
    }
