"""Prepared real signed-source checks only; core owns transfer/slot/stock races."""
import unittest
from types import SimpleNamespace
from fastapi import HTTPException
from app.auth.dependencies import resolve_auth_actor
from app.sales.commands import fingerprint
from app.sales.offline_source import queue_payload_sha256
from app.sales.checkout_admission_registry import IngressRegistry, OfflineRequest
import test_phase11_shift_commands as fixtures


class ManagerTransferSourceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.ShiftCommandTests.asyncSetUp
    cleanup = fixtures.ShiftCommandTests.cleanup
    post = fixtures.ShiftCommandTests.post
    opening = fixtures.ShiftCommandTests.opening
    closing = fixtures.ShiftCommandTests.closing
    opened = fixtures.ShiftCommandTests.opened
    resolution = fixtures.ShiftCommandTests.resolution

    async def source(self):
        data, shift = await self.resolution()
        actor = await resolve_auth_actor(self.owner_headers['Authorization'][7:], self.db)
        async def policy(db):
            raise AssertionError('Source validation cannot authorize or activate posting')
        registry = IngressRegistry(policy)
        request = OfflineRequest(data.sale.model_copy(deep=True), self.shifts, data.model_copy(deep=True))
        previous = SimpleNamespace(purpose='offline-auto', actor_type='employee',
            actor_id=self.employee.id, company_id=self.company.id,
            client_sale_id=data.sale.client_sale_id, source_id=data.sale.shift_id,
            original_queue_sha256=fingerprint(data.sale), original_queue_payload_sha256=queue_payload_sha256(data.sale))
        return registry, actor, previous, request

    async def test_signed_closed_original_queue_source_transfers_without_body_rewrite_or_post(self):
        registry, actor, previous, request = await self.source()
        original = request.sale.model_dump_json()
        native, expected = await registry._offline(self.db, actor, request)
        source = await registry.validate_manager_transfer(self.db, actor, previous, native, request)
        self.assertEqual(source, expected)
        self.assertEqual(source.original_queue_sha256, previous.original_queue_sha256)
        self.assertEqual(source.original_queue_payload_sha256, previous.original_queue_payload_sha256)
        self.assertNotEqual(source.original_queue_payload_sha256, source.original_queue_sha256)
        self.assertEqual(native.client_sale_id, previous.client_sale_id)
        self.assertIsNone(native.assignment_revision)
        self.assertEqual(request.sale.model_dump_json(), original)
        self.assertEqual(self.balance.quantity, 100)

    async def test_changed_original_queue_financial_body_cannot_adopt_transfer(self):
        registry, actor, previous, request = await self.source()
        changed = request.sale.model_copy(deep=True)
        changed.amount_received += 1
        request = OfflineRequest(changed, request.manager_service, request.resolution.model_copy(update={'sale': changed}))
        native, _ = await registry._offline(self.db, actor, request)
        with self.assertRaises(HTTPException) as denied:
            await registry.validate_manager_transfer(self.db, actor, previous, native, request)
        self.assertEqual(denied.exception.status_code, 409)
        self.assertEqual(self.balance.quantity, 100)

    async def test_invalid_signature_or_other_cashier_identity_cannot_transfer(self):
        registry, actor, previous, request = await self.source()
        native, _ = await registry._offline(self.db, actor, request)
        bad = request.sale.model_copy(update={'offline_shift_token': 'synthetic-invalid-signature'})
        with self.assertRaises(HTTPException):
            await registry.validate_manager_transfer(self.db, actor, previous, native,
                OfflineRequest(bad, request.manager_service, request.resolution.model_copy(update={'sale': bad})))
        from uuid import uuid4
        previous.actor_id = uuid4()
        with self.assertRaises(HTTPException) as denied:
            await registry.validate_manager_transfer(self.db, actor, previous, native, request)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.balance.quantity, 100)

    async def test_internal_resolution_cannot_substitute_different_retained_queue(self):
        registry, actor, previous, request = await self.source()
        changed = request.resolution.sale.model_copy(update={'offline_shift_token': 'different-retained-token'})
        mismatch = OfflineRequest(request.sale, request.manager_service,
            request.resolution.model_copy(update={'sale': changed}))
        with self.assertRaises(HTTPException) as denied:
            await registry._offline(self.db, actor, mismatch)
        self.assertEqual(denied.exception.status_code, 409)
        self.assertEqual(self.balance.quantity, 100)
