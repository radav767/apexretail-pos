"""NEW actual order/quotation admission API acceptance; synthetic configuration only.

No worker/provider/printer is started. Mandatory admission provider comes from
root's inspected native fixture; this suite does not authorize release posting.
"""
import copy
import unittest
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models import (CommerceOrder, Sale, SaleCommandReceipt, InventoryMovement,
                        CompanySubscription, Device, PrinterStation, PrinterRoute)
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.business_operations.service import BusinessService
import test_native_admission as fixtures


class OrderAdmissionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.NativeAdmissionTests.asyncSetUp
    cleanup = fixtures.NativeAdmissionTests.cleanup
    request = fixtures.NativeAdmissionTests.request
    reviewed = fixtures.NativeAdmissionTests.reviewed
    stock = fixtures.NativeAdmissionTests.stock
    counts = fixtures.NativeAdmissionTests.counts
    open_shift = fixtures.NativeAdmissionTests.open_shift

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

    async def order(self, quotation=False):
        # Explicit synthetic commercial feature entitlement, not a production
        # subscription change, provider success or hardware acceptance.
        sub = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        terms = dict(sub.commercial_terms or {})
        terms['features'] = {**terms.get('features', {}), 'restaurant': True,
                             'kitchen_printing': True, 'wholesale': True}
        sub.commercial_terms = terms
        device = await self.db.get(Device, UUID(self.input['device_id']))
        if not quotation:
            station = PrinterStation(company_id=self.c, shop_id=device.shop_id, branch_id=self.b,
                device_id=device.id, name='Synthetic no-worker kitchen', purpose='kitchen',
                transport='system', address='', paper_width='80mm', auto_print=False, active=True)
            self.db.add(station)
            await self.db.flush()
            self.db.add(PrinterRoute(station_id=station.id, target_type='product', target_id=self.p))
        await self.db.commit()
        await self.api('PUT', '/profile', {'profile': 'wholesale' if quotation else 'restaurant'})
        row = (await self.api('POST', '/orders', {'branch_id': str(self.b),
            'device_id': self.input['device_id'], 'request_id': str(uuid4()),
            'kind': 'quotation' if quotation else 'restaurant'})).json()
        row = (await self.api('POST', f"/orders/{row['id']}/items", {
            'version': row['version'], 'product_id': str(self.p), 'quantity': '1'})).json()
        if quotation:
            for action in ('sent', 'accepted'):
                body = {'version': row['version'], 'request_id': str(uuid4()), 'action': action}
                if action == 'sent':
                    body['valid_until'] = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
                row = (await self.api('POST', f"/orders/{row['id']}/quotation-transition", body)).json()
            self.assertEqual(row['quotation_terms']['version'], 1)
        else:
            sent = (await self.api('POST', f"/orders/{row['id']}/send", {'version': row['version']})).json()
            row = sent['order']
        return row

    def settlement(self, row):
        return {'version': row['version'], 'payment': {'company_id': str(self.c),
            'branch_id': str(self.b), 'device_id': self.input['device_id'],
            'assignment_revision': None, 'payment_method': 'cash', 'amount_received': '20',
            'items': [{'product_id': str(self.p), 'quantity': '1'}]}, 'charge_to_room': False}

    async def admit(self, row, body, attempt=None, *, headers=None, status=200):
        attempt = attempt or uuid4()
        headers = {**(headers or self.owner_headers), 'X-Apex-Checkout-Attempt': str(attempt)}
        response = await self.api('POST', f"/orders/{row['id']}/settle/admission", body,
                                  headers=headers, status=status)
        return attempt, headers, response

    async def assert_committed(self, row, attempt, response):
        await self.db.rollback()
        oid, aid = UUID(row['id']), UUID(str(attempt))
        order = await self.db.get(CommerceOrder, oid, populate_existing=True)
        proof = await self.db.get(SaleCommandReceipt, oid, populate_existing=True)
        admitted = await self.db.get(CheckoutAdmissionV2, aid, populate_existing=True)
        link = await self.db.get(CheckoutAttemptPosting, aid, populate_existing=True)
        self.assertIsNotNone(proof)
        self.assertIsNotNone(link)
        self.assertEqual(order.status, 'settled')
        self.assertEqual(order.version, row['version']+1)
        self.assertEqual((order.sale_id, proof.sale_id, link.sale_id), (UUID(response.json()['sale_id']),)*3)
        self.assertEqual((admitted.client_sale_id, link.client_sale_id, proof.client_sale_id), (oid, oid, oid))
        self.assertIsNone(admitted.assignment_revision)
        self.assertEqual(admitted.command_assignment_revision, 1)
        self.assertEqual(proof.assignment_revision, 1)
        self.assertEqual((proof.payload_hash, link.native_fingerprint), (admitted.native_fingerprint,)*2)
        self.assertEqual(await self.stock(), 99)
        count = (await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id == self.c))).scalar_one()
        self.assertEqual(count, 1)

    async def test_owner_restaurant_admission_effective_revision_and_exact_expired_replay(self):
        row = await self.order()
        body = self.settlement(row)
        original = copy.deepcopy(body)
        attempt, headers, _ = await self.admit(row, body)
        await self.api('POST', f"/orders/{row['id']}/settle", body, status=409)
        self.assertEqual(await self.stock(), 100)
        posted = await self.api('POST', f"/orders/{row['id']}/settle", body, headers=headers)
        await self.assert_committed(row, attempt, posted)
        sub = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        sub.status = 'expired'
        await self.db.commit()
        for retry_headers in (self.owner_headers, {**self.owner_headers, 'X-Apex-Checkout-Attempt': 'malformed-original-replay'}):
            replay = await self.api('POST', f"/orders/{row['id']}/settle", body, headers=retry_headers)
            self.assertEqual(replay.json()['sale_id'], posted.json()['sale_id'])
        self.assertEqual(body, original)
        await self.assert_committed(row, attempt, posted)

    async def test_owner_accepted_v1_quotation_owns_one_native_and_stock_effect(self):
        row = await self.order(quotation=True)
        body = self.settlement(row)
        attempt, headers, _ = await self.admit(row, body)
        posted = await self.api('POST', f"/orders/{row['id']}/settle", body, headers=headers)
        await self.assert_committed(row, attempt, posted)

    async def test_outer_order_failure_rolls_back_native_link_and_stock_then_original_retry(self):
        row = await self.order()
        body = self.settlement(row)
        attempt, headers, _ = await self.admit(row, body)
        original = BusinessService.audit
        def fail_after_native(service, action, **kwargs):
            if action == 'order_settled':
                raise HTTPException(409, 'Synthetic outer order rollback boundary')
            return original(service, action, **kwargs)
        with patch.object(BusinessService, 'audit', fail_after_native):
            await self.api('POST', f"/orders/{row['id']}/settle", body, headers=headers, status=409)
        await self.db.rollback()
        order = await self.db.get(CommerceOrder, UUID(row['id']), populate_existing=True)
        self.assertEqual((order.status, order.version, order.sale_id), ('open', row['version'], None))
        self.assertIsNone(await self.db.get(SaleCommandReceipt, order.id))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting, attempt))
        self.assertIsNone((await self.db.execute(select(Sale.id).where(Sale.company_id == self.c, Sale.client_sale_id == order.id))).scalar_one_or_none())
        self.assertEqual(await self.stock(), 100)
        await self.db.rollback()
        posted = await self.api('POST', f"/orders/{row['id']}/settle", body, headers=headers)
        await self.assert_committed(row, attempt, posted)

    async def test_sales_only_cashier_cannot_reserve_order_admission(self):
        row = await self.order()
        body = self.settlement(row)
        attempt, _, _ = await self.admit(row, body, headers=self.cashier_headers, status=403)
        await self.db.rollback()
        self.assertIsNone(await self.db.get(CheckoutAdmissionV2, attempt))
        self.assertIsNone(await self.db.get(SaleCommandReceipt, UUID(row['id'])))
        self.assertEqual(await self.stock(), 100)
