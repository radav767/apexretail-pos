"""Prepared unit/API composition tests; not first-party release acceptance."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from app.sales.checkout_attempt_router import command_native
from app.sales.checkout_writer_binding import entry_reference,_entry,_active
from app.sales.schema import SaleCreate

class AttemptEntryTests(unittest.IsolatedAsyncioTestCase):
 async def test_entry_reference_never_parses_header_or_queries_policy_before_replay(self):
  from app.sales.router import create_sale
  original=SimpleNamespace(model_copy=lambda **kwargs: object())
  expected=object();service=SimpleNamespace(create_sale=AsyncMock(return_value=expected))
  self.assertIs(await create_sale(original,checkout_attempt='malformed old header',service=service,actor=object()),expected)
  service.create_sale.assert_awaited_once()
  self.assertIsNone(_entry.get());self.assertIsNone(_active.get())
 async def test_exception_and_nested_entry_restore_original_context(self):
  with entry_reference('native-sale',None,object()):
   prior=_entry.get()
   with self.assertRaises(RuntimeError):
    with entry_reference('split-capture','bad',object()):raise RuntimeError('synthetic')
   self.assertIs(_entry.get(),prior)
  self.assertIsNone(_entry.get());self.assertIsNone(_active.get())
 def test_command_projection_preserves_original_dto(self):
  class Native:
   def __init__(self,employee):self.employee_id=employee
   def model_copy(self,deep):return Native(self.employee_id)
  old=uuid4();current=uuid4();original=Native(old)
  actual=command_native(original,SimpleNamespace(actor_type='employee',employee=SimpleNamespace(id=current)))
  self.assertEqual(actual.employee_id,current);self.assertEqual(original.employee_id,old)
