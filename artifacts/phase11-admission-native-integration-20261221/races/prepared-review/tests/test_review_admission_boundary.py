"""Narrow nonpersisting review boundary; no financial or provider acceptance."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from sqlalchemy import text
from fastapi import HTTPException
from app.sales import commands
from app.sales.split_capture_review import ReviewDB,ReviewRepository

class ReviewAdmissionBoundaryTests(unittest.IsolatedAsyncioTestCase):
 async def test_real_duck_and_subclass_cannot_select_review_begin(self):
  class Derived(ReviewDB):pass
  with patch.object(commands,'_begin',new_callable=AsyncMock) as inner:
   for db in [object(),SimpleNamespace(real=object()),Derived(object())]:
    with self.subTest(kind=type(db).__name__),self.assertRaises(HTTPException):
     await commands.begin_review(db,object(),object())
   inner.assert_not_awaited()
 async def test_exact_review_entry_keeps_same_shared_auth_and_replay_pipeline(self):
  db=ReviewDB(object());data=object();actor=object();result=object()
  with patch.object(commands,'_begin',new_callable=AsyncMock,return_value=result) as inner:
   self.assertIs(await commands.begin_review(db,data,actor),result)
   inner.assert_awaited_once_with(db,data,actor,enforce_admission=False)
 async def test_native_entry_always_requests_admission_even_with_review_named_client_attribute(self):
  db=object();data=SimpleNamespace(review=True,enforce_admission=False);actor=object()
  with patch.object(commands,'_begin',new_callable=AsyncMock) as inner:
   await commands.begin(db,data,actor)
   inner.assert_awaited_once_with(db,data,actor,enforce_admission=True)
 async def test_review_facade_refuses_writes_commit_flush_and_protected_raw_queries(self):
  real=SimpleNamespace(execute=AsyncMock(),commit=AsyncMock(),flush=AsyncMock())
  db=ReviewDB(real)
  for operation in [lambda:db.execute(text('INSERT INTO sales DEFAULT VALUES')),lambda:db.execute(text('SELECT checkout_protocol_required()')),lambda:db.commit(),lambda:db.flush()]:
   with self.assertRaises(HTTPException):await operation()
  with self.assertRaises(HTTPException):db.add(object())
  real.execute.assert_not_awaited();real.commit.assert_not_awaited();real.flush.assert_not_awaited()
