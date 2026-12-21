"""Proposed real synthetic quotation source/admission cases, coordinator only."""
import unittest
from uuid import uuid4
from sqlalchemy import select, func
from fastapi import HTTPException
from app.models import CommerceOrder, Sale, InventoryMovement
from app.sales.checkout_admission_registry import IngressRegistry, OrderRequest
from app.sales.checkout_admission_v2 import QualifiedPolicy
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
import test_phase11_quotations as fixtures


class OrderPreparationTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.QuotationTests.asyncSetUp
    cleanup = fixtures.QuotationTests.cleanup
    action = fixtures.QuotationTests.action
    send = fixtures.QuotationTests.send
    accept = fixtures.QuotationTests.accept
    payment = fixtures.QuotationTests.payment

    async def registry(self):
        async def qualified(db):
            # Explicit trusted test composition, not an HTTP or APP_ENV flag.
            return QualifiedPolicy(profile_sha256='a'*64, admission_required=True)
        return IngressRegistry(qualified)

    async def test_real_accepted_quote_prepares_same_native_without_stock_and_admits_once(self):
        await self.accept()
        registry = await self.registry()
        data = self.payment()
        original = data.model_dump_json()
        request = OrderRequest(self.svc, self.order['id'], data)
        native, source = await registry._order(request)
        self.assertEqual(native.client_sale_id, self.order['id'])
        self.assertEqual(native.customer_id, (await self.db.get(CommerceOrder, self.order['id'])).customer_id)
        self.assertEqual(native.discount_amount, 0)
        self.assertEqual(data.model_dump_json(), original)
        before = (await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.company.id))).scalar_one()
        attempt_id = uuid4()
        first = await registry.admit_order(self.svc, self.order['id'], data, attempt_id=attempt_id)
        again = await registry.admit_order(self.svc, self.order['id'], data, attempt_id=attempt_id)
        self.assertEqual(again, first)
        self.assertEqual(first['native_fingerprint'], source.native_fingerprint)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.company.id))).scalar_one(), before)
        self.assertEqual(self.balance.quantity, 100)

    async def test_real_source_version_change_denies_old_preparation_without_rewriting_input(self):
        await self.accept()
        registry = await self.registry()
        data = self.payment()
        request = OrderRequest(self.svc, self.order['id'], data)
        native, source = await registry._order(request)
        changed = data.model_copy(update={'version': data.version+1})
        with self.assertRaises(HTTPException) as denied:
            await registry._order(OrderRequest(self.svc, self.order['id'], changed))
        self.assertEqual(denied.exception.status_code, 409)
        self.assertEqual((await registry._order(request))[1], source)
        self.assertEqual(self.balance.quantity, 100)

    async def test_missing_protected_policy_does_not_infer_no_admission(self):
        await self.accept()
        async def invalid(db):
            return None
        registry = IngressRegistry(invalid)
        with self.assertRaises(HTTPException) as denied:
            await registry.admit_order(self.svc, self.order['id'], self.payment(), attempt_id=uuid4())
        self.assertEqual(denied.exception.status_code, 503)
        self.assertEqual(self.balance.quantity, 100)
