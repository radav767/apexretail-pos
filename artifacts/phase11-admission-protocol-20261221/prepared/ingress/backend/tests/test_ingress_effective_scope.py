"""Pure effective-attribution checks; no settings, tokens or database access."""
import unittest
from types import SimpleNamespace
from uuid import uuid4
from fastapi import HTTPException
from app.sales.checkout_admission_registry import IngressRegistry
from app.sales.checkout_admission_v2 import SourceDescriptor

class EffectiveScopeTests(unittest.IsolatedAsyncioTestCase):
    def inputs(self, kind):
        native = SimpleNamespace(company_id=uuid4(), branch_id=uuid4(), device_id=uuid4(), assignment_revision=None)
        source = SourceDescriptor(kind, uuid4(), 1, 'a'*64, 'b'*64)
        return native, source

    async def test_manager_uses_historical_register_without_current_revision_lookup(self):
        native, source = self.inputs('offline-manager')
        class NeverQuery:
            async def execute(self, stmt):
                raise AssertionError('Historical manager register is not current-device attribution')
        result = await IngressRegistry(None)._command_scope(NeverQuery(), native, source)
        self.assertEqual((result.command_branch_id, result.command_device_id), (native.branch_id, native.device_id))
        self.assertIsNone(result.command_assignment_revision)
        self.assertIsNone(native.assignment_revision)

    async def test_current_resolved_revision_is_separate_from_original_nullable_revision(self):
        native, source = self.inputs('commerce-order')
        class ReadOnlyProjection:
            async def execute(self, stmt):
                return SimpleNamespace(one_or_none=lambda: (7,))
        result = await IngressRegistry(None)._command_scope(ReadOnlyProjection(), native, source)
        self.assertEqual(result.command_assignment_revision, 7)
        self.assertIsNone(native.assignment_revision)
        self.assertIsNone(source.command_assignment_revision)

    async def test_missing_branch_does_not_guess_current_authority(self):
        native, source = self.inputs('commerce-order')
        native.branch_id = None
        with self.assertRaises(HTTPException) as denied:
            await IngressRegistry(None)._command_scope(None, native, source)
        self.assertEqual(denied.exception.status_code, 409)

    async def test_missing_device_projection_does_not_guess_revision(self):
        native, source = self.inputs('offline-auto')
        class Missing:
            async def execute(self, stmt):
                return SimpleNamespace(one_or_none=lambda: None)
        with self.assertRaises(HTTPException) as denied:
            await IngressRegistry(None)._command_scope(Missing(), native, source)
        self.assertEqual(denied.exception.status_code, 409)
