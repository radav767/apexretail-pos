"""Exercise unchanged real SplitRepository.begin_command around review hook."""
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy.sql.elements import TextClause
from app.sales.repository import SalesRepository
from app.sales.split_capture_review import ReviewRepository
from app.sales.split_schema import SplitSaleCreate

class ReviewSplitWrapperTests(unittest.IsolatedAsyncioTestCase):
 def fixture(self,collision=False):
  ids=[UUID(int=9),UUID(int=2)]
  events=[]
  async def execute(statement,*args,**kwargs):
   if isinstance(statement,TextClause):events.append(args[0]['key'])
   else:events.append('check-existing-tender')
   return SimpleNamespace(first=lambda: ('existing',) if collision and not isinstance(statement,TextClause) else None)
  real=SimpleNamespace(no_autoflush=nullcontext(),execute=execute)
  repo=ReviewRepository(real,object())
  data=SplitSaleCreate.model_construct(tenders=[SimpleNamespace(id=key) for key in ids])
  return repo,data,events,ids
 async def test_review_retains_stable_tender_mutex_order_and_collision_probe(self):
  repo,data,events,ids=self.fixture();actor=object();proof=object()
  with patch('app.sales.commands.begin_review',new_callable=AsyncMock,return_value=(None,proof)) as native,patch('app.sales.split.require_test_mode',side_effect=lambda:events.append('mode')):
   self.assertEqual(await repo.begin_command(data,actor),(None,proof))
   native.assert_awaited_once_with(repo.db,data,actor)
  self.assertEqual(events,['mode',*[f'sale-tender:{key}' for key in sorted(ids,key=str)],'check-existing-tender'])
  self.assertIs(repo.command_actor,actor);self.assertIs(repo.checkout_command,data)
 async def test_review_existing_tender_denies_after_exact_original_locks(self):
  repo,data,events,ids=self.fixture(collision=True)
  with patch('app.sales.commands.begin_review',new_callable=AsyncMock,return_value=(None,{})),patch('app.sales.split.require_test_mode'):
   with self.assertRaises(HTTPException) as denied:await repo.begin_command(data,object())
  self.assertEqual(denied.exception.status_code,409)
  self.assertEqual(events,[*[f'sale-tender:{key}' for key in sorted(ids,key=str)],'check-existing-tender'])
 async def test_review_disabled_mode_denies_before_tender_locks(self):
  repo,data,events,_=self.fixture()
  with patch('app.sales.commands.begin_review',new_callable=AsyncMock,return_value=(None,{})),patch('app.sales.split.require_test_mode',side_effect=HTTPException(503,'disabled')):
   with self.assertRaises(HTTPException) as denied:await repo.begin_command(data,object())
  self.assertEqual(denied.exception.status_code,503);self.assertEqual(events,[])
 async def test_legitimate_committed_replay_keeps_existing_early_return(self):
  repo,data,events,_=self.fixture();saved=object()
  with patch('app.sales.commands.begin_review',new_callable=AsyncMock,return_value=(saved,None)),patch('app.sales.split.require_test_mode') as mode:
   self.assertEqual(await repo.begin_command(data,object()),(saved,None))
   mode.assert_not_called()
  self.assertEqual(events,[])
 async def test_real_native_repository_always_uses_financial_begin(self):
  db=object();data=object();actor=object();repo=SalesRepository(db)
  with patch('app.sales.commands.begin',new_callable=AsyncMock,return_value=(None,{})) as native,patch('app.sales.commands.begin_review',new_callable=AsyncMock) as review:
   await repo.begin_command(data,actor)
   native.assert_awaited_once_with(db,data,actor);review.assert_not_awaited()
  self.assertIs(repo.checkout_command,data);self.assertIs(repo.command_actor,actor)
