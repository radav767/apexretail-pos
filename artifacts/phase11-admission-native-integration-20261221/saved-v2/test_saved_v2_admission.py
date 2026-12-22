"""NEW saved-v2 quotation/admission integration; isolated explicit test mode only.
No production/profile activation, provider or printer acceptance is implied.
"""
import copy
import unittest
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from unittest.mock import patch, AsyncMock
from sqlalchemy import select, event, func
from app.core.config import get_settings
from app.models import (Product, CommerceOrder, Sale, SaleItem, SaleCommandReceipt,
                        InventoryMovement, CompanySubscription)
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.business_operations.service import BusinessService
from app.business_operations import saved_pricing
import test_native_admission as fixtures


class SavedV2AdmissionTests(unittest.IsolatedAsyncioTestCase):
    cleanup = fixtures.NativeAdmissionTests.cleanup
    request = fixtures.NativeAdmissionTests.request
    reviewed = fixtures.NativeAdmissionTests.reviewed
    stock = fixtures.NativeAdmissionTests.stock
    counts = fixtures.NativeAdmissionTests.counts
    open_shift = fixtures.NativeAdmissionTests.open_shift

    async def asyncSetUp(self):
        await fixtures.NativeAdmissionTests.asyncSetUp(self)
        settings = get_settings()
        self.assertEqual(settings.app_env, 'test', 'Synthetic runtime must already be isolated test mode')
        mode = patch('app.business_operations.saved_pricing.get_settings', return_value=settings.model_copy(update={'quotation_pricing_mode': 'test'}))
        mode.start()
        self.addCleanup(mode.stop)

    @property
    def owner_headers(self):
        return {'Authorization': 'Bearer '+self.owner_token}

    async def api(self, method, path, body=None, *, headers=None, status=200):
        kwargs = {'headers': headers or self.owner_headers}
        if body is not None:
            kwargs['json'] = body
        response = await self.client.request(method, '/api/operations'+path, **kwargs)
        self.assertEqual(response.status_code, status, response.text)
        return response

    async def accepted(self):
        sub = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        terms = dict(sub.commercial_terms or {})
        terms['features'] = {**terms.get('features', {}), 'wholesale': True}
        sub.commercial_terms = terms
        product = await self.db.get(Product, self.p)
        unit = product.unit
        await self.db.commit()
        await self.api('PUT', '/profile', {'profile': 'wholesale'})
        row = (await self.api('POST', '/orders', {'branch_id': str(self.b), 'device_id': self.input['device_id'],
            'request_id': str(uuid4()), 'kind': 'quotation'})).json()
        row = (await self.api('POST', f"/orders/{row['id']}/items", {'version': row['version'],
            'product_id': str(self.p), 'quantity': '1'})).json()
        proposed = {'version': row['version'], 'lines': [{'item_id': row['items'][0]['id'],
            'quantity': '1.25', 'unit': unit, 'discount': '.15'}], 'sale_discount': '.10'}
        review = (await self.api('POST', f"/orders/{row['id']}/pricing/review", proposed)).json()
        command = {**proposed, 'request_id': str(uuid4()), 'expected_total': review['total'],
                   'expected_display_total': review['display_total']}
        saved = (await self.api('POST', f"/orders/{row['id']}/quotation-pricing", command)).json()
        row = (await self.api('GET', f"/orders/{row['id']}")).json()
        for action in ('sent', 'accepted'):
            body = {'version': row['version'], 'request_id': str(uuid4()), 'action': action}
            if action == 'sent':
                body['valid_until'] = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
            row = (await self.api('POST', f"/orders/{row['id']}/quotation-transition", body)).json()
        self.assertEqual(row['quotation_terms']['version'], 2)
        self.assertEqual(await self.stock(), 100)
        payment = {'version': row['version'], 'charge_to_room': False, 'payment': {
            'company_id': str(self.c), 'branch_id': str(self.b), 'device_id': self.input['device_id'],
            'assignment_revision': None, 'payment_method': 'cash', 'amount_received': '20', 'items': []}}
        return row, payment, saved['quotation_pricing']

    async def snapshot(self, oid):
        await self.db.rollback()
        value = (await self.db.execute(select(*CommerceOrder.__table__.c).where(CommerceOrder.id == UUID(oid)))).mappings().one()
        await self.db.rollback()
        return dict(value)

    async def admit(self, row, payment):
        attempt = uuid4()
        headers = {**self.owner_headers, 'X-Apex-Checkout-Attempt': str(attempt)}
        response = await self.api('POST', f"/orders/{row['id']}/settle/admission", payment, headers=headers)
        return attempt, headers, response

    async def test_metadata_saved_v2_never_locks_reprices_or_clobbers_accepted_source(self):
        row, payment, _ = await self.accepted()
        original = copy.deepcopy(payment)
        before = await self.snapshot(row['id'])
        observed = []
        def inspect(conn, cursor, statement, parameters, context, executemany):
            sql = statement.lower()
            if 'commerce_orders' in sql or 'commerce_order_items' in sql:
                observed.append(sql)
                self.assertNotIn('for update', sql)
                self.assertNotIn('for share', sql)
        event.listen(self.engine.sync_engine, 'before_cursor_execute', inspect)
        try:
            with patch.object(BusinessService, 'order', new=AsyncMock(side_effect=AssertionError('No domain ORM order helper in metadata'))), patch.object(saved_pricing, 'compute', new=AsyncMock(side_effect=AssertionError('No current pricing compute in metadata'))), patch.object(saved_pricing, 'frozen', new=AsyncMock(side_effect=AssertionError('No mutable saved-pricing revalidation in metadata'))):
                attempt, _, _ = await self.admit(row, payment)
        finally:
            event.remove(self.engine.sync_engine, 'before_cursor_execute', inspect)
        self.assertTrue(observed)
        self.assertEqual(await self.snapshot(row['id']), before)
        self.assertEqual(payment, original)
        self.assertEqual(await self.stock(), 100)
        admitted = await self.db.get(CheckoutAdmissionV2, attempt)
        self.assertEqual(admitted.state, 'admitted')
        self.assertIsNone(await self.db.get(SaleCommandReceipt, UUID(row['id'])))

    async def test_actual_saved_v2_conversion_revalidates_frozen_plan_and_links_native_rounding(self):
        row, payment, plan = await self.accepted()
        attempt, headers, _ = await self.admit(row, payment)
        original_compute = saved_pricing.compute
        computations = []
        async def inspect_compute(*args, **kwargs):
            computations.append(True)
            return await original_compute(*args, **kwargs)
        with patch.object(saved_pricing, 'compute', inspect_compute):
            posted = await self.api('POST', f"/orders/{row['id']}/settle", payment, headers=headers)
        self.assertTrue(computations, 'Financial writer must retain full saved-plan revalidation')
        await self.db.rollback()
        oid, sid = UUID(row['id']), UUID(posted.json()['sale_id'])
        sale = await self.db.get(Sale, sid)
        native = await self.db.get(SaleCommandReceipt, oid)
        link = await self.db.get(CheckoutAttemptPosting, attempt)
        admitted = await self.db.get(CheckoutAdmissionV2, attempt)
        order = await self.db.get(CommerceOrder, oid)
        self.assertEqual((link.sale_id, native.sale_id, order.sale_id), (sid,)*3)
        self.assertEqual(link.native_fingerprint, admitted.native_fingerprint)
        self.assertEqual(native.payload_hash, admitted.native_fingerprint)
        self.assertEqual((sale.total_amount, sale.tax_amount, sale.discount_amount),
            tuple(Decimal(plan[k]) for k in ('total', 'tax', 'discount')))
        self.assertEqual((sale.base_currency_code, sale.payment_currency_code), (plan['currency'], plan['display_currency']))
        self.assertEqual(sale.payment_amount_original, Decimal(plan['display_total']))
        self.assertEqual(sale.exchange_rate_snapshot, Decimal(plan['exchange_rate_snapshot']))
        item = (await self.db.execute(select(SaleItem).where(SaleItem.sale_id == sid))).scalar_one()
        self.assertEqual(item.quantity, Decimal('1.25'))
        self.assertEqual(await self.stock(), Decimal('98.75'))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id == self.c))).scalar_one(), 1)

    async def test_catalog_change_after_admission_denies_conversion_preserving_original_attempt(self):
        row, payment, _ = await self.accepted()
        attempt, headers, _ = await self.admit(row, payment)
        before = await self.snapshot(row['id'])
        product = await self.db.get(Product, self.p)
        product.selling_price += Decimal('1')
        await self.db.commit()
        await self.api('POST', f"/orders/{row['id']}/settle", payment, headers=headers, status=409)
        await self.db.rollback()
        admitted = await self.db.get(CheckoutAdmissionV2, attempt, populate_existing=True)
        self.assertEqual(admitted.state, 'admitted')
        self.assertIsNone(await self.db.get(SaleCommandReceipt, UUID(row['id'])))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting, attempt))
        self.assertIsNone((await self.db.execute(select(Sale.id).where(Sale.company_id == self.c, Sale.client_sale_id == UUID(row['id'])))).scalar_one_or_none())
        self.assertEqual(await self.stock(), 100)
        self.assertEqual(await self.snapshot(row['id']), before)
