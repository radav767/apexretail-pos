"""Actual blocked writer must revalidate current opaque identity after Sale wait."""
import asyncio,unittest
from datetime import datetime,timezone
from fastapi import HTTPException
from sqlalchemy import select,text,update
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.models import Sale,PosSession,Device,InventoryMovement
from app.models.split_collection_refund import SplitCollectionRefund
from app.sales import split_collection_refunds as subject
from app.sales.split_collection_schema import SplitCollectionCreate
import test_phase11_split_collection_api as fixtures

class SplitCollectionAuthorityTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 post=fixtures.SplitCollectionAPITests.post
 stock=fixtures.SplitCollectionAPITests.stock
 count=fixtures.SplitCollectionAPITests.count

 async def blocked_change(self,change):
  body=await self.command();before=await self.stock();moves=await self.count(InventoryMovement);await self.db.commit()
  ready=asyncio.Event();worker_pid=None
  async def writer():
   nonlocal worker_pid
   async with AsyncSession(self.engine,expire_on_commit=False) as db:
    actor=await resolve_auth_actor(self.headers['Authorization'][7:],db);worker_pid=(await db.execute(text('SELECT pg_backend_pid()'))).scalar_one();ready.set()
    try:return await subject.create(db,actor,SplitCollectionCreate(**body))
    except Exception as error:await db.rollback();return error
  async with AsyncSession(self.engine) as locker:
   await locker.execute(select(Sale).where(Sale.id==self.orig).with_for_update());blocker=(await locker.execute(text('SELECT pg_backend_pid()'))).scalar_one();task=asyncio.create_task(writer())
   try:
    await asyncio.wait_for(ready.wait(),10)
    async def actually_blocked():
     async with AsyncSession(self.engine) as observer:
      for _ in range(100):
       if (await observer.execute(text('SELECT :blocker=ANY(pg_blocking_pids(:worker))'),{'blocker':blocker,'worker':worker_pid})).scalar_one():return True
       await asyncio.sleep(.03)
     return False
    self.assertTrue(await asyncio.wait_for(actually_blocked(),10),'Writer never waited on the actual source Sale owner')
    async with AsyncSession(self.engine) as changed:
     if change=='revoke':await changed.execute(update(PosSession).where(PosSession.id==self.sid).values(revoked_at=datetime.now(timezone.utc)))
     else:await changed.execute(update(Device).where(Device.id==self.did).values(assignment_revision=Device.assignment_revision+1))
     await changed.commit()
   except BaseException:
    task.cancel();await asyncio.gather(task,return_exceptions=True);raise
   finally:await locker.rollback()
   result=await asyncio.wait_for(task,20)
  self.assertIsInstance(result,HTTPException,str(result));self.assertEqual(result.status_code,401 if change=='revoke' else 403)
  self.assertEqual(await self.stock(),before);self.assertEqual(await self.count(InventoryMovement),moves);self.assertEqual(await self.count(SplitCollectionRefund),0)
 async def test_revoked_credential_after_actual_sale_wait_has_no_effect(self):await self.blocked_change('revoke')
 async def test_changed_register_revision_after_actual_sale_wait_has_no_effect(self):await self.blocked_change('revision')
