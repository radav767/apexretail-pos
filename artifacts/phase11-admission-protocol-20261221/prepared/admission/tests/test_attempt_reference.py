"""Pure writer reference cases; no runtime/financial acceptance claim."""
import asyncio,unittest
from uuid import uuid4
from unittest.mock import AsyncMock,patch
from types import SimpleNamespace
from app.sales.checkout_admission_v2 import assert_admitted,QualifiedPolicy,SourceDescriptor
from fastapi import HTTPException
class AttemptReferenceTests(unittest.IsolatedAsyncioTestCase):
 async def test_missing_reference_cannot_infer_current_row_from_native_fingerprint(self):
  native=SimpleNamespace(client_sale_id=uuid4())
  db=SimpleNamespace(execute=AsyncMock())
  with self.assertRaises(HTTPException) as error:
   await assert_admitted(db,native,{},None,QualifiedPolicy('a'*64,True),None)
  self.assertEqual(error.exception.status_code,409);db.execute.assert_not_awaited()
 async def test_missing_trusted_policy_is_not_disabled_fallback(self):
  db=SimpleNamespace(execute=AsyncMock())
  with self.assertRaises(HTTPException) as error:
   await assert_admitted(db,SimpleNamespace(),{},None,None,uuid4())
  self.assertEqual(error.exception.status_code,503);db.execute.assert_not_awaited()
