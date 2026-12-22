"""Historical proof materialization; never a source for admitting NEW writers.

No mode/current catalog/price/rate/configuration re-evaluation is permitted.
Missing historical source material denies rather than reconstructing new intent.
"""
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from app.models import CommerceOrder, CommerceOrderItem, GuestAccount, CashierShift
from app.sales.commands import fingerprint
from app.sales.schema import SaleItemCreate
from app.sales.split_capture_proof import canonical, digest
from app.sales.checkout_admission_registry import OrderRequest, OfflineRequest, current_authority
from app.sales.offline_source import queue_payload_sha256


def denied(message):
    raise HTTPException(409, message)


def _order_native(row, items, data, customer):
    # Exact existing pure transform, with its NEW-write mode gate intentionally
    # absent. Saved immutable digest comparison below is the only acceptance.
    grouped = {}
    for item in items:
        key = (item.product_id, item.variant_id, item.unit)
        grouped[key] = grouped.get(key, Decimal(0)) + item.quantity
    native = data.payment.model_copy(update={
        'company_id': row.company_id, 'branch_id': row.branch_id, 'device_id': row.device_id,
        'client_sale_id': row.id, 'customer_id': customer,
        'items': [SaleItemCreate(product_id=p, variant_id=v, quantity=q, selling_unit=u)
                  for (p, v, u), q in grouped.items()]})
    terms = row.quotation_terms
    if row.kind == 'quotation' and terms.get('version') == 2:
        cash = native.payment_method == 'cash'
        native = native.model_copy(update={
            'items': [SaleItemCreate(product_id=r['product_id'], variant_id=r['variant_id'],
                quantity=r['base_quantity'], selling_unit=r['base_unit'], unit_price=r['price'],
                line_total=r['net'], line_discount_amount=r['line_discount']) for r in terms['items']],
            'discount_amount': Decimal(terms['discount']), 'sale_discount_amount': Decimal(terms['sale_discount']),
            'payment_currency_code': terms['display_currency'] if cash else terms['currency'],
            'exchange_rate_id': UUID(terms['exchange_rate_id']) if terms['exchange_rate_id'] and cash else None,
            'exchange_rate_snapshot': Decimal(terms['exchange_rate_snapshot']) if cash else Decimal(1),
            'currency_config_version': terms['currency_config_version']})
    elif row.kind == 'quotation':
        native = native.model_copy(update={'discount_amount': Decimal(0), 'sale_discount_amount': Decimal(0)})
    return native


async def prepare_terminal_native(db, actor, attempt, original_request):
    """Return exact historical native proof or deny; never use for a new sale."""
    if type(original_request) is OrderRequest:
        req = original_request
        if req.service.db is not db or req.service.actor is not actor or req.order_id != attempt.source_id:
            denied('Original order context differs')
        if fingerprint(req.data) != attempt.declared_financial_sha256 or req.data.version != attempt.source_version:
            denied('Original retained settlement request differs')
        values = (await db.execute(select(*CommerceOrder.__table__.c).where(
            CommerceOrder.id == attempt.source_id, CommerceOrder.company_id == attempt.company_id))).mappings().one_or_none()
        if values is None:
            denied('Original source is unavailable; retain original request')
        row = SimpleNamespace(**dict(values))
        # Normalize only version for hashing the original immutable source, not
        # the ORM object or financial journal. Actual committed checks are separate.
        row.version = attempt.source_version
        items = [SimpleNamespace(**dict(v)) for v in (await db.execute(
            select(*CommerceOrderItem.__table__.c).where(CommerceOrderItem.order_id == row.id)
            .order_by(CommerceOrderItem.id))).mappings().all() if v['quantity'] > 0]
        customer = row.customer_id
        if req.data.charge_to_room:
            customer = (await db.execute(select(GuestAccount.customer_id).where(
                GuestAccount.id == row.guest_id, GuestAccount.company_id == row.company_id,
                GuestAccount.branch_id == row.branch_id))).scalar_one_or_none()
            if customer is None:
                denied('Original guest customer source unavailable')
        native = _order_native(row, items, req.data, customer)
        if actor.actor_type == 'employee':
            native = native.model_copy(update={'employee_id': actor.employee.id})
        projection = {'order_id': str(row.id), 'version': row.version, 'kind': row.kind,
            'request_fingerprint': fingerprint(req.data), 'native_fingerprint': fingerprint(native),
            'customer_id': str(customer) if customer else None, 'quotation_terms': row.quotation_terms,
            'positions': [{'id': str(i.id), 'product_id': str(i.product_id),
                'variant_id': str(i.variant_id) if i.variant_id else None, 'unit': i.unit,
                'quantity': str(i.quantity), 'sent_quantity': str(i.sent_quantity)} for i in items]}
        if digest(canonical(projection)) != attempt.source_sha256:
            denied('Historical source changed; original native recovery evidence required')
    elif type(original_request) is OfflineRequest:
        req = original_request
        sale = req.sale
        if fingerprint(sale) != attempt.original_queue_sha256 or queue_payload_sha256(sale) != attempt.original_queue_payload_sha256:
            denied('Original retained queue differs')
        if req.manager_service:
            normalized = req.resolution.model_copy(update={'idempotency_key': req.resolution.idempotency_key.strip()})
            if req.manager_service.repo.db is not db or fingerprint(normalized) != attempt.declared_financial_sha256 or queue_payload_sha256(req.resolution.sale) != queue_payload_sha256(sale):
                denied('Original manager command differs')
            shift = await _signed_shift(db, sale, attempt)
            native = sale.model_copy(update={'branch_id': shift.branch_id, 'device_id': shift.device_id,
                'employee_id': shift.employee_id, 'device_key': None, 'assignment_revision': None})
        else:
            if sale.offline_shift_token:
                await _signed_shift(db, sale, attempt)
            native = sale.model_copy(deep=True)
        if actor.actor_type == 'employee':
            native = native.model_copy(update={'employee_id': actor.employee.id})
    else:
        denied('Fixed original domain request required')
    if fingerprint(native) != attempt.native_fingerprint or native.client_sale_id != attempt.client_sale_id:
        denied('Original native financial projection differs')
    await current_authority(db, actor, native)
    return native


async def _signed_shift(db, sale, attempt):
    from app.auth.security import decode_offline_shift_token
    try:
        claims = decode_offline_shift_token(sale.offline_shift_token, verify_expiration=False)
        key = UUID(str(claims.get('shift_id')))
    except Exception as exc:
        raise HTTPException(409, 'Original signed queue evidence required') from exc
    values = (await db.execute(select(*CashierShift.__table__.c).where(
        CashierShift.id == key, CashierShift.company_id == attempt.company_id))).mappings().one_or_none()
    shift = SimpleNamespace(**dict(values)) if values else None
    if not shift or shift.id != attempt.source_id or sale.company_id != shift.company_id or (sale.shift_id is not None and sale.shift_id != shift.id):
        denied('Original signed shift differs')
    for name in ('company_id', 'branch_id', 'device_id', 'employee_id'):
        if str(claims.get(name)) != str(getattr(shift, name)):
            denied('Signed original shift identity differs')
        supplied = getattr(sale, name)
        if supplied is not None and supplied != getattr(shift, name):
            denied('Retained original shift attribution differs')
    if sale.client_created_at is None or sale.client_created_at < shift.opened_at or (shift.closed_at is not None and sale.client_created_at > shift.closed_at):
        denied('Original queue time outside signed shift interval')
    return shift


async def validate_offline_auto_no_effect(db, actor, attempt, original_request):
    # Core must hold the exact UUID mutex and probe committed/native/return/
    # cancellation evidence BEFORE calling. This helper never asserts no sale.
    if type(original_request) is not OfflineRequest or original_request.manager_service is not None or attempt.purpose != 'offline-auto':
        denied('Original automatic queue request required')
    sale = original_request.sale
    if fingerprint(sale) != attempt.declared_financial_sha256:
        denied('Original automatic queue request digest differs')
    native = await prepare_terminal_native(db, actor, attempt, original_request)
    if sale.offline_shift_token:
        shift = await _signed_shift(db, sale, attempt)
        if shift.status not in {'open', 'closed'}:
            denied('Original shift requires explicit source review')
        current = {'source': 'verified-original-offline-shift', 'shift_id': str(shift.id),
            'status': shift.status, 'closed_at': shift.closed_at.isoformat() if shift.closed_at else None,
            'queue_sha256': attempt.original_queue_sha256,
            'queue_payload_sha256': attempt.original_queue_payload_sha256}
    else:
        from app.models import CompanySetting
        if sale.client_created_at is None or sale.shift_id is not None or attempt.source_id != sale.client_sale_id:
            denied('Original unsigned queue shape requires review')
        values = (await db.execute(select(*CompanySetting.__table__.c).where(
            CompanySetting.company_id == sale.company_id, CompanySetting.deleted.is_(False)))).mappings().one_or_none()
        settings = SimpleNamespace(**dict(values)) if values else None
        cutoff = settings.shift_required_from if settings else None
        if settings and settings.shift_enforcement_enabled and (cutoff is None or sale.client_created_at >= cutoff):
            denied('Unsigned queue outside verified original server cutoff')
        # Only the same explicitly admitted unverified cutoff policy qualifies.
        # Never label unsigned client time as a verified lease/capture timestamp.
        current = {'kind': 'legacy-unsigned-under-server-cutoff',
            'shift_required_from': cutoff.isoformat() if cutoff else None,
            'enforcement': bool(settings and settings.shift_enforcement_enabled),
            'capture_time_evidence': 'client-declared; not verified capture time',
            'native_fingerprint': fingerprint(native)}
        if digest(canonical(current)) != attempt.source_sha256:
            denied('Original unsigned cutoff evidence changed; retain request for review')
    return {'source_id': str(attempt.source_id), 'source_kind': 'offline-auto',
        'original_source_sha256': attempt.source_sha256,
        'current_source_sha256': digest(canonical(current)), 'current_source_version': attempt.source_version}
