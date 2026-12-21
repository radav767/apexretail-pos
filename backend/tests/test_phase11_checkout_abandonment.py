"""Synthetic-only permanent UUID fences; no provider, worker or output action."""
import asyncio
import copy
import json
import unittest
from uuid import UUID, uuid4
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text, func
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.db.session import get_db
from app.main import app
from app.models import Sale, PosSession, Device, EmployeeRole, CompanySubscription
from app.models.checkout_admission import CheckoutAdmission
from app.models.checkout_abandonment import CheckoutAbandonment
from app.sales import checkout_abandonment as subject
from app.sales import checkout_admission as metadata
from app.sales.checkout_abandonment import Abandon
from app.sales.checkout_admission_schema import Admission
from app.sales.split_capture_proof import canonical, digest
from app.sales.commands import CREDENTIAL_FIELDS
from app.sales.schema import SaleCreate
import test_phase11_split_capture_saved_read as fixtures


class CheckoutAbandonmentTests(unittest.IsolatedAsyncioTestCase):
    cleanup = fixtures.SavedCaptureReadTests.cleanup
    request = fixtures.SavedCaptureReadTests.request
    reviewed = fixtures.SavedCaptureReadTests.reviewed
    stock = fixtures.SavedCaptureReadTests.stock
    counts = fixtures.SavedCaptureReadTests.counts
    open_shift = fixtures.SavedCaptureReadTests.open_shift

    async def asyncSetUp(self):
        await fixtures.SavedCaptureReadTests.asyncSetUp(self)
        head = (await self.db.execute(text('SELECT version_num FROM alembic_version'))).scalar_one()
        self.assertEqual(head, 'p11ay_checkout_abandonment')

    async def wire(self):
        wrapper, _ = await self.reviewed()
        native = {k: v for k, v in wrapper['original_v2'].items()
                  if k in SaleCreate.model_fields and k not in CREDENTIAL_FIELDS}
        native.update(payment_method='cash', amount_received='14.00', tendered_amount_original='14.00')
        admission = Admission(contract_version='checkout-admission-foundation-v1',
            company_id=str(self.c), branch_id=str(self.b), device_id=native['device_id'],
            assignment_revision=native['assignment_revision'], purpose='legacy-online-sale',
            declared_financial_sha256=digest(canonical(native)), native=native)
        cancel = Abandon(contract_version='checkout-abandonment-request-v1',
            client_sale_id=native['client_sale_id'], company_id=str(self.c), branch_id=str(self.b),
            device_id=native['device_id'], assignment_revision=native['assignment_revision'],
            declared_financial_sha256=admission.declared_financial_sha256,
            reason='Synthetic explicit original no-send review')
        return native, admission, cancel, wrapper

    async def actor(self, db=None):
        return await resolve_auth_actor(self.cashier_headers['Authorization'][7:], db or self.db)

    async def independent_api(self):
        async def database():
            async with AsyncSession(self.engine, expire_on_commit=False) as db:
                yield db
        app.dependency_overrides[get_db] = database

    async def test_unseen_original_exact_api_abandonment_and_late_native_purposes_deny(self):
        native, admission, cancel, wrapper = await self.wire()
        baseline = await self.counts()
        # Production app exposes neither the unfinished admission nor this
        # recovery router. The isolated real ASGI route uses canonical auth.
        absent = await self.client.post('/api/sales/checkout-admission/abandon',
            json=cancel.model_dump(mode='json'), headers=self.cashier_headers)
        self.assertEqual(absent.status_code, 404)
        isolated = FastAPI()
        isolated.include_router(subject.router, prefix='/api')
        async def database():
            async with AsyncSession(self.engine, expire_on_commit=False) as db:
                yield db
        isolated.dependency_overrides[get_db] = database
        async with AsyncClient(transport=ASGITransport(app=isolated), base_url='http://synthetic.invalid') as client:
            first = await client.post('/api/sales/checkout-admission/abandon',
                json=cancel.model_dump(mode='json'), headers=self.cashier_headers)
            self.assertEqual(first.status_code, 200, first.text)
            self.assertTrue(first.json()['permanent_fence'])
            self.assertIsNone(first.json()['native_fingerprint'])
            same = await client.post('/api/sales/checkout-admission/abandon',
                json=cancel.model_dump(mode='json'), headers=self.cashier_headers)
            self.assertEqual(same.content, first.content)
            changed = cancel.model_copy(update={'reason': 'Different original reason'})
            denied = await client.post('/api/sales/checkout-admission/abandon',
                json=changed.model_dump(mode='json'), headers=self.cashier_headers)
            self.assertEqual(denied.status_code, 409)
            owner = await client.post('/api/sales/checkout-admission/abandon',
                json=cancel.model_dump(mode='json'), headers={'Authorization': 'Bearer '+self.owner_token})
            self.assertEqual(owner.status_code, 403)
        await self.independent_api()
        late = await self.client.post('/api/sales', json=native, headers=self.cashier_headers)
        self.assertEqual(late.status_code, 409, late.text)
        self.assertEqual(late.json()['code'], 'original_checkout_permanently_abandoned')
        direct = await self.client.post('/api/sales/v2/split', json=wrapper['original_v2'], headers=self.cashier_headers)
        self.assertEqual(direct.status_code, 409, direct.text)
        await self.request('', wrapper, 409)
        await self.request('/cancel', {'contract_version': 'split-capture-cancel-v1',
            'original': wrapper, 'reason': 'Synthetic cross-purpose late attempt'}, 409)
        actor = await self.actor()
        with self.assertRaises(HTTPException) as rejected:
            await metadata.admit(self.db, actor, admission)
        self.assertEqual(rejected.exception.status_code, 409)
        self.assertEqual(await self.stock(), 100)
        self.assertEqual(await self.counts(), baseline)

    async def test_admitted_abandonment_releases_only_original_slot_and_preserves_ax_meaning(self):
        _, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        first = await subject.abandon(self.db, await self.actor(), cancel)
        row = await self.db.get(CheckoutAdmission, cancel.client_sale_id, populate_existing=True)
        self.assertEqual(row.state, 'metadata-abandoned')
        self.assertFalse(json.loads(row.outcome_json)['permanent_fence'])
        self.assertTrue(json.loads(first.body)['permanent_fence'])
        self.assertEqual(json.loads(first.body)['native_fingerprint'], row.native_fingerprint)
        second = admission.model_copy(deep=True)
        second.native['client_sale_id'] = str(uuid4())
        second.declared_financial_sha256 = digest(canonical(second.native))
        fresh = await metadata.admit(self.db, await self.actor(), second)
        self.assertEqual(fresh['state'], 'admitted')
        self.assertEqual(await self.stock(), 100)

    async def test_committed_original_wins_and_legitimate_replay_precedes_mutable_gates(self):
        native, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        await self.independent_api()
        posted = await self.client.post('/api/sales', json=native, headers=self.cashier_headers)
        self.assertEqual(posted.status_code, 200, posted.text)
        result = await subject.abandon(self.db, await self.actor(), cancel)
        self.assertEqual(json.loads(result.body)['status'], 'committed')
        self.assertFalse(json.loads(result.body)['original_response_bytes_available'])
        self.assertIsNone(await self.db.get(CheckoutAbandonment, cancel.client_sale_id))
        subscription = (await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id == self.c))).scalar_one()
        subscription.status = 'expired'
        await self.db.commit()
        self.settings.split_checkout_mode = 'disabled'
        replay = await self.client.post('/api/sales', json=native, headers=self.cashier_headers)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json(), posted.json())
        self.assertEqual(await self.stock(), 99)
        again = await subject.abandon(self.db, await self.actor(), cancel)
        self.assertEqual(again.body, result.body)

    async def test_after_flush_failure_rolls_back_fence_and_original_slot_resolution(self):
        native, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        actor = await self.actor()
        async def fail():
            raise RuntimeError('Synthetic metadata commit interruption')
        with patch.object(self.db, 'commit', fail):
            with self.assertRaisesRegex(RuntimeError, 'interruption'):
                await subject.abandon(self.db, actor, cancel)
        self.assertFalse(self.db.in_transaction())
        self.assertIsNone(await self.db.get(CheckoutAbandonment, cancel.client_sale_id))
        row = await self.db.get(CheckoutAdmission, cancel.client_sale_id, populate_existing=True)
        self.assertEqual(row.state, 'admitted')
        await self.db.rollback()
        await self.independent_api()
        sale = await self.client.post('/api/sales', json=native, headers=self.cashier_headers)
        self.assertEqual(sale.status_code, 200, sale.text)
        self.assertEqual(await self.stock(), 99)

    async def test_sql_bypass_and_immutable_proof_are_denied_without_extra_sale(self):
        native, _, cancel, _ = await self.wire()
        await subject.abandon(self.db, await self.actor(), cancel)
        native['client_sale_id'] = str(uuid4())
        await self.independent_api()
        seed = await self.client.post('/api/sales', json=native, headers=self.cashier_headers)
        self.assertEqual(seed.status_code, 200, seed.text)
        new_id = uuid4()
        columns = [c.name for c in Sale.__table__.columns]
        self.assertTrue(all(c.isidentifier() for c in columns))
        replacements = {'id': ':new_id', 'client_sale_id': ':blocked', 'receipt_number': ':receipt'}
        sql = 'INSERT INTO sales ('+','.join(columns)+') SELECT '+','.join(replacements.get(c,c) for c in columns)+' FROM sales WHERE id=:source'
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():
                await self.db.execute(text(sql), {'new_id': new_id, 'blocked': cancel.client_sale_id,
                    'receipt': 'SYNTHETIC-BLOCKED-'+uuid4().hex, 'source': UUID(seed.json()['id'])})
        for sql in ['DELETE FROM pos_checkout_abandonments WHERE client_sale_id=:key',
                    "UPDATE pos_checkout_abandonments SET reason='Changed' WHERE client_sale_id=:key"]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():
                    await self.db.execute(text(sql), {'key': cancel.client_sale_id})
        self.assertIsNone(await self.db.get(Sale, new_id))
        for replacement in [cancel.client_sale_id, uuid4(), None]:
            with self.assertRaises(DBAPIError):
                async with self.db.begin_nested():
                    await self.db.execute(text('UPDATE sales SET client_sale_id=:replacement WHERE id=:source'),
                        {'replacement': replacement, 'source': UUID(seed.json()['id'])})
        self.assertEqual(await self.stock(), 99)

    async def test_capture_and_refund_exact_replay_survive_new_uuid_fence_and_mode_disable(self):
        from app.models import SaleItem
        from decimal import Decimal
        _, _, cancel, wrapper = await self.wire()
        posted = await self.request('', wrapper)
        original_id = UUID(posted.json()['sale']['id'])
        item = (await self.db.execute(select(SaleItem).where(SaleItem.sale_id == original_id))).scalar_one()
        item_id = item.id
        credit = next(row for row in posted.json()['tenders'] if row['method'] == 'credit')
        with self.assertRaises(HTTPException) as denied:
            await subject.abandon(self.db, await self.actor(), cancel)
        self.assertEqual(denied.exception.status_code, 409)
        body = {'contract_version': 'split-refund-v2', 'request_id': str(uuid4()),
                'company_id': str(self.c), 'original_sale_id': str(original_id), 'branch_id': str(self.b),
                'device_id': self.body['device_id'], 'device_key': self.body['device_key'],
                'assignment_revision': self.body['assignment_revision'],
                'reason': 'Synthetic AY affected debt-only return', 'expected_total': '3.45',
                'items': [{'sale_item_id': str(item_id), 'quantity': '.25'}],
                'allocations': [{'tender_id': credit['id'], 'kind': 'debt_reduction',
                                 'amount_base': '3.45', 'amount_original': '3.45'}]}
        result = await self.client.post('/api/sales/v2/split/refunds', json=body,
            headers={'Authorization': 'Bearer '+self.owner_token})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(result.json()['provider_invoked'])
        self.assertEqual(await self.stock(), Decimal('99.25'))
        self.settings.split_checkout_mode = 'disabled'
        replay = await self.request('', wrapper)
        self.assertEqual(replay.content, posted.content)
        again = await self.client.post('/api/sales/v2/split/refunds', json=body,
            headers={'Authorization': 'Bearer '+self.owner_token})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.content, result.content)
        self.assertEqual(await self.stock(), Decimal('99.25'))

    async def wait_blocked(self, observer, waiting, holder):
        for _ in range(150):
            pids = (await observer.execute(text('SELECT pg_blocking_pids(:pid)'), {'pid': waiting})).scalar_one()
            if holder in pids:
                return
            await asyncio.sleep(.02)
        self.fail('Expected actual original UUID lock contention was not observed')

    async def test_independent_writer_commit_wins_over_waiting_abandonment(self):
        from app.sales.repository import SalesRepository
        native, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        await self.independent_api()
        reached, release = asyncio.Event(), asyncio.Event()
        pids = {}
        original = SalesRepository.save_sale
        async def held(repo, *args, **kwargs):
            pids['writer'] = (await repo.db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
            reached.set()
            await asyncio.wait_for(release.wait(), 10)
            return await original(repo, *args, **kwargs)
        async def abandon_other():
            async with AsyncSession(self.engine, expire_on_commit=False) as db:
                actor = await self.actor(db)
                pids['cancel'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                return await subject.abandon(db, actor, cancel)
        with patch.object(SalesRepository, 'save_sale', held):
            writer = asyncio.create_task(self.client.post('/api/sales', json=native, headers=self.cashier_headers))
            await asyncio.wait_for(reached.wait(), 10)
            other = asyncio.create_task(abandon_other())
            try:
                for _ in range(100):
                    if 'cancel' in pids:
                        break
                    await asyncio.sleep(.01)
                await self.wait_blocked(self.db, pids['cancel'], pids['writer'])
            finally:
                release.set()
            posted, outcome = await asyncio.wait_for(asyncio.gather(writer, other), 15)
        self.assertEqual(posted.status_code, 200, posted.text)
        self.assertEqual(json.loads(outcome.body)['status'], 'committed')
        self.assertIsNone(await self.db.get(CheckoutAbandonment, cancel.client_sale_id))
        self.assertEqual(await self.stock(), 99)
        print('SYNTHETIC_ABANDON_WRITER_WINS_PIDS', pids)

    async def test_independent_abandonment_commit_fences_waiting_native_writer(self):
        from app.sales import split_capture
        native, admission, cancel, _ = await self.wire()
        await metadata.admit(self.db, await self.actor(), admission)
        await self.independent_api()
        reached, release = asyncio.Event(), asyncio.Event()
        pids = {}
        original = split_capture.current
        sale_count = (await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.c))).scalar_one()
        async def held(db, actor, data):
            result = await original(db, actor, data)
            if any(isinstance(row, CheckoutAbandonment) for row in db.identity_map.values()):
                pids['cancel'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                reached.set()
                await asyncio.wait_for(release.wait(), 10)
            return result
        async def abandon_other():
            async with AsyncSession(self.engine, expire_on_commit=False) as db:
                return await subject.abandon(db, await self.actor(db), cancel)
        with patch.object(split_capture, 'current', held):
            other = asyncio.create_task(abandon_other())
            await asyncio.wait_for(reached.wait(), 10)
            # Obtain the waiting writer PID from its actual native lock query.
            from app.sales import commands
            original_begin = commands.begin
            async def begin(db, data, actor):
                pids['writer'] = (await db.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                return await original_begin(db, data, actor)
            with patch.object(commands, 'begin', begin):
                writer = asyncio.create_task(self.client.post('/api/sales', json=native, headers=self.cashier_headers))
                try:
                    for _ in range(100):
                        if 'writer' in pids:
                            break
                        await asyncio.sleep(.01)
                    await self.wait_blocked(self.db, pids['writer'], pids['cancel'])
                finally:
                    release.set()
                outcome, posted = await asyncio.wait_for(asyncio.gather(other, writer), 15)
        self.assertTrue(json.loads(outcome.body)['permanent_fence'])
        self.assertEqual(posted.status_code, 409, posted.text)
        self.assertEqual(await self.stock(), 100)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id == self.c))).scalar_one(), sale_count)
        print('SYNTHETIC_ABANDON_CANCEL_WINS_PIDS', pids)
