"""Four changed-authority cases only; do not rerun the eight qualified cases."""
import asyncio
from datetime import datetime, timezone
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select, text, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import PosSession, Device, EmployeeRole
from app.models.checkout_admission import CheckoutAdmission
from app.models.checkout_abandonment import CheckoutAbandonment
from app.sales import checkout_abandonment as subject
from app.sales import checkout_admission as metadata
import test_phase11_checkout_abandonment as fixtures


class AbandonmentAuthorityTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.CheckoutAbandonmentTests.asyncSetUp
    cleanup = fixtures.CheckoutAbandonmentTests.cleanup
    request = fixtures.CheckoutAbandonmentTests.request
    reviewed = fixtures.CheckoutAbandonmentTests.reviewed
    stock = fixtures.CheckoutAbandonmentTests.stock
    counts = fixtures.CheckoutAbandonmentTests.counts
    open_shift = fixtures.CheckoutAbandonmentTests.open_shift
    wire = fixtures.CheckoutAbandonmentTests.wire
    actor = fixtures.CheckoutAbandonmentTests.actor
    wait_blocked = fixtures.CheckoutAbandonmentTests.wait_blocked

    async def change(self, kind, db, cancel):
        if kind == 'revocation':
            await db.execute(update(PosSession).where(PosSession.company_id == self.c,
                PosSession.employee_id == self.e).values(revoked_at=datetime.now(timezone.utc)))
        elif kind == 'role':
            await db.execute(update(EmployeeRole).where(EmployeeRole.id == self.role_id,
                EmployeeRole.company_id == self.c).values(permissions={'sales_process': False}))
        else:
            await db.execute(update(Device).where(Device.id == cancel.device_id,
                Device.company_id == self.c).values(assignment_revision=Device.assignment_revision+1))
        await db.commit()

    async def blocked(self, kind):
        _, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        pids = {}
        async with AsyncSession(self.engine, expire_on_commit=False) as holder:
            await holder.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),
                {'key': 'phase11-sale:'+str(cancel.client_sale_id)})
            pids['holder'] = (await holder.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            async def attempt():
                async with AsyncSession(self.engine, expire_on_commit=False) as db:
                    actor = await self.actor(db)
                    pids['reader'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                    try:
                        return await subject.abandon(db, actor, cancel)
                    except HTTPException as error:
                        self.assertFalse(db.in_transaction())
                        return error
            task = asyncio.create_task(attempt())
            try:
                for _ in range(100):
                    if 'reader' in pids:
                        break
                    await asyncio.sleep(.01)
                await self.wait_blocked(self.db, pids['reader'], pids['holder'])
                async with AsyncSession(self.engine, expire_on_commit=False) as writer:
                    pids['writer'] = (await writer.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                    await self.change(kind, writer, cancel)
            finally:
                await holder.commit()
            result = await asyncio.wait_for(task, 10)
        self.assertIsInstance(result, HTTPException)
        self.assertIn(result.status_code, [401, 403])
        self.assertEqual(len(set(pids.values())), 3)
        self.assertIsNone(await self.db.get(CheckoutAbandonment, cancel.client_sale_id))
        row = await self.db.get(CheckoutAdmission, cancel.client_sale_id, populate_existing=True)
        self.assertEqual(row.state, 'admitted')
        self.assertEqual(await self.stock(), 100)
        print('SYNTHETIC_ABANDON_AUTHORITY', kind, pids, result.status_code)

    async def test_revocation_during_uuid_wait_retains_original_slot_without_fence(self):
        await self.blocked('revocation')

    async def test_custom_role_change_during_uuid_wait_retains_original_slot_without_fence(self):
        await self.blocked('role')

    async def test_register_revision_during_uuid_wait_retains_original_slot_without_fence(self):
        await self.blocked('register')

    async def test_final_authority_loss_rolls_back_insert_and_slot_release(self):
        from app.sales import split_capture
        _, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        actor = await self.actor()
        original = split_capture.current
        changed = False
        async def retire(db, current_actor, data):
            nonlocal changed
            if not changed and any(isinstance(row, CheckoutAbandonment) for row in db.identity_map.values()):
                changed = True
                async with AsyncSession(self.engine, expire_on_commit=False) as writer:
                    await self.change('role', writer, cancel)
            return await original(db, current_actor, data)
        with patch.object(split_capture, 'current', retire):
            with self.assertRaises(HTTPException) as denied:
                await subject.abandon(self.db, actor, cancel)
        self.assertTrue(changed)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertFalse(self.db.in_transaction())
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CheckoutAbandonment).where(
            CheckoutAbandonment.company_id == self.c))).scalar_one(), 0)
        row = await self.db.get(CheckoutAdmission, cancel.client_sale_id, populate_existing=True)
        self.assertEqual(row.state, 'admitted')
        self.assertEqual(await self.stock(), 100)
