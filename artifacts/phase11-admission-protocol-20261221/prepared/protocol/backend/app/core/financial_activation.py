"""Protected FIN02 evidence reader, not a posting or deployment authorization.

No settings, credentials, DB or provider access. Callers supply independently
verified facts. Financial writers/proofs remain closed until separately qualified.
"""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import stat
from typing import Mapping
from .financial_profile import ProfileIdentity, validate_for_target

MAX_ACTIVATION_BYTES = 16_384
VERSION = 'financial-activation-v1'
_SHA = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)


class ActivationError(ValueError):
    """Messages deliberately contain no supplied path, value or secret."""


@dataclass(frozen=True)
class ActivationTarget:
    target_sha256: str
    effective_configuration_sha256: str
    plan_sha256: str
    full_scope_review_sha256: str
    synthetic: bool


@dataclass(frozen=True)
class QualifiedPolicy:
    """Validated immutable evidence descriptor; never a standalone writer grant."""
    profile_sha256: str
    activation_sha256: str
    identity: ProfileIdentity
    target: ActivationTarget
    qualified_features: tuple[str, ...]


def _digest(value):
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise ActivationError('Invalid independently pinned identity')
    return value


def activation_projection(profile_sha256: str, identity: ProfileIdentity, target: ActivationTarget) -> bytes:
    """Deterministic owner-workflow projection; does not attest review contents.

    The protected workflow must first validate genuine full-scope/recovery and
    review receipts. A synthetic projection cannot satisfy those release gates.
    """
    _digest(profile_sha256)
    if type(identity) is not ProfileIdentity or type(target) is not ActivationTarget:
        raise ActivationError('Invalid trusted activation target')
    for value in (target.target_sha256, target.effective_configuration_sha256,
                  target.plan_sha256, target.full_scope_review_sha256):
        _digest(value)
    if type(target.synthetic) is not bool or identity.environment_class not in {'production', 'isolated-production-qualification'}:
        raise ActivationError('Invalid activation environment')
    if target.synthetic is not (identity.environment_class == 'isolated-production-qualification'):
        raise ActivationError('Activation environment mismatch')
    value = {'contract_version': VERSION, 'financial_profile_sha256': profile_sha256,
             'environment_class': identity.environment_class,
             'target_sha256': target.target_sha256,
             'effective_configuration_sha256': target.effective_configuration_sha256,
             'plan_sha256': target.plan_sha256, 'full_scope_review_sha256': target.full_scope_review_sha256,
             'synthetic': target.synthetic}
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _pairs(pairs):
    value = {}
    for name, item in pairs:
        if name in value:
            raise ActivationError('Duplicate activation field')
        value[name] = item
    return value


def _constant(_value):
    raise ActivationError('Invalid activation JSON value')


def validate_activation(raw: bytes, *, expected_sha256: str, profile_raw: bytes,
                        expected_identity: ProfileIdentity, expected_modes: Mapping[str, str],
                        reviewed_contracts: Mapping[str, str], supported_qualified_features: frozenset[str],
                        target: ActivationTarget) -> QualifiedPolicy:
    _digest(expected_sha256)
    profile = validate_for_target(profile_raw, expected_identity=expected_identity,
        expected_modes=expected_modes, reviewed_contracts=reviewed_contracts,
        supported_qualified_features=supported_qualified_features)
    expected = activation_projection(profile.raw_sha256, profile.identity, target)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_ACTIVATION_BYTES:
        raise ActivationError('Invalid activation byte bounds')
    try:
        json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs, parse_constant=_constant,
                   parse_int=_constant, parse_float=_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ActivationError('Invalid activation JSON') from None
    # Exact canonical bytes reject unknown/missing/type-altered fields and avoid
    # ambiguous semantically equivalent projections. The pin is independent.
    if raw != expected or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ActivationError('Activation target or pinned content mismatch')
    return QualifiedPolicy(profile.raw_sha256, expected_sha256, profile.identity, target,
        tuple(name for name, mode in profile.modes if mode == 'qualified'))


def _custody(info, *, directory, tmp_exception=False):
    if info.st_uid != 0 or (not directory and not stat.S_ISREG(info.st_mode)):
        raise ActivationError('Unprotected activation custody')
    if directory:
        if not stat.S_ISDIR(info.st_mode) or (info.st_mode & 0o022 and not tmp_exception):
            raise ActivationError('Unprotected activation ancestry')
    elif info.st_mode & 0o222 or info.st_nlink != 1:
        raise ActivationError('Activation must be protected read-only evidence')


def read_protected_bytes(path: str, *, isolated: bool) -> bytes:
    """Shared bounded nonsecret evidence read; isolated is trusted target policy."""
    if type(isolated) is not bool:
        raise ActivationError('Invalid protected target class')
    if type(path) is not str or not path.startswith('/') or '\x00' in path or len(path) > 4096:
        raise ActivationError('Invalid activation path')
    parts = path.split('/')[1:]
    if not parts or any(part in {'', '.', '..'} for part in parts):
        raise ActivationError('Invalid activation path')
    directory = file_fd = None
    try:
        directory = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _custody(os.fstat(directory), directory=True)
        for index, part in enumerate(parts[:-1]):
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
            info = os.fstat(directory)
            isolated_tmp = (index == 0 and part == 'tmp' and info.st_uid == 0
                and bool(info.st_mode & stat.S_ISVTX) and isolated is True)
            _custody(info, directory=True, tmp_exception=isolated_tmp)
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        before = os.fstat(file_fd)
        _custody(before, directory=False)
        if not 1 <= before.st_size <= MAX_ACTIVATION_BYTES:
            raise ActivationError('Invalid activation byte bounds')
        chunks = []
        size = 0
        while size <= MAX_ACTIVATION_BYTES:
            chunk = os.read(file_fd, min(4096, MAX_ACTIVATION_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        after = os.fstat(file_fd)
        attrs = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_uid', 'st_mode', 'st_nlink')
        if any(getattr(before, name) != getattr(after, name) for name in attrs):
            raise ActivationError('Activation changed during read')
        raw = b''.join(chunks)
        if len(raw) != before.st_size:
            raise ActivationError('Activation changed during read')
    except OSError:
        raise ActivationError('Protected activation evidence unavailable') from None
    finally:
        if file_fd is not None:
            os.close(file_fd)
        if directory is not None:
            os.close(directory)
    return raw


def read_activation(path: str, *, expected_sha256: str, profile_raw: bytes,
                    expected_identity: ProfileIdentity, expected_modes: Mapping[str, str],
                    reviewed_contracts: Mapping[str, str], supported_qualified_features: frozenset[str],
                    target: ActivationTarget) -> QualifiedPolicy:
    """Read through pinned directory FDs; never resolves/reopens checked paths.

    /tmp's root-owned sticky directory is permitted only for explicit isolated
    qualification; every descendant is still root-owned/non-group-writable.
    Symlinks, devices, FIFOs, hardlinks, writable files and changed reads deny.
    """
    if type(expected_identity) is not ProfileIdentity or type(target) is not ActivationTarget:
        raise ActivationError('Invalid trusted activation target')
    raw = read_protected_bytes(path, isolated=target.synthetic is True and expected_identity.environment_class == 'isolated-production-qualification')
    return validate_activation(raw, expected_sha256=expected_sha256, profile_raw=profile_raw,
        expected_identity=expected_identity, expected_modes=expected_modes,
        reviewed_contracts=reviewed_contracts, supported_qualified_features=supported_qualified_features,
        target=target)
