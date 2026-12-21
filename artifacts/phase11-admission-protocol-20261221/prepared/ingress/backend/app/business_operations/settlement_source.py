"""Exact existing payment transform; facts are not admission authorization."""
from decimal import Decimal
from app.sales.schema import SaleItemCreate
from app.sales.commands import fingerprint
from app.sales.split_capture_proof import canonical, digest


def prepare_payment(row, items, data, customer_id):
    grouped = {}
    for item in items:
        identity = (item.product_id, item.variant_id, item.unit)
        grouped[identity] = grouped.get(identity, Decimal('0')) + item.quantity
    payment = data.payment.model_copy(update={
        'company_id': row.company_id, 'branch_id': row.branch_id, 'device_id': row.device_id,
        'client_sale_id': row.id, 'customer_id': customer_id,
        'items': [SaleItemCreate(product_id=p, variant_id=v, quantity=q, selling_unit=u)
                  for (p, v, u), q in grouped.items()]})
    if row.kind == 'quotation' and row.quotation_terms.get('version') == 2:
        from .saved_pricing import payment as quote_payment
        payment = quote_payment(row, payment)
    elif row.kind == 'quotation':
        payment = payment.model_copy(update={'discount_amount': Decimal('0'), 'sale_discount_amount': Decimal('0')})
    return payment


def source_facts(row, items, data, customer_id, actor):
    payment = prepare_payment(row, items, data, customer_id)
    command = payment.model_copy(deep=True)
    if actor.actor_type == 'employee':
        command.employee_id = actor.employee.id
    # Public source identity/digests only. Never persist this source projection
    # or its request; credentials stay excluded by existing native fingerprint.
    projection = {'order_id': str(row.id), 'version': row.version, 'kind': row.kind,
                  'request_fingerprint': fingerprint(data), 'native_fingerprint': fingerprint(command),
                  'customer_id': str(customer_id) if customer_id else None,
                  'quotation_terms': row.quotation_terms,
                  'positions': [{'id': str(i.id), 'product_id': str(i.product_id),
                     'variant_id': str(i.variant_id) if i.variant_id else None,
                     'unit': i.unit, 'quantity': str(i.quantity), 'sent_quantity': str(i.sent_quantity)} for i in items]}
    return {'kind': 'commerce-order', 'source_command_sha256': fingerprint(data),
            'source_id': row.id, 'version': row.version,
            'source_sha256': digest(canonical(projection)), 'native_fingerprint': fingerprint(command)}
