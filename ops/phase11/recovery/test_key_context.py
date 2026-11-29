"""Public-only negative/native-rejection tests. Never generate private keys."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from key_context import prepare
from public_recipient import inspect_public,PublicRecipientError
from test_public_recipient import armor,cert
class KeyContextTests(unittest.TestCase):
 def test_mismatch_and_old_identity_stop_before_context_creation(self):
  raw=armor(cert());f=inspect_public(raw)
  with tempfile.TemporaryDirectory(prefix='apex-phase11-public-test-suite-') as root:
   target=Path(root)/'new'
   with self.assertRaises(PublicRecipientError):prepare(raw,'0'*40,f['encryption_fingerprint'],f['public_export_sha256'],target,True)
   self.assertFalse(target.exists())
   with patch('key_context.OLD_RECIPIENTS',{f['primary_fingerprint']}),self.assertRaises(PublicRecipientError):prepare(raw,f['primary_fingerprint'],f['encryption_fingerprint'],f['public_export_sha256'],target,True)
   self.assertFalse(target.exists())
 def test_existing_and_escaping_contexts_are_never_overwritten(self):
  raw=armor(cert());f=inspect_public(raw)
  with tempfile.TemporaryDirectory(prefix='apex-phase11-public-test-suite-') as root:
   existing=Path(root)/'existing';existing.mkdir();marker=existing/'preserved';marker.write_text('unchanged')
   for target in [existing,Path(root)/'..'/'escape']:
    with self.assertRaises(PublicRecipientError):prepare(raw,f['primary_fingerprint'],f['encryption_fingerprint'],f['public_export_sha256'],target,True)
   self.assertEqual(marker.read_text(),'unchanged')
 def test_native_gpg_rejects_structural_fixture_without_valid_signatures(self):
  raw=armor(cert());f=inspect_public(raw)
  with tempfile.TemporaryDirectory(prefix='apex-phase11-public-test-suite-') as root:
   target=Path(root)/'rejected'
   with self.assertRaises(PublicRecipientError):prepare(raw,f['primary_fingerprint'],f['encryption_fingerprint'],f['public_export_sha256'],target,True)
   self.assertFalse((target/'public-context.json').exists())
   keys=target/'private-keys-v1.d';self.assertFalse(keys.exists() and any(keys.iterdir()))
if __name__=='__main__':unittest.main()
