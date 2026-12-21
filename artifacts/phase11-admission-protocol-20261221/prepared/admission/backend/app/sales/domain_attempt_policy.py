"""Pure fixed-domain successor policy; caller must verify actual SQL proofs.

This is not a proof reader or posting grant. Never feed it client assertions.
"""
from dataclasses import dataclass
from uuid import UUID

DOMAIN_PURPOSES=frozenset({'commerce-order','offline-auto','offline-manager'})

@dataclass(frozen=True)
class AttemptIdentity:
    attempt_id:UUID
    native_id:UUID
    source_id:UUID
    purpose:str
    generation:int
    actor_scope:tuple
    native_fingerprint:str
    source_sha256:str
    source_version:int

@dataclass(frozen=True)
class VerifiedRetirement:
    attempt:AttemptIdentity
    proof_sha256:str
    no_financial_commit:bool
    permanent_native_fence:bool

def require_successor(previous,candidate):
    """Check identity policy only AFTER actual current-authorized proof reads."""
    import re
    if type(previous) is not VerifiedRetirement or type(candidate) is not AttemptIdentity:
        raise ValueError('Verified original attempt identities required')
    old=previous.attempt
    if type(old) is not AttemptIdentity or old.purpose not in DOMAIN_PURPOSES:
        raise ValueError('Legacy/capture original UUID is never reusable')
    if not previous.no_financial_commit or previous.permanent_native_fence:
        raise ValueError('Committed/permanently cancelled original UUID is not reusable')
    if not isinstance(previous.proof_sha256,str) or not re.fullmatch('[a-f0-9]{64}',previous.proof_sha256):
        raise ValueError('Exact immutable original retirement proof required')
    if (old.native_id,old.source_id,old.purpose,old.actor_scope)!=(candidate.native_id,candidate.source_id,candidate.purpose,candidate.actor_scope):
        raise ValueError('Original native/domain/actor identity must remain unchanged')
    if old.attempt_id==candidate.attempt_id or candidate.generation!=old.generation+1:
        raise ValueError('Explicit next attempt generation required')
    if candidate.source_version<old.source_version:
        raise ValueError('Original domain version cannot move backwards')

def require_active_reference(expected,reference):
    # Financial fingerprints alone cannot identify an original attempt.
    if not isinstance(reference,UUID) or reference!=expected.attempt_id:
        raise ValueError('Original admission attempt reference differs')
