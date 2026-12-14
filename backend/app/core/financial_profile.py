"""Strict nonsecret FIN02 declarations; validation never authorizes posting.

The protected release workflow must supply independently verified identities,
reviewed capability contracts and supported features. This module deliberately
does not read environment variables, files, application settings or databases.
It cannot activate a profile, qualify a feature or satisfy a release gate.
"""
from dataclasses import dataclass
import hashlib
import json
import re
from typing import Mapping


CONTRACT_VERSION = "financial-profile-v1"
MAX_PROFILE_BYTES = 16_384
MODE_NAMES = (
    "split_checkout_mode",
    "collection_refund_mode",
    "split_collection_refund_mode",
    "purchase_terms_mode",
    "quotation_pricing_mode",
)
ENVIRONMENT_CLASSES = frozenset({"isolated-production-qualification", "production"})
IDENTITY_FIELDS = (
    "source_commit",
    "application_code_manifest_sha256",
    "artifact_manifest_sha256",
    "runtime_lock_sha256",
    "effective_public_keyring_sha256",
    "schema_head",
    "app_env",
    "environment_class",
)
_KEYS = frozenset(("contract_version", *IDENTITY_FIELDS, "modes", "capability_contract_sha256"))
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_SCHEMA = re.compile(r"[a-z][a-z0-9_]{0,62}\Z", re.ASCII)


class ProfileValidationError(ValueError):
    """Bounded reasons contain no supplied values, secrets or filesystem paths."""


@dataclass(frozen=True)
class ProfileIdentity:
    source_commit: str
    application_code_manifest_sha256: str
    artifact_manifest_sha256: str
    runtime_lock_sha256: str
    effective_public_keyring_sha256: str
    schema_head: str
    app_env: str
    environment_class: str


@dataclass(frozen=True)
class FinancialProfile:
    identity: ProfileIdentity
    # Tuples prevent a caller mutating a validated declaration through a dict.
    modes: tuple[tuple[str, str], ...]
    capability_contract_sha256: tuple[tuple[str, str], ...]
    raw_sha256: str


def _fail(reason: str):
    raise ProfileValidationError(reason)


def _exact_keys(value, keys, reason):
    if type(value) is not dict or set(value) != set(keys):
        _fail(reason)


def _digest(value):
    return type(value) is str and _SHA256.fullmatch(value) is not None


def _identity(value):
    _exact_keys(value, IDENTITY_FIELDS, "Invalid profile identity fields")
    if type(value["source_commit"]) is not str or not _COMMIT.fullmatch(value["source_commit"]):
        _fail("Invalid profile source identity")
    for key in IDENTITY_FIELDS[1:5]:
        if not _digest(value[key]):
            _fail("Invalid profile digest identity")
    if type(value["schema_head"]) is not str or not _SCHEMA.fullmatch(value["schema_head"]):
        _fail("Invalid profile schema identity")
    if value["app_env"] != "production" or type(value["app_env"]) is not str:
        _fail("Profile requires production application environment")
    if type(value["environment_class"]) is not str or value["environment_class"] not in ENVIRONMENT_CLASSES:
        _fail("Invalid profile environment class")
    return ProfileIdentity(**value)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail("Duplicate profile field")
        result[key] = value
    return result


def _reject_constant(_value):
    _fail("Nonstandard profile JSON value")


def _reject_number(_value):
    # This version contains strings/objects only, never numeric policy flags.
    _fail("Unexpected numeric profile value")


def parse_profile(raw: bytes) -> FinancialProfile:
    """Parse exact bounded UTF-8 bytes, retaining their exact content identity.

    Unknown keys include path, credential, transport and activation fields: none
    belongs in this declaration. A caller needing file custody must validate it
    through the existing protected workflow before passing bytes here.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_PROFILE_BYTES:
        _fail("Invalid profile byte bounds")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_constant=_reject_constant, parse_int=_reject_number,
                           parse_float=_reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        _fail("Invalid profile JSON")
    _exact_keys(value, _KEYS, "Invalid profile fields")
    if value["contract_version"] != CONTRACT_VERSION:
        _fail("Unsupported profile contract")
    identity = _identity({key: value[key] for key in IDENTITY_FIELDS})
    _exact_keys(value["modes"], MODE_NAMES, "Invalid profile mode fields")
    _exact_keys(value["capability_contract_sha256"], MODE_NAMES, "Invalid capability contract fields")
    for name in MODE_NAMES:
        if type(value["modes"][name]) is not str or value["modes"][name] not in {"disabled", "qualified"}:
            _fail("Invalid profile mode")
        if not _digest(value["capability_contract_sha256"][name]):
            _fail("Invalid capability contract digest")
    return FinancialProfile(identity,
                            tuple((name, value["modes"][name]) for name in MODE_NAMES),
                            tuple((name, value["capability_contract_sha256"][name]) for name in MODE_NAMES),
                            hashlib.sha256(raw).hexdigest())


def validate_for_target(
    raw: bytes, *, expected_identity: ProfileIdentity,
    expected_modes: Mapping[str, str], reviewed_contracts: Mapping[str, str],
    supported_qualified_features: frozenset[str],
) -> FinancialProfile:
    """Compare declaration with independent trusted facts; do not activate it.

    The caller must derive these facts from verified deployed bytes/config and
    reviewed bounded capability evidence, never from the declaration itself.
    Exact environment-class equality prevents isolated receipts being promoted
    to production. Target/database custody and full-scope acceptance remain the
    protected workflow's separate gates.
    """
    profile = parse_profile(raw)
    if type(expected_identity) is not ProfileIdentity:
        _fail("Invalid expected profile identity")
    trusted_identity = _identity({key: getattr(expected_identity, key) for key in IDENTITY_FIELDS})
    if profile.identity != trusted_identity:
        _fail("Profile target identity mismatch")
    if not isinstance(expected_modes, Mapping) or set(expected_modes) != set(MODE_NAMES):
        _fail("Invalid expected mode configuration")
    if any(type(value) is not str or value not in {"disabled", "qualified"} for value in expected_modes.values()):
        _fail("Invalid expected mode configuration")
    if dict(profile.modes) != dict(expected_modes):
        _fail("Profile effective mode mismatch")
    if not isinstance(reviewed_contracts, Mapping) or set(reviewed_contracts) != set(MODE_NAMES):
        _fail("Invalid reviewed capability contracts")
    if any(not _digest(value) for value in reviewed_contracts.values()):
        _fail("Invalid reviewed capability contracts")
    if dict(profile.capability_contract_sha256) != dict(reviewed_contracts):
        _fail("Profile capability contract mismatch")
    if type(supported_qualified_features) is not frozenset or not supported_qualified_features <= frozenset(MODE_NAMES):
        _fail("Invalid supported capability boundary")
    if any(mode == "qualified" and name not in supported_qualified_features for name, mode in profile.modes):
        _fail("Profile exceeds supported capability boundary")
    return profile
