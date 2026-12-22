"""Prepared pure projection parity; no database or integration acceptance."""
import unittest
from types import SimpleNamespace as N
from unittest.mock import patch
from uuid import uuid4
from decimal import Decimal
from app.sales.schema import SaleCreate
from app.sales.checkout_terminal_ingress import _order_native
from app.business_operations.settlement_source import prepare_payment

class TerminalProjectionTests(unittest.TestCase):
    def inputs(self):
        row = N(id=uuid4(), company_id=uuid4(), branch_id=uuid4(), device_id=uuid4(),
            kind='restaurant', quotation_terms={})
        product = uuid4()
        items = [N(product_id=product, variant_id=None, unit='each', quantity=Decimal('1.25')),
                 N(product_id=product, variant_id=None, unit='each', quantity=Decimal('2.00'))]
        data = N(payment=SaleCreate(company_id=row.company_id, items=[], amount_received=Decimal('20')))
        return row, items, data

    def test_ordinary_grouped_transform_equals_existing_and_preserves_original(self):
        row, items, data = self.inputs()
        original = data.payment.model_dump_json()
        self.assertEqual(_order_native(row, items, data, None), prepare_payment(row, items, data, None))
        self.assertEqual(data.payment.model_dump_json(), original)
        self.assertIsNone(data.payment.assignment_revision)

    def test_old_quote_discount_transform_matches_original(self):
        row, items, data = self.inputs()
        row.kind = 'quotation'
        self.assertEqual(_order_native(row, items, data, None), prepare_payment(row, items, data, None))

    def test_saved_quote_uses_frozen_terms_without_calling_current_mode(self):
        row, items, data = self.inputs()
        row.kind = 'quotation'
        row.quotation_terms = {'version': 2, 'items': [{'product_id': str(items[0].product_id),
            'variant_id': None, 'base_quantity': '3.25', 'base_unit': 'each', 'price': '5', 'net': '15.25', 'line_discount': '1'}],
            'discount': '1', 'sale_discount': '0', 'display_currency': 'USD', 'currency': 'USD',
            'exchange_rate_id': None, 'exchange_rate_snapshot': '1', 'currency_config_version': 2,
            'display_places': 2}
        # Compare established pure transformation while explicitly bypassing
        # ONLY its availability lookup in this test; no posting is performed.
        with patch('app.business_operations.saved_pricing.mode'):
            expected = prepare_payment(row, items, data, None)
        with patch('app.business_operations.saved_pricing.mode', side_effect=AssertionError('No current mode during historical projection')):
            self.assertEqual(_order_native(row, items, data, None), expected)
