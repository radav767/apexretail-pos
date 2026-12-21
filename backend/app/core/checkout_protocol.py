"""Independent release protocol binding; no settings, SQL, providers or activation.

Inputs are protected-workflow facts, never request/header data. A descriptor does
not qualify financial capabilities. Missing evidence always denies new writes.
"""
from dataclasses import dataclass, asdict
import hashlib
import json
import re
from .financial_activation import QualifiedPolicy, read_protected_bytes
from .financial_profile import ProfileIdentity

VERSION = 'checkout-release-protocol-v1'
MAX_BYTES = 16384
SHA = re.compile(r'[a-f0-9]{64}\Z')


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class RuntimeFacts:
    identity: ProfileIdentity
    target_sha256: str
    effective_configuration_sha256: str


@dataclass(frozen=True)
class ProtocolPolicy:
    admission_required: bool
    protocol_contract_sha256: str
    release_marker_sha256: str
    activation_sha256: str | None
    profile_sha256: str | None


def _digest(value):
    if type(value) is not str or SHA.fullmatch(value) is None:
        raise ProtocolError('Invalid protected identity')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def runtime_facts(identity, *, code_files, artifact_files, runtime_lock, public_ring,
                  target_raw, effective_configuration_raw):
    """Hash current public bytes supplied by the independently verified reader.

    File membership/order must come from the protected plan, not a manifest in
    the activation. This performs no file/DB reads or environment inheritance.
    """
    if type(identity) is not ProfileIdentity:
        raise ProtocolError('Verified runtime identity required')
    def manifest(files):
        if type(files) is not dict or not files or len(files) > 10000:
            raise ProtocolError('Invalid runtime manifest bound')
        for name, raw in files.items():
            if type(name) is not str or name.startswith('/') or any(p in {'','..','.'} for p in name.split('/')) or type(raw) is not bytes:
                raise ProtocolError('Invalid runtime manifest input')
        return hashlib.sha256(canonical({n: hashlib.sha256(v).hexdigest() for n,v in files.items()})).hexdigest()
    if any(type(raw) is not bytes or len(raw) > 8*1024*1024 for raw in [runtime_lock,public_ring,target_raw,effective_configuration_raw]):
        raise ProtocolError('Invalid current runtime bytes')
    actual = (manifest(code_files), manifest(artifact_files), hashlib.sha256(runtime_lock).hexdigest(), hashlib.sha256(public_ring).hexdigest())
    expected = (identity.application_code_manifest_sha256,identity.artifact_manifest_sha256,identity.runtime_lock_sha256,identity.effective_public_keyring_sha256)
    if actual != expected:
        raise ProtocolError('Current runtime identity mismatch')
    return RuntimeFacts(identity,hashlib.sha256(target_raw).hexdigest(),hashlib.sha256(effective_configuration_raw).hexdigest())


def projection(facts, *, protocol, contract_sha256, activation_sha256, profile_sha256):
    if type(facts) is not RuntimeFacts or protocol not in {'legacy-reviewed-v1','admission-required-v2'}:
        raise ProtocolError('Invalid release protocol')
    _digest(contract_sha256)
    if protocol == 'admission-required-v2':
        _digest(activation_sha256);_digest(profile_sha256)
    elif activation_sha256 is not None or profile_sha256 is not None:
        raise ProtocolError('Legacy protocol cannot claim qualified activation')
    return canonical({'contract_version':VERSION,'identity':asdict(facts.identity),'target_sha256':_digest(facts.target_sha256),
        'effective_configuration_sha256':_digest(facts.effective_configuration_sha256),'protocol':protocol,
        'protocol_contract_sha256':contract_sha256,'activation_sha256':activation_sha256,'financial_profile_sha256':profile_sha256})


def validate_marker(raw, *, expected_sha256, facts, activation, admission_contract_sha256,
                    reviewed_legacy_sources=frozenset()):
    """Marker pin is independent of activation. Never infer legacy from absence.

    reviewed_legacy_sources contains exact (commit,codeSHA,legacyContractSHA)
    triples compiled/reviewed outside this file. Empty is the safe default.
    """
    _digest(expected_sha256);_digest(admission_contract_sha256)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ProtocolError('Protected release protocol unavailable')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ProtocolError('Duplicate release field')
            result[key]=value
        return result
    def reject_number(_):
        raise ProtocolError('Numeric release fields are not supported')
    try:
        value=json.loads(raw.decode('utf8'),object_pairs_hook=pairs,
            parse_int=reject_number,parse_float=reject_number,parse_constant=reject_number)
        protocol=value['protocol'];contract=value['protocol_contract_sha256']
        expected=projection(facts,protocol=protocol,contract_sha256=contract,
            activation_sha256=value['activation_sha256'],profile_sha256=value['financial_profile_sha256'])
    except (KeyError,TypeError,UnicodeError,json.JSONDecodeError,RecursionError):
        raise ProtocolError('Invalid protected release protocol') from None
    if raw != expected:raise ProtocolError('Protected release target mismatch')
    if protocol=='admission-required-v2':
        if contract != admission_contract_sha256 or type(activation) is not QualifiedPolicy:
            raise ProtocolError('Required checkout activation unavailable')
        if (activation.identity,activation.target.target_sha256,activation.target.effective_configuration_sha256,
            activation.activation_sha256,activation.profile_sha256)!=(facts.identity,facts.target_sha256,
            facts.effective_configuration_sha256,value['activation_sha256'],value['financial_profile_sha256']):
            raise ProtocolError('Required checkout activation mismatch')
        return ProtocolPolicy(True,contract,expected_sha256,activation.activation_sha256,activation.profile_sha256)
    if type(reviewed_legacy_sources) is not frozenset or (facts.identity.source_commit,facts.identity.application_code_manifest_sha256,contract) not in reviewed_legacy_sources:
        raise ProtocolError('Legacy release has no independent review')
    return ProtocolPolicy(False,contract,expected_sha256,None,None)


def read_marker(path, **kwargs):
    """Root-owned release marker is read before deciding mandatory protocol.

    Caller independently pins facts/hash in the protected launch identity. There
    is no file-not-found fallback. Feature settings are not consulted.
    """
    facts=kwargs.get('facts')
    if type(facts) is not RuntimeFacts:
        raise ProtocolError('Independent runtime facts required')
    raw=read_protected_bytes(path,isolated=facts.identity.environment_class=='isolated-production-qualification')
    return validate_marker(raw,**kwargs)
