"""Actual API/native/deferred-link acceptance in isolated synthetic protocol.

Explicit test provider is NOT a protected runtime activation or posting release.
"""
import asyncio
import copy
import json
import unittest
from uuid import UUID, uuid4
from unittest.mock import patch
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.main import app
from app.models import InventoryMovement, SaleCommandReceipt, CompanySubscription
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.sales import checkout_admission_registry as registry
from app.sales.checkout_admission_v2 import QualifiedPolicy
from app.sales.checkout_attempt_router import router
import test_phase11_split_capture_saved_read as fixtures
import test_phase11_checkout_abandonment as original

app.include_router(router, prefix='/api')  # This test source only, never main.


class NativeAdmissionTests(unittest.IsolatedAsyncioTestCase):
    cleanup = fixtures.SavedCaptureReadTests.cleanup
    request = fixtures.SavedCaptureReadTests.request
    reviewed = fixtures.SavedCaptureReadTests.reviewed
    stock = fixtures.SavedCaptureReadTests.stock
    counts = fixtures.SavedCaptureReadTests.counts
    open_shift = fixtures.SavedCaptureReadTests.open_shift
    wire = original.CheckoutAbandonmentTests.wire

    async def asyncSetUp(self):
        await fixtures.SavedCaptureReadTests.asyncSetUp(self)
        async def synthetic_policy(db):
            # The owner fixture records the same synthetic profile digest. This
            # never substitutes for production-protected registry qualification.
            values = (await db.execute(text('SELECT protocol,profile_sha256 FROM pos_checkout_protocol_activations ORDER BY generation DESC LIMIT 1'))).one()
            self.assertEqual(values, ('admission-required-v2', 'a'*64))
            return QualifiedPolicy('a'*64, True)
        installed = patch.object(registry, '_installed', registry.IngressRegistry(synthetic_policy))
        installed.start(); self.addCleanup(installed.stop)
        async def database():
            async with AsyncSession(self.engine, expire_on_commit=False) as db:
                yield db
        app.dependency_overrides[get_db] = database

    async def test_real_native_admit_post_replay_ack_and_expiry_preserve_original_body(self):
        raw, _, _, _ = await self.wire()
        original_body = json.dumps(raw, sort_keys=True, separators=(',', ':'))
        attempt = str(uuid4())
        envelope = {'contract_version':'checkout-attempt-v2','attempt_id':attempt,'original':raw}
        denied = await self.client.post('/api/sales',json=raw,headers=self.cashier_headers)
        self.assertEqual(denied.status_code,409,denied.text)
        self.assertEqual(await self.stock(),100)
        first = await self.client.post('/api/sales/checkout-attempts-v2/native/admit',json=envelope,headers=self.cashier_headers)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json()['attempt_id'],attempt)
        self.assertFalse(first.json()['financial_posting'])
        same = await self.client.post('/api/sales/checkout-attempts-v2/native/admit',json=envelope,headers=self.cashier_headers)
        self.assertEqual(same.content,first.content)
        self.assertEqual(await self.stock(),100)
        headers = {**self.cashier_headers,'X-Apex-Checkout-Attempt':attempt}
        posted = await self.client.post('/api/sales',json=raw,headers=headers)
        self.assertEqual(posted.status_code,200,posted.text)
        sale_id = UUID(posted.json()['id'])
        self.assertEqual(await self.stock(),99)
        await self.db.rollback()
        link = await self.db.get(CheckoutAttemptPosting,UUID(attempt))
        self.assertIsNotNone(link)
        self.assertEqual(link.sale_id,sale_id)
        receipt = await self.db.get(SaleCommandReceipt,UUID(raw['client_sale_id']))
        self.assertEqual((link.native_fingerprint,link.client_sale_id),(receipt.payload_hash,receipt.client_sale_id))
        subscription = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        subscription.status = 'expired'; await self.db.commit()
        # A saved legitimate native command remains first even with NO reference,
        # malformed reference or expiry; no new stock/financial effect.
        for request_headers in [self.cashier_headers,{**self.cashier_headers,'X-Apex-Checkout-Attempt':'not-a-uuid'}]:
            replay = await self.client.post('/api/sales',json=raw,headers=request_headers)
            self.assertEqual(replay.status_code,200,replay.text)
            self.assertEqual(UUID(replay.json()['id']),sale_id)
        recovery = {'contract_version':'checkout-attempt-recovery-v2','attempt_id':attempt,'original':raw}
        ack = await self.client.post('/api/sales/checkout-attempts-v2/native/acknowledge',json=recovery,headers=self.cashier_headers)
        self.assertEqual(ack.status_code,200,ack.text)
        self.assertEqual(ack.json()['sale_id'],str(sale_id))
        self.assertFalse(ack.json()['original_response_bytes_available'])
        again = await self.client.post('/api/sales/checkout-attempts-v2/native/acknowledge',json=recovery,headers=self.cashier_headers)
        self.assertEqual(again.content,ack.content)
        await self.db.rollback()
        admission = await self.db.get(CheckoutAdmissionV2,UUID(attempt),populate_existing=True)
        self.assertEqual(admission.state,'acknowledged')
        self.assertEqual(await self.stock(),99)
        self.assertEqual(json.dumps(raw,sort_keys=True,separators=(',', ':')),original_body)
        movements = (await self.db.execute(select(InventoryMovement).where(InventoryMovement.company_id == self.c))).scalars().all()
        self.assertEqual(len(movements),1)
