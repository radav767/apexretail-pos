"""Independent connection races at newly composed admission/writer boundaries."""
import asyncio
import copy
import json
import unittest
from datetime import datetime, timezone
from uuid import UUID, uuid4
from unittest.mock import patch
from sqlalchemy import select, text, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import PosSession, EmployeeRole, Sale, InventoryMovement, SaleCommandReceipt
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.sales import checkout_admission_registry as registry, commands
import test_native_admission as fixtures


class NativeAdmissionRaces(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.NativeAdmissionTests.asyncSetUp
    cleanup = fixtures.NativeAdmissionTests.cleanup
    request = fixtures.NativeAdmissionTests.request
    reviewed = fixtures.NativeAdmissionTests.reviewed
    stock = fixtures.NativeAdmissionTests.stock
    counts = fixtures.NativeAdmissionTests.counts
    open_shift = fixtures.NativeAdmissionTests.open_shift
    wire = fixtures.NativeAdmissionTests.wire

    async def admitted(self):
        raw, _, _, _ = await self.wire()
        attempt = str(uuid4())
        response = await self.client.post('/api/sales/checkout-attempts-v2/native/admit',headers=self.cashier_headers,
            json={'contract_version':'checkout-attempt-v2','attempt_id':attempt,'original':raw})
        self.assertEqual(response.status_code,200,response.text)
        return raw,attempt

    async def test_two_connections_compete_for_one_actor_slot_without_stock_effect(self):
        raw, _, _, _ = await self.wire()
        envelopes = [{'contract_version':'checkout-attempt-v2','attempt_id':str(uuid4()),
            'original':{**copy.deepcopy(raw),'client_sale_id':str(uuid4())}} for _ in range(2)]
        arrived = asyncio.Event(); release = asyncio.Event(); observed = set()
        installed = registry._registry(); qualified = installed._qualified
        async def barrier(db):
            pid = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            observed.add(pid)
            if len(observed) == 2: arrived.set()
            await asyncio.wait_for(release.wait(),10)
            return await qualified(db)
        tasks = []
        with patch.object(installed,'_qualified',barrier):
            try:
                tasks = [asyncio.create_task(self.client.post('/api/sales/checkout-attempts-v2/native/admit',
                    headers=self.cashier_headers,json=envelope)) for envelope in envelopes]
                await asyncio.wait_for(arrived.wait(),10)
                self.assertEqual(len(observed),2)
                release.set()
                responses = await asyncio.wait_for(asyncio.gather(*tasks),10)
            finally:
                release.set()
                for task in tasks:
                    if not task.done():task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
        self.assertEqual(sorted(response.status_code for response in responses),[200,409],
            [response.text for response in responses])
        await self.db.rollback()
        active = (await self.db.execute(select(CheckoutAdmissionV2).where(
            CheckoutAdmissionV2.company_id == self.c,CheckoutAdmissionV2.state == 'admitted'))).scalars().all()
        self.assertEqual(len(active),1)
        self.assertEqual(await self.stock(),100)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.c))).scalar_one(),0)
        print('SYNTHETIC_ADMISSION_COMPETING_PIDS '+json.dumps(sorted(observed)))

    async def test_revocation_during_verified_native_uuid_wait_rolls_back_keeps_admission(self):
        raw, attempt = await self.admitted()
        session_id = self.session.id
        await self.db.rollback()
        ready = asyncio.Event(); observed = {}; original_current = commands.require_current_session
        async def current(db,actor):
            if not ready.is_set():
                observed['reader'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                ready.set()
            return await original_current(db,actor)
        async with AsyncSession(self.engine,expire_on_commit=False) as holder:
            observed['holder'] = (await holder.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            await holder.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),
                {'key':'phase11-sale:'+raw['client_sale_id']})
            with patch.object(commands,'require_current_session',current):
                task = asyncio.create_task(self.client.post('/api/sales',json=raw,
                    headers={**self.cashier_headers,'X-Apex-Checkout-Attempt':attempt}))
                try:
                    await asyncio.wait_for(ready.wait(),10)
                    for _ in range(100):
                        blockers = (await self.db.execute(text('SELECT pg_blocking_pids(:pid)'),{'pid':observed['reader']})).scalar_one()
                        await self.db.rollback()
                        if observed['holder'] in blockers:break
                        await asyncio.sleep(.02)
                    self.assertIn(observed['holder'],blockers)
                    async with AsyncSession(self.engine,expire_on_commit=False) as writer:
                        observed['writer'] = (await writer.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                        await writer.execute(update(PosSession).where(PosSession.id == session_id).values(
                            revoked_at=datetime.now(timezone.utc),revoke_reason='Synthetic new-admission UUID wait'))
                        await writer.commit()
                    self.assertEqual(len(set(observed.values())),3)
                    await holder.rollback()
                    response = await asyncio.wait_for(task,10)
                    self.assertEqual(response.status_code,401,response.text)
                finally:
                    await holder.rollback()
                    if not task.done():task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
        await self.db.rollback()
        self.assertEqual(await self.stock(),100)
        self.assertIsNone(await self.db.get(SaleCommandReceipt,UUID(raw['client_sale_id'])))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting,UUID(attempt)))
        self.assertEqual((await self.db.get(CheckoutAdmissionV2,UUID(attempt))).state,'admitted')
        print('SYNTHETIC_ADMISSION_REVOKED_WAIT '+json.dumps(observed,sort_keys=True))

    async def test_independent_role_loss_after_native_flush_rolls_back_all_business_effects(self):
        raw, attempt = await self.admitted()
        role_id = self.role_id
        await self.db.rollback()
        from app.business_operations import batches
        original_allocate = batches.allocate_batch_movements
        observed = {}
        async def change_role(db,movements):
            await original_allocate(db,movements)
            observed['reader'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            self.assertEqual((await db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.c))).scalar_one(),1)
            self.assertEqual((await db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id == self.c))).scalar_one(),1)
            async with AsyncSession(self.engine,expire_on_commit=False) as writer:
                observed['writer'] = (await writer.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                role = await writer.get(EmployeeRole,role_id)
                role.permissions = {**role.permissions,'sales_process':False}
                await writer.commit()
            self.assertNotEqual(observed['reader'],observed['writer'])
        with patch.object(batches,'allocate_batch_movements',change_role):
            response = await self.client.post('/api/sales',json=raw,
                headers={**self.cashier_headers,'X-Apex-Checkout-Attempt':attempt})
        self.assertEqual(response.status_code,403,response.text)
        self.assertEqual(len(observed),2)
        await self.db.rollback()
        self.assertEqual(await self.stock(),100)
        for model in [Sale,InventoryMovement]:
            self.assertEqual((await self.db.execute(select(func.count()).select_from(model).where(model.company_id == self.c))).scalar_one(),0)
        self.assertIsNone(await self.db.get(SaleCommandReceipt,UUID(raw['client_sale_id'])))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting,UUID(attempt)))
        self.assertEqual((await self.db.get(CheckoutAdmissionV2,UUID(attempt))).state,'admitted')
        print('SYNTHETIC_ADMISSION_PREFINAL_ROLE '+json.dumps(observed,sort_keys=True))
