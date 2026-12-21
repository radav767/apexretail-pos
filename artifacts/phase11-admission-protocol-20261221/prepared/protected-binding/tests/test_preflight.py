import os,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
import financial_release_binding as s

class BindingTests(unittest.TestCase):
    def test_absent_observers_deny_before_any_plan_or_file_access(self):
        with self.assertRaises(s.BindingError):s.preflight_financial_binding({},'/unused',False,load=None,protected=None)
    def test_actual_schema_observer_is_required_not_caller_head(self):
        recheck=Mock();b=s.ReleaseBinding(recheck,lambda:{'revision':'old'},'new')
        with self.assertRaises(s.BindingError):b.verify_actual_schema('new')
        recheck.assert_not_called()
    def test_valid_schema_rechecks_runtime(self):
        recheck=Mock();b=s.ReleaseBinding(recheck,lambda:{'revision':'new'},'new')
        b.verify_actual_schema('new');recheck.assert_called_once_with()
    def test_runtime_failure_after_schema_is_not_swallowed(self):
        b=s.ReleaseBinding(Mock(side_effect=s.BindingError()),lambda:{'revision':'new'},'new')
        with self.assertRaises(s.BindingError):b.verify_actual_schema('new')
    def test_public_reader_regular_bytes_symlink_and_bound(self):
        if os.geteuid()!=0:self.skipTest('actual root-custody reader requires root')
        with tempfile.TemporaryDirectory(prefix='phase11-preflight-reader-') as d:
            root=Path(d);p=root/'public';p.write_bytes(b'public');p.chmod(0o644)
            self.assertEqual(s.read_public(p,isolated=True),b'public')
            with self.assertRaises(s.BindingError):s.read_public(p,isolated=True,limit=2)
            link=root/'link';link.symlink_to(p)
            with self.assertRaises(OSError):s.read_public(link,isolated=True)
            p.chmod(0o666)
            with self.assertRaises(s.BindingError):s.read_public(p,isolated=True)
            with self.assertRaises(s.BindingError):s.read_public(root,isolated=True)

if __name__=='__main__':unittest.main()
