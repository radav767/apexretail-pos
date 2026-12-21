"""Original nullable attribution stays distinct from resolved command context."""
import unittest
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch
from fastapi import HTTPException
from app.sales.checkout_admission_v2 import SourceDescriptor,QualifiedPolicy,original,command_scope

class CommandAttributionTests(unittest.TestCase):
 def setUp(self):
  company,actor,branch,device=uuid4(),uuid4(),uuid4(),uuid4()
  self.native=SimpleNamespace(company_id=company,branch_id=branch,device_id=device,assignment_revision=None)
  self.authority={'actor_type':'user','actor_id':actor}
  self.source=SourceDescriptor('commerce-order',uuid4(),3,'b'*64,'a'*64,source_command_sha256='c'*64,command_branch_id=branch,command_device_id=device,command_assignment_revision=7)
  self.row=SimpleNamespace(company_id=company,actor_type='user',actor_id=actor,branch_id=branch,device_id=device,assignment_revision=None,purpose=self.source.kind,source_id=self.source.source_id,source_version=3,source_sha256='b'*64,native_fingerprint='a'*64,original_queue_sha256=None,original_queue_payload_sha256=None,command_branch_id=branch,command_device_id=device,command_assignment_revision=7,source_command_sha256='c'*64,profile_sha256='d'*64)
 def test_nullable_original_revision_does_not_become_effective_revision(self):
  with patch('app.sales.checkout_admission_v2.fingerprint',return_value='a'*64):
   original(self.row,self.native,self.authority,self.source,QualifiedPolicy('d'*64,True))
   self.assertIsNone(self.native.assignment_revision)
   self.row.command_assignment_revision=8
   with self.assertRaises(HTTPException):original(self.row,self.native,self.authority,self.source,QualifiedPolicy('d'*64,True))
 def test_source_command_hash_cannot_change_at_same_native_fingerprint(self):
  self.row.source_command_sha256='e'*64
  with patch('app.sales.checkout_admission_v2.fingerprint',return_value='a'*64),self.assertRaises(HTTPException):original(self.row,self.native,self.authority,self.source,QualifiedPolicy('d'*64,True))
 def test_actual_historical_null_command_revision_remains_null(self):
  from dataclasses import replace
  self.assertIsNone(command_scope(replace(self.source,command_assignment_revision=None))[2])
  with self.assertRaises(HTTPException):command_scope(replace(self.source,command_assignment_revision=True))
