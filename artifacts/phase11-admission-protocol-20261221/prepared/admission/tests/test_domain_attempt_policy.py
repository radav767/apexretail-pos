import dataclasses,unittest
from uuid import uuid4
from app.sales.domain_attempt_policy import AttemptIdentity,VerifiedRetirement,require_successor,require_active_reference
class DomainAttemptPolicyTests(unittest.TestCase):
 def setUp(self):
  self.old=AttemptIdentity(uuid4(),uuid4(),uuid4(),'commerce-order',1,('tenant','user','owner'),'a'*64,'b'*64,3)
  self.proof=VerifiedRetirement(self.old,'f'*64,True,False)
  self.new=dataclasses.replace(self.old,attempt_id=uuid4(),generation=2,source_sha256='c'*64,source_version=4)
 def test_same_native_fp_changed_source_requires_distinct_attempt_reference(self):
  require_successor(self.proof,self.new)
  with self.assertRaises(ValueError):require_active_reference(self.new,self.old.attempt_id)
  require_active_reference(self.new,self.new.attempt_id)
 def test_native_uuid_domain_actor_and_generation_cannot_be_replaced(self):
  for change in [{'native_id':uuid4()},{'source_id':uuid4()},{'actor_scope':('other',)},{'generation':3},{'attempt_id':self.old.attempt_id}]:
   with self.subTest(change=change),self.assertRaises(ValueError):require_successor(self.proof,dataclasses.replace(self.new,**change))
 def test_committed_or_permanent_legacy_capture_identity_never_reopens(self):
  for proof in [dataclasses.replace(self.proof,no_financial_commit=False),dataclasses.replace(self.proof,permanent_native_fence=True),dataclasses.replace(self.proof,attempt=dataclasses.replace(self.old,purpose='legacy-online')),dataclasses.replace(self.proof,attempt=dataclasses.replace(self.old,purpose='split-capture'))]:
   with self.assertRaises(ValueError):require_successor(proof,self.new)
 def test_explicit_successor_after_verified_retirement_can_preserve_identical_body(self):
  require_successor(self.proof,dataclasses.replace(self.old,attempt_id=uuid4(),generation=2))
  with self.assertRaises(ValueError):require_successor(self.proof,dataclasses.replace(self.new,source_version=2))
