"""Narrowed profile policy tests; no production connections or role alterations."""
import unittest
from permission_profile import function_signature,runtime_dml,ProfileError
class ProfilePolicyTests(unittest.TestCase):
 def test_version_table_is_read_only_but_business_dml_preserved(self):
  original={'name':'sales','effective':dict.fromkeys(['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'],True)}
  self.assertEqual(runtime_dml(original,'narrow'),dict.fromkeys(['SELECT','INSERT','UPDATE','DELETE'],True))
  self.assertEqual(runtime_dml({**original,'name':'alembic_version'},'narrow'),{'SELECT':True})
 def test_function_identifiers_reject_sql_injection_and_unknown_types(self):
  for name in ['safe(); DROP TABLE sales','public.safe(text);--','other.safe()','safe(unknown)','safe(text,integer);select 1']:
   with self.subTest(name=name),self.assertRaises(ProfileError):function_signature(name)
  for name in ['reject_expense_mutation()','public.gen_random_uuid()','digest(bytea,text)','armor(bytea,text[],text[])']:self.assertIsNotNone(function_signature(name))
if __name__=='__main__':unittest.main()
