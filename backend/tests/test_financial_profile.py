"""Pure FIN02 declaration tests: no app config, database or provider imports."""
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
import unittest

from app.core.financial_profile import (
    CONTRACT_VERSION, MAX_PROFILE_BYTES, MODE_NAMES, FinancialProfile,
    ProfileIdentity, ProfileValidationError, parse_profile, validate_for_target,
)


def declaration():
    return {
        "contract_version": CONTRACT_VERSION,
        "source_commit": "a" * 40,
        "application_code_manifest_sha256": "b" * 64,
        "artifact_manifest_sha256": "c" * 64,
        "runtime_lock_sha256": "d" * 64,
        "effective_public_keyring_sha256": "e" * 64,
        "schema_head": "p11aw_split_capture_receipt",
        "app_env": "production",
        "environment_class": "isolated-production-qualification",
        "modes": {name: "disabled" for name in MODE_NAMES},
        "capability_contract_sha256": {name: str(index) * 64 for index, name in enumerate(MODE_NAMES, 1)},
    }


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def identity(value):
    return ProfileIdentity(**{name: value[name] for name in ProfileIdentity.__dataclass_fields__})


class FinancialProfileTests(unittest.TestCase):
    def target(self, value, **overrides):
        options = {
            "expected_identity": identity(value), "expected_modes": dict(value["modes"]),
            "reviewed_contracts": dict(value["capability_contract_sha256"]),
            "supported_qualified_features": frozenset(),
        }
        options.update(overrides)
        return validate_for_target(encode(value), **options)

    def test_disabled_declaration_has_no_qualified_capabilities_or_activation(self):
        value = declaration()
        parsed = self.target(value)
        self.assertIsInstance(parsed, FinancialProfile)
        self.assertTrue(all(mode == "disabled" for _, mode in parsed.modes))
        self.assertFalse(hasattr(parsed, "authorized"))
        self.assertFalse(hasattr(parsed, "activation"))
        self.assertEqual(parsed.raw_sha256, hashlib.sha256(encode(value)).hexdigest())
        with self.assertRaises(FrozenInstanceError):
            parsed.identity.app_env = "test"
        with self.assertRaises(TypeError):
            parsed.modes[0] = (MODE_NAMES[0], "qualified")

    def test_qualification_requires_independent_supported_feature_boundary(self):
        value = declaration()
        for name in MODE_NAMES:
            with self.subTest(name=name):
                value["modes"] = {mode: "qualified" if mode == name else "disabled" for mode in MODE_NAMES}
                with self.assertRaisesRegex(ProfileValidationError, "supported capability"):
                    self.target(value)
                parsed = self.target(value, supported_qualified_features=frozenset({name}))
                self.assertEqual(dict(parsed.modes)[name], "qualified")
        # No invented dependency: disabling new capture does not by itself deny
        # a separately qualified return of a genuine historical capture.
        value["modes"] = {name: "disabled" for name in MODE_NAMES}
        value["modes"]["split_collection_refund_mode"] = "qualified"
        self.target(value, supported_qualified_features=frozenset({"split_collection_refund_mode"}))

    def test_every_exact_identity_drift_is_denied(self):
        value = declaration()
        alternatives = {
            "source_commit": "f" * 40, "application_code_manifest_sha256": "f" * 64,
            "artifact_manifest_sha256": "f" * 64, "runtime_lock_sha256": "f" * 64,
            "effective_public_keyring_sha256": "f" * 64, "schema_head": "p11av_split_capture",
            "environment_class": "production",
        }
        for field, alternate in alternatives.items():
            with self.subTest(field=field), self.assertRaisesRegex(ProfileValidationError, "target identity"):
                self.target(value, expected_identity=replace(identity(value), **{field: alternate}))
        real = declaration()
        real["environment_class"] = "production"
        with self.assertRaisesRegex(ProfileValidationError, "target identity"):
            self.target(real, expected_identity=identity(value))

    def test_modes_and_each_reviewed_contract_must_match_independent_inputs(self):
        value = declaration()
        for name in MODE_NAMES:
            with self.subTest(mode=name):
                modes = dict(value["modes"], **{name: "qualified"})
                with self.assertRaisesRegex(ProfileValidationError, "effective mode"):
                    self.target(value, expected_modes=modes, supported_qualified_features=frozenset({name}))
            with self.subTest(contract=name):
                contracts = dict(value["capability_contract_sha256"], **{name: "f" * 64})
                with self.assertRaisesRegex(ProfileValidationError, "capability contract mismatch"):
                    self.target(value, reviewed_contracts=contracts)

    def test_duplicate_keys_rejected_at_top_and_nested_levels(self):
        raw = encode(declaration())
        duplicate_top = b'{"app_env":"production",' + raw[1:]
        nested = raw.replace(b'"split_checkout_mode":"disabled"', b'"split_checkout_mode":"disabled","split_checkout_mode":"qualified"', 1)
        contracts = raw.replace(b'"split_checkout_mode":"' + b"1" * 64 + b'"', b'"split_checkout_mode":"' + b"1" * 64 + b'","split_checkout_mode":"' + b"2" * 64 + b'"', 1)
        for candidate in (duplicate_top, nested, contracts):
            with self.subTest(candidate=candidate[:30]), self.assertRaisesRegex(ProfileValidationError, "Duplicate"):
                parse_profile(candidate)

    def test_unknown_missing_and_secret_or_path_fields_fail_without_echo(self):
        for key in ("full_scope_review_sha256", "activation", "key_file", "provider_password"):
            value = declaration()
            value[key] = "/private/never-echo-this-credential"
            with self.subTest(key=key), self.assertRaises(ProfileValidationError) as error:
                parse_profile(encode(value))
            self.assertNotIn("never-echo", str(error.exception))
        for field in declaration():
            value = declaration()
            del value[field]
            with self.subTest(missing=field), self.assertRaises(ProfileValidationError):
                parse_profile(encode(value))
        for field in ("modes", "capability_contract_sha256"):
            for change in ("missing", "unknown"):
                value = declaration()
                if change == "missing":
                    value[field].pop(MODE_NAMES[0])
                else:
                    value[field]["unreviewed_mode"] = "disabled"
                with self.subTest(field=field, change=change), self.assertRaises(ProfileValidationError):
                    parse_profile(encode(value))

    def test_hash_commit_version_schema_and_environment_are_strict(self):
        invalid = {
            "contract_version": ["financial-profile-v2", None, {}],
            "source_commit": ["a" * 39, "a" * 41, "A" * 40, "a" * 40 + "\n", "refs/heads/main", None],
            "schema_head": ["../../private", "p11a\n", "a" * 64, "p11a,p11b", None],
            "app_env": ["test", "development", "Production", None],
            "environment_class": ["test", "prod", "production ", None, {}],
        }
        for name in ("application_code_manifest_sha256", "artifact_manifest_sha256", "runtime_lock_sha256", "effective_public_keyring_sha256"):
            invalid[name] = ["a" * 63, "a" * 65, "A" * 64, "g" * 64, "a" * 64 + "\n", None, True]
        for field, cases in invalid.items():
            for bad in cases:
                value = declaration()
                value[field] = bad
                with self.subTest(field=field, bad=bad), self.assertRaises(ProfileValidationError):
                    parse_profile(encode(value))
        for bad in ("test", "enabled", "QUALIFIED", None, True, 1, {}):
            value = declaration()
            value["modes"][MODE_NAMES[0]] = bad
            with self.subTest(mode=bad), self.assertRaises(ProfileValidationError):
                parse_profile(encode(value))
        for bad in ("a" * 63, "A" * 64, "x" * 64, None):
            value = declaration()
            value["capability_contract_sha256"][MODE_NAMES[0]] = bad
            with self.subTest(contract=bad), self.assertRaises(ProfileValidationError):
                parse_profile(encode(value))

    def test_bounded_bytes_json_depth_encoding_and_nonstandard_numbers(self):
        cases = [b"", b" " * (MAX_PROFILE_BYTES + 1), b"\xff", b"\xef\xbb\xbf{}",
                 b"null", b"[]", b"{}", b"{", b"{}{}", b' {"bad":NaN}',
                 b'{"bad":Infinity}', b'{"bad":-Infinity}', b'{"bad":1e999}',
                 b'{"bad":' + b"9" * 5000 + b"}", b"[" * 3000 + b"]" * 3000,
                 "{}", bytearray(b"{}"), None]
        for index, raw in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ProfileValidationError):
                parse_profile(raw)

    def test_raw_hash_binds_exact_bytes_without_json_order_substitution(self):
        value = declaration()
        first = parse_profile(encode(value))
        second = parse_profile(json.dumps(value, sort_keys=True, indent=2).encode())
        self.assertEqual(first.identity, second.identity)
        self.assertEqual(first.modes, second.modes)
        self.assertNotEqual(first.raw_sha256, second.raw_sha256)

    def test_invalid_trusted_inputs_do_not_fail_open(self):
        value = declaration()
        invalid = [
            {"expected_identity": None},
            {"expected_identity": replace(identity(value), app_env="test")},
            {"expected_modes": {}},
            {"expected_modes": {name: "test" for name in MODE_NAMES}},
            {"reviewed_contracts": {}},
            {"reviewed_contracts": {name: "unknown" for name in MODE_NAMES}},
            {"supported_qualified_features": set()},
            {"supported_qualified_features": frozenset({"unreviewed_mode"})},
        ]
        for options in invalid:
            with self.subTest(options=options), self.assertRaises(ProfileValidationError):
                self.target(value, **options)


if __name__ == "__main__":
    unittest.main()
