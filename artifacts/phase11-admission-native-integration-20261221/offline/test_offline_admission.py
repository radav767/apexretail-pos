"""NEW real signed offline/manager API cases in the mandatory synthetic fixture.
No providers, printer workers or external money movements are invoked.
"""
import copy
import json
import unittest
from datetime import datetime, timezone
from uuid import UUID, uuid4
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select, func, text
from app.models import (Sale, SaleCommandReceipt, InventoryMovement, OfflineSaleResolution,
                        ShiftCommandReceipt, CompanySubscription)
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.sales.schema import SaleCreate
from app.sales.commands import fingerprint
from app.sales.offline_source import queue_payload_sha256
import test_native_admission as fixtures


class OfflineAdmissionTests(unittest.IsolatedAsyncioTestCase):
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

    async def queued(self, *, close=False):
        current = await self.client.get('/api/shifts/current', headers=self.cashier_headers)
        self.assertEqual(current.status_code, 200, current.text)
        shift = current.json()
        self.assertIsNotNone(shift)
        body = {'company_id': str(self.c), 'branch_id': str(self.b),
            'device_id': self.input['device_id'], 'employee_id': str(self.e),
            'assignment_revision': None, 'client_sale_id': str(uuid4()),
            'client_created_at': datetime.now(timezone.utc).isoformat(),
            'shift_id': shift['id'], 'offline_shift_token': shift['offline_shift_token'],
            'payment_method': 'cash', 'amount_received': '20',
            'items': [{'product_id': str(self.p), 'quantity': '1'}]}
        if close:
            result = await self.client.post('/api/shifts/'+shift['id']+'/close',
                headers=self.cashier_headers, json={'counted_balances': [{'currency_code': 'USD', 'amount': '20'}],
                    'idempotency_key': str(uuid4()), 'confirmed': True})
            self.assertEqual(result.status_code, 200, result.text)
        return body, shift

    async def closed_snapshot(self, shift_id):
        await self.db.rollback()
        row = (await self.db.execute(text('SELECT to_jsonb(s) FROM cashier_shifts s WHERE id=:id'), {'id': UUID(shift_id)})).scalar_one()
        currencies = (await self.db.execute(text('SELECT to_jsonb(s) FROM cashier_shift_currency_snapshots s WHERE shift_id=:id ORDER BY currency_code'), {'id': UUID(shift_id)})).scalars().all()
        await self.db.rollback()
        return row, currencies

    def resolution(self, sale):
        return {'action': 'post_to_original_shift', 'reason': 'Synthetic reviewed original signed queue',
                'idempotency_key': str(uuid4()), 'sale': copy.deepcopy(sale)}

    async def admit_manager(self, command, *, headers=None, status=200):
        attempt = uuid4()
        headers = {**(headers or self.owner_headers), 'X-Apex-Checkout-Attempt': str(attempt)}
        response = await self.client.post('/api/shifts/offline-resolutions/admission', json=command, headers=headers)
        self.assertEqual(response.status_code, status, response.text)
        return attempt, headers

    async def manager_post(self, command, headers, status=200):
        response = await self.client.post('/api/shifts/offline-resolutions', json=command, headers=headers)
        self.assertEqual(response.status_code, status, response.text)
        return response

    async def assert_posted(self, raw, attempt, *, manager=False, command=None):
        await self.db.rollback()
        cid = UUID(raw['client_sale_id'])
        receipt = await self.db.get(SaleCommandReceipt, cid, populate_existing=True)
        admission = await self.db.get(CheckoutAdmissionV2, attempt, populate_existing=True)
        link = await self.db.get(CheckoutAttemptPosting, attempt, populate_existing=True)
        self.assertIsNotNone(receipt)
        self.assertIsNotNone(link)
        sale = await self.db.get(Sale, receipt.sale_id, populate_existing=True)
        self.assertEqual((sale.client_sale_id, link.client_sale_id, admission.client_sale_id), (cid,)*3)
        self.assertEqual(link.sale_id, sale.id)
        self.assertEqual((receipt.payload_hash, link.native_fingerprint), (admission.native_fingerprint,)*2)
        self.assertIsNone(admission.assignment_revision)
        expected_revision = None if manager else 1
        self.assertEqual((admission.command_assignment_revision, receipt.assignment_revision), (expected_revision,)*2)
        parsed = SaleCreate.model_validate(raw)
        self.assertEqual(admission.original_queue_sha256, fingerprint(parsed))
        self.assertEqual(admission.original_queue_payload_sha256, queue_payload_sha256(parsed))
        self.assertEqual(link.original_queue_payload_sha256, admission.original_queue_payload_sha256)
        self.assertNotEqual(admission.original_queue_sha256, admission.original_queue_payload_sha256)
        if manager:
            resolution = (await self.db.execute(select(OfflineSaleResolution).where(
                OfflineSaleResolution.company_id == self.c, OfflineSaleResolution.client_sale_id == cid))).scalar_one()
            journal = (await self.db.execute(select(ShiftCommandReceipt).where(
                ShiftCommandReceipt.company_id == self.c, ShiftCommandReceipt.resolution_id == resolution.id))).scalar_one()
            self.assertEqual((resolution.sale_id, journal.resolution_id), (sale.id, resolution.id))
            self.assertEqual(resolution.payload_sha256, admission.original_queue_payload_sha256)
            self.assertEqual(resolution.payload_snapshot, parsed.model_dump(mode='json'))
            self.assertEqual(journal.payload_hash, admission.source_command_sha256)
            self.assertEqual(sale.shift_id, UUID(raw['shift_id']))
            self.assertEqual(sale.employee_id, self.e)
        movements = (await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id == self.c))).scalar_one()
        self.assertEqual(movements, 1)
        self.assertEqual(await self.stock(), 99)
        return sale.id

    async def test_current_signed_queue_admission_post_and_exact_original_replay(self):
        raw, _ = await self.queued()
        original = json.dumps(raw, sort_keys=True)
        attempt = uuid4()
        response = await self.client.post('/api/sales/checkout-attempts-v2/native/admit', headers=self.cashier_headers,
            json={'contract_version': 'checkout-attempt-v2', 'attempt_id': str(attempt), 'original': raw})
        self.assertEqual(response.status_code, 200, response.text)
        posted = await self.client.post('/api/sales', json=raw,
            headers={**self.cashier_headers, 'X-Apex-Checkout-Attempt': str(attempt)})
        self.assertEqual(posted.status_code, 200, posted.text)
        sid = await self.assert_posted(raw, attempt)
        replay = await self.client.post('/api/sales', json=raw, headers=self.cashier_headers)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(UUID(replay.json()['id']), sid)
        self.assertEqual(json.dumps(raw, sort_keys=True), original)
        await self.assert_posted(raw, attempt)

    async def test_owner_closed_shift_resolution_preserves_original_snapshots_and_expired_replay(self):
        raw, shift = await self.queued(close=True)
        original = copy.deepcopy(raw)
        closed = await self.closed_snapshot(shift['id'])
        command = self.resolution(raw)
        attempt, headers = await self.admit_manager(command)
        posted = await self.manager_post(command, headers)
        await self.assert_posted(raw, attempt, manager=True, command=command)
        self.assertEqual(await self.closed_snapshot(shift['id']), closed)
        sub = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        sub.status = 'expired'
        await self.db.commit()
        for retry in (self.owner_headers, {**self.owner_headers, 'X-Apex-Checkout-Attempt': 'malformed-exact-replay'}):
            replay = await self.manager_post(command, retry)
            self.assertEqual(replay.json(), posted.json())
        self.assertEqual(raw, original)
        self.assertEqual(command['sale'], original)
        await self.assert_posted(raw, attempt, manager=True, command=command)
        self.assertEqual(await self.closed_snapshot(shift['id']), closed)

    async def test_manager_failure_after_real_native_flush_rolls_back_then_exact_retry_once(self):
        raw, shift = await self.queued(close=True)
        command = self.resolution(raw)
        closed = await self.closed_snapshot(shift['id'])
        attempt, headers = await self.admit_manager(command)
        observed = []
        async def fail_after_flush(db, movements):
            await db.flush()
            sale = (await db.execute(select(Sale.id).where(Sale.company_id == self.c,
                Sale.client_sale_id == UUID(raw['client_sale_id'])))).scalar_one()
            observed.append(sale)
            raise HTTPException(409, 'Synthetic post-flush manager rollback boundary')
        with patch('app.business_operations.batches.allocate_batch_movements', fail_after_flush):
            await self.manager_post(command, headers, status=409)
        self.assertEqual(len(observed), 1)
        await self.db.rollback()
        self.assertIsNone(await self.db.get(SaleCommandReceipt, UUID(raw['client_sale_id'])))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting, attempt))
        resolution = (await self.db.execute(select(OfflineSaleResolution.id).where(
            OfflineSaleResolution.company_id == self.c, OfflineSaleResolution.client_sale_id == UUID(raw['client_sale_id'])))).scalar_one_or_none()
        self.assertIsNone(resolution)
        admitted = await self.db.get(CheckoutAdmissionV2, attempt, populate_existing=True)
        self.assertEqual(admitted.state, 'admitted')
        self.assertEqual(await self.stock(), 100)
        await self.db.rollback()
        await self.manager_post(command, headers)
        await self.assert_posted(raw, attempt, manager=True, command=command)
        self.assertEqual(await self.closed_snapshot(shift['id']), closed)

    async def test_sales_only_cashier_cannot_reserve_manager_resolution_admission(self):
        raw, _ = await self.queued(close=True)
        command = self.resolution(raw)
        attempt, _ = await self.admit_manager(command, headers=self.cashier_headers, status=403)
        await self.db.rollback()
        self.assertIsNone(await self.db.get(CheckoutAdmissionV2, attempt))
        self.assertIsNone(await self.db.get(SaleCommandReceipt, UUID(raw['client_sale_id'])))
        self.assertEqual(await self.stock(), 100)
