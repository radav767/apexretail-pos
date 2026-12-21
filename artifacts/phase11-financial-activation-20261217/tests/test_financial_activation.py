"""Pure/filesystem public synthetic fixtures. No settings, DB or credentials."""
from dataclasses import asdict, replace, FrozenInstanceError
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app.core.financial_profile import ProfileIdentity, MODE_NAMES, ProfileValidationError
from app.core import financial_activation as subject


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.identity = ProfileIdentity('a'*40, 'b'*64, 'c'*64, 'd'*64, 'e'*64,
            'p11ay_checkout_abandonment', 'production', 'isolated-production-qualification')
        self.modes = {name: 'disabled' for name in MODE_NAMES}
        self.modes['split_checkout_mode'] = 'qualified'
        self.contracts = {name: 'f'*64 for name in MODE_NAMES}
        value = {'contract_version': 'financial-profile-v1', **asdict(self.identity),
                 'modes': self.modes, 'capability_contract_sha256': self.contracts}
        self.profile = json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
        self.target = subject.ActivationTarget('1'*64, '2'*64, '3'*64, '4'*64, True)
        self.raw = subject.activation_projection(hashlib.sha256(self.profile).hexdigest(), self.identity, self.target)
        self.kw = dict(expected_sha256=hashlib.sha256(self.raw).hexdigest(), profile_raw=self.profile,
            expected_identity=self.identity, expected_modes=self.modes, reviewed_contracts=self.contracts,
            supported_qualified_features=frozenset({'split_checkout_mode'}), target=self.target)

    def test_positive_exact_projection_and_immutable_descriptor(self):
        result = subject.validate_activation(self.raw, **self.kw)
        self.assertEqual(result.qualified_features, ('split_checkout_mode',))
        self.assertEqual(result.profile_sha256, hashlib.sha256(self.profile).hexdigest())
        self.assertEqual(result.target, self.target)
        with self.assertRaises(FrozenInstanceError):
            result.activation_sha256 = '0'*64

    def test_duplicate_unknown_missing_noncanonical_and_resource_inputs_deny(self):
        obj = json.loads(self.raw)
        invalid = [b'{', b'\xff', self.raw+b' ', b'{}', b'a'*(subject.MAX_ACTIVATION_BYTES+1),
                   b'{"synthetic":true,"synthetic":true}', b'{"synthetic":NaN}',
                   b'{"synthetic":'+b'9'*5000+b'}', b'{"synthetic":1e999}']
        for change in [lambda v:v.update(unknown='x'), lambda v:v.pop('target_sha256'),
                       lambda v:v.update(synthetic=1), lambda v:v.update(contract_version='unknown')]:
            copy = dict(obj)
            change(copy)
            invalid.append(json.dumps(copy).encode())
        for raw in invalid:
            with self.subTest(size=len(raw)), self.assertRaises(subject.ActivationError):
                subject.validate_activation(raw, **self.kw)

    def test_independent_drift_contract_and_unsupported_feature_deny(self):
        changes = [dict(expected_sha256='0'*64), dict(target=replace(self.target, target_sha256='0'*64)),
            dict(target=replace(self.target, plan_sha256='0'*64)),
            dict(target=replace(self.target, full_scope_review_sha256='0'*64)),
            dict(target=replace(self.target, effective_configuration_sha256='0'*64)),
            dict(expected_identity=replace(self.identity, schema_head='different_head')),
            dict(expected_identity=replace(self.identity, effective_public_keyring_sha256='0'*64)),
            dict(expected_modes={name:'disabled' for name in MODE_NAMES}),
            dict(reviewed_contracts={name:'0'*64 for name in MODE_NAMES}),
            dict(supported_qualified_features=frozenset())]
        for change in changes:
            with self.subTest(fields=tuple(change)), self.assertRaises((subject.ActivationError, ProfileValidationError)):
                subject.validate_activation(self.raw, **{**self.kw, **change})

    def test_isolated_cannot_be_promoted_to_production_and_test_environment_denies(self):
        for change in [dict(target=replace(self.target, synthetic=False)),
                       dict(expected_identity=replace(self.identity, environment_class='production')),
                       dict(expected_identity=replace(self.identity, app_env='test'))]:
            with self.assertRaises((subject.ActivationError, ProfileValidationError)):
                subject.validate_activation(self.raw, **{**self.kw, **change})

    def fixture(self):
        if os.geteuid() != 0:
            self.skipTest('Actual root-custody fixture requires coordinator root execution')
        home = tempfile.TemporaryDirectory(prefix='apex-public-activation-')
        self.addCleanup(home.cleanup)
        directory = Path(home.name)
        path = directory/'activation.json'
        path.write_bytes(self.raw)
        path.chmod(0o444)
        return directory, path

    def test_actual_root_owned_readonly_file_in_isolated_tmp(self):
        _, path = self.fixture()
        self.assertEqual(subject.read_activation(str(path), **self.kw), subject.validate_activation(self.raw, **self.kw))

    def test_writable_file_or_parent_and_symlinks_deny(self):
        directory, path = self.fixture()
        path.chmod(0o644)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(path), **self.kw)
        path.chmod(0o444)
        directory.chmod(0o777)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(path), **self.kw)
        directory.chmod(0o700)
        linked = directory/'linked.json'
        linked.symlink_to(path)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(linked), **self.kw)
        alias = directory/'alias'
        alias.symlink_to(directory, target_is_directory=True)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(alias/'activation.json'), **self.kw)

    def test_fifo_directory_hardlink_and_oversize_deny(self):
        directory, path = self.fixture()
        fifo = directory/'fifo'
        os.mkfifo(fifo)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(fifo), **self.kw)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(directory), **self.kw)
        linked = directory/'hardlink'
        os.link(path, linked)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(path), **self.kw)
        linked.unlink()
        path.chmod(0o600)
        path.write_bytes(b'a'*(subject.MAX_ACTIVATION_BYTES+1))
        path.chmod(0o444)
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(path), **self.kw)

    def test_invalid_paths_missing_file_and_production_tmp_exception_deny(self):
        _, path = self.fixture()
        for value in ['relative', str(path.parent/'missing'), str(path.parent)+'/../activation.json',
                      str(path.parent)+'//activation.json', str(path)+'\x00secret']:
            with self.assertRaises(subject.ActivationError) as error:
                subject.read_activation(value, **self.kw)
            self.assertNotIn(value, str(error.exception))
        production = {**self.kw, 'expected_identity': replace(self.identity, environment_class='production'),
                      'target': replace(self.target, synthetic=False)}
        with self.assertRaises(subject.ActivationError):subject.read_activation(str(path), **production)

    def test_wrong_owner_and_change_during_read_deny(self):
        _, path = self.fixture()
        original = subject.os.fstat
        def wrong_owner(fd):
            info = original(fd)
            values = list(info)
            values[4] = 12345
            return os.stat_result(values)
        with patch.object(subject.os, 'fstat', wrong_owner), self.assertRaises(subject.ActivationError):
            subject.read_activation(str(path), **self.kw)
        read = subject.os.read
        def changed(fd, count):
            data = read(fd, count)
            if data:
                path.chmod(0o644)
            return data
        with patch.object(subject.os, 'read', changed), self.assertRaises(subject.ActivationError):
            subject.read_activation(str(path), **self.kw)


if __name__ == '__main__':
    unittest.main()
