"""Prepared isolated SQL/service cases, NOT production-policy qualification."""
import unittest
from uuid import uuid4
from fastapi import HTTPException
from app.auth.dependencies import resolve_auth_actor
from app.sales import checkout_admission_v2 as subject, split_capture
from app.sales.schema import SaleCreate
from app.sales.commands import fingerprint
from app.sales.split_capture_proof import canonical,digest
import test_phase11_split_capture_saved_read as fixtures
import test_phase11_checkout_abandonment as source
class AttemptPostgresTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SavedCaptureReadTests.asyncSetUp
 cleanup=fixtures.SavedCaptureReadTests.cleanup
 request=fixtures.SavedCaptureReadTests.request
 reviewed=fixtures.SavedCaptureReadTests.reviewed
 stock=fixtures.SavedCaptureReadTests.stock
 counts=fixtures.SavedCaptureReadTests.counts
 open_shift=fixtures.SavedCaptureReadTests.open_shift
 wire=source.CheckoutAbandonmentTests.wire
 async def inputs(self):
  raw,_,_,_=await self.wire();native=SaleCreate.model_validate(raw);native.employee_id=self.e
  actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],self.db)
  async def current(db,data):
   fresh=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)
   return await split_capture.current(db,fresh,data)
  async def derive(db,data):return subject.SourceDescriptor('legacy-online',data.client_sale_id,1,digest(canonical(data)),fingerprint(data),command_branch_id=data.branch_id,command_device_id=data.device_id,command_assignment_revision=data.assignment_revision)
  async def qualified(db):return subject.QualifiedPolicy('a'*64,True)
  return native,current,derive,qualified
 async def test_exact_attempt_retry_and_other_uuid_actor_slot_denial_preserve_stock(self):
  native,current,derive,qualified=await self.inputs();attempt=uuid4();projection=digest(canonical(native))
  first=await subject.admit(self.db,native,projection,attempt_id=attempt,current=current,derive=derive,qualified=qualified)
  again=await subject.admit(self.db,native,projection,attempt_id=attempt,current=current,derive=derive,qualified=qualified)
  self.assertEqual(first,again);self.assertEqual(first['attempt_id'],str(attempt));self.assertEqual(first['generation'],1)
  second=native.model_copy(update={'client_sale_id':uuid4()})
  with self.assertRaises(HTTPException) as denied:await subject.admit(self.db,second,digest(canonical(second)),attempt_id=uuid4(),current=current,derive=derive,qualified=qualified)
  self.assertEqual(denied.exception.status_code,409);self.assertEqual(await self.stock(),100)
 async def test_wrong_attempt_cannot_adopt_identical_native_fingerprint(self):
  native,current,derive,qualified=await self.inputs();attempt=uuid4()
  await subject.admit(self.db,native,digest(canonical(native)),attempt_id=attempt,current=current,derive=derive,qualified=qualified)
  authority=await current(self.db,native);src=await derive(self.db,native);policy=await qualified(self.db)
  with self.assertRaises(HTTPException) as denied:await subject.assert_admitted(self.db,native,authority,src,policy,uuid4())
  self.assertEqual(denied.exception.status_code,409)
  await subject.assert_admitted(self.db,native,authority,src,policy,attempt)
  self.assertEqual(await self.stock(),100)
