"""Prepared unlocked snapshot regressions; no database acceptance inferred."""
import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from types import SimpleNamespace as N
from uuid import uuid4
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from app.business_operations.quotation_admission_source import require_accepted_snapshot

class Reads:
    def __init__(self, *, superseded=False, converted=()):
        self.superseded, self.converted, self.calls = superseded, list(converted), []
    async def execute(self, stmt):
        self.calls.append(stmt)
        if stmt._for_update_arg is not None or stmt.get_execution_options().get('populate_existing'):
            raise AssertionError('Admission must never lock/repopulate a domain object')
        return N(first=lambda: ('newer',) if self.superseded else None, all=lambda: self.converted)

class SnapshotTests(unittest.IsolatedAsyncioTestCase):
    def row(self):
        return N(id=uuid4(), company_id=uuid4(), quotation_root_id=None, quotation_revision=1,
            quotation_terms={'version': 2}, quotation_status='accepted', status='open',
            quotation_valid_until=datetime.now(timezone.utc)+timedelta(hours=1))
    def payment(self):
        return N(discount_amount=Decimal(0), sale_discount_amount=Decimal(0))

    async def test_accepted_snapshot_never_reprices_or_locks(self):
        db = Reads()
        with patch('app.business_operations.saved_pricing.frozen', new=AsyncMock(side_effect=AssertionError('Mutable repricing forbidden'))), patch('app.business_operations.saved_pricing.compute', new=AsyncMock(side_effect=AssertionError('Pricing review forbidden'))):
            await require_accepted_snapshot(db, self.row(), self.payment())
        self.assertEqual(len(db.calls), 2)

    async def test_expiry_matches_existing_state_boundary(self):
        row = self.row()
        row.quotation_valid_until = datetime.now(timezone.utc)-timedelta(seconds=1)
        with self.assertRaises(HTTPException):
            await require_accepted_snapshot(Reads(), row, self.payment())

    async def test_newer_sent_revision_and_other_conversion_deny(self):
        row = self.row()
        with self.assertRaises(HTTPException):
            await require_accepted_snapshot(Reads(superseded=True), row, self.payment())
        with self.assertRaises(HTTPException):
            await require_accepted_snapshot(Reads(converted=[N(id=uuid4(), sale_id=uuid4())]), row, self.payment())

    async def test_final_own_conversion_does_not_clobber_or_reject_own_journal(self):
        row, sale = self.row(), uuid4()
        row.status = 'settled'
        before = vars(row).copy()
        await require_accepted_snapshot(Reads(converted=[N(id=row.id, sale_id=sale)]), row, self.payment(), final=True, own_sale_id=sale)
        self.assertEqual(vars(row), before)
        with self.assertRaises(HTTPException):
            await require_accepted_snapshot(Reads(converted=[N(id=row.id, sale_id=sale)]), row, self.payment(), final=True, own_sale_id=uuid4())
