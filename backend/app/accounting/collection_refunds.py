"""Original-collection refund allocation math, never posting or payout authority.

The future atomic adapter must load/lock immutable evidence and enforce current
actor/register/license/shift policy. A caller-supplied record is not that proof.
"""
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import re
from uuid import UUID
from fastapi import HTTPException
from .planning import amount, money, half_up


def reject(message):
    raise HTTPException(409, message)


def identity(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        reject('Original collection identity requires review')


def decimal_units(value, places):
    if isinstance(value, bool):
        reject('Original collection amount requires review')
    return amount(value, places)


def currency(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Z0-9]{1,8}', value):
        reject('Original collection currency requires review')
    return value


def _collection_refund_plan(*, company_id, receivable_id, base_currency_code,
                           original, collected, credited, outstanding,
                           refunded_total, requested, collections, payouts):
    """Debt first, then original cash collections by received_at and UUID.

    Source collections retain their positive inflow. Prior payouts have their
    own immutable identities/budgets; current rates/settings never enter math.
    Caller must reconcile refunded_total to original item/refund evidence too.
    """
    company, receivable = identity(company_id), identity(receivable_id)
    base_code = currency(base_currency_code)
    if not isinstance(collections, (list, tuple)) or len(collections) > 500 or not isinstance(payouts, (list, tuple)) or len(payouts) > 2000:
        reject('Original collection history exceeds the bounded review contract')
    orig, paid, credit, due, previous, target = [decimal_units(v, 2) for v in
        (original, collected, credited, outstanding, refunded_total, requested)]
    if orig <= 0 or target <= 0 or min(paid, credit, due, previous) < 0 or paid + credit + due != orig:
        reject('Original receivable projection differs from its collection/debt evidence')
    evidence = {}
    for row in collections:
        key = identity(row['id'])
        if key in evidence or identity(row['company_id']) != company or identity(row['receivable_id']) != receivable:
            reject('Original collection tenant/receivable or duplicate identity differs')
        if (row['base_places_snapshot'] != 2 or type(row['base_places_snapshot']) is not int
                or type(row['payment_places_snapshot']) is not int or not 0 <= row['payment_places_snapshot'] <= 4
                or not isinstance(row['command_hash'], str) or not re.fullmatch('[a-f0-9]{64}', row['command_hash'])):
            reject('Original collection lacks saved precision or complete command proof')
        at = row['received_at']
        if not isinstance(at, datetime) or at.tzinfo is None or at.utcoffset() is None:
            reject('Original collection ordering requires an aware received time')
        places = row['payment_places_snapshot']
        base = decimal_units(row['amount'], 2)
        native = decimal_units(row['original_amount'], places)
        tender = decimal_units(row['tendered_amount_original'], places)
        change = decimal_units(row['change_amount_original'], places)
        method = row['payment_method']
        code = currency(row['payment_currency_code'])
        rate = row['exchange_rate_snapshot']
        if (not isinstance(rate, Decimal) or not rate.is_finite() or not Decimal(0) < rate <= Decimal('10000000000')
                or rate.as_tuple().exponent < -10 or len(rate.as_tuple().digits) > 20
                or currency(row['base_currency_code']) != base_code or method not in {'cash', 'card', 'mobile'}
                or base <= 0 or native <= 0 or change < 0 or tender - change != native
                or method != 'cash' and change != 0):
            reject('Original collection applied amount, change, method or frozen rate differs')
        # Historical partial collections quote original -> base; settle_full
        # quotes base -> original. Accept their actual rounding contract only.
        quoted_base = half_up(Fraction(native, 10 ** places) / Fraction(rate) * 100)
        quoted_original = half_up(Fraction(base, 100) * Fraction(rate) * 10 ** places)
        if base != quoted_base and native != quoted_original:
            reject('Original collection amount and frozen rate have no valid rounding provenance')
        evidence[key] = {'row': row, 'base': base, 'native': native, 'places': places, 'code': code,
                         'used_base': 0, 'used_native': 0, 'at': at, 'rate': rate, 'method': method}
    if sum(row['base'] for row in evidence.values()) != paid:
        reject('Original collection ledger does not equal settled debt')
    identities = set()
    for allocation in payouts:
        key = identity(allocation['id'])
        collection = identity(allocation['collection_id'])
        if (key in identities or collection not in evidence or identity(allocation['company_id']) != company
                or identity(allocation['receivable_id']) != receivable):
            reject('Original payout identity, tenant or collection provenance differs')
        identities.add(key)
        saved = evidence[collection]
        if (allocation['payment_currency_code'] != saved['code']
                or allocation['payment_places_snapshot'] != saved['places']
                or type(allocation['payment_places_snapshot']) is not int
                or not isinstance(allocation['exchange_rate_snapshot'], Decimal)
                or allocation['exchange_rate_snapshot'] != saved['rate']):
            reject('Prior payout changed original collection currency, rate or precision')
        used = decimal_units(allocation['amount_base'], 2)
        native = decimal_units(allocation['amount_original'], saved['places'])
        if used <= 0 or native <= 0:
            reject('Prior payout is not a positive original-currency allocation')
        saved['used_base'] += used
        saved['used_native'] += native
    for row in evidence.values():
        if (row['used_base'] > row['base'] or row['used_native'] > row['native']
                or row['used_native'] != half_up(Fraction(row['native'] * row['used_base'], row['base']))):
            reject('Prior cumulative original-currency payout differs from the frozen collection budget')
    if previous != credit + sum(row['used_base'] for row in evidence.values()) or previous + target > orig:
        reject('Prior refunds, debt credits and collection payouts do not conserve original credit')
    debt = min(target, due)
    remaining = target - debt
    allocations = []
    for key, row in sorted(evidence.items(), key=lambda item: (item[1]['at'], item[0])):
        if not remaining:
            break
        if row['method'] != 'cash':
            # No alternative-method cash payout or fabricated provider refund.
            continue
        take = min(remaining, row['base'] - row['used_base'])
        if not take:
            continue
        cumulative = half_up(Fraction(row['native'] * (row['used_base'] + take), row['base']))
        original_take = cumulative - row['used_native']
        if original_take <= 0 or original_take > row['native'] - row['used_native']:
            reject('Payout is below the original currency minor unit; reviewed allocation is required')
        converted = half_up(Fraction(original_take, 10 ** row['places']) / Fraction(row['rate']) * 100)
        allocations.append({'collection_id': key, 'method': 'cash', 'base_currency_code': base_code,
            'payment_currency_code': row['code'], 'payment_places_snapshot': row['places'],
            'exchange_rate_snapshot': format(row['rate'], 'f'), 'amount_base': money(take, 2),
            'amount_original': money(original_take, row['places']),
            'allocation_variance_base': money(take - converted, 2), 'provider_confirmed': False})
        remaining -= take
    if remaining:
        reject('Refund exceeds eligible original cash collections; provider/alternative-method review is required')
    return {'contract_version': 'collection-refund-plan-v1', 'review_only': True, 'posting_enabled': False,
            'provider_invoked': False, 'requested_base': money(target, 2),
            'debt_reduction_base': money(debt, 2), 'cash_payout_base': money(target - debt, 2),
            'remaining_debt_base': money(due - debt, 2), 'allocations': allocations}


def collection_refund_plan(**evidence):
    try:
        return _collection_refund_plan(**evidence)
    except (KeyError, TypeError, AttributeError, ArithmeticError):
        reject('Incomplete or invalid original collection/refund evidence requires review')
