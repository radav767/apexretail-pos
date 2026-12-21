"""Server-only prepared-source binding, scoped to exact session/actor/native UUID.

No HTTP request can supply a binding. The static ingress registry must validate
current source/policy before entering this context; it must repeat that validation
under domain locks and before actual financial commit. Candidate, not wired.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass
from fastapi import HTTPException
from .commands import fingerprint
from .checkout_admission_v2 import assert_admitted, source_values

@dataclass(frozen=True)
class _Binding:
    attempt_id: object
    database: object
    client_sale_id: object
    native_fingerprint: str
    source: object
    original_request: object

_active = ContextVar('qualified_checkout_source_v2', default=None)
_entry = ContextVar('qualified_checkout_entry_v2', default=None)

@dataclass(frozen=True)
class EntryReference:
    kind: str
    attempt_id: object
    original_request: object

@contextmanager
def entry_reference(kind,attempt_id,original_request):
    # Server entry kind is assembled by fixed routes. Deliberately do not parse
    # headers/policy/source here: legitimate historical replay must run first.
    token=_entry.set(EntryReference(kind,attempt_id,original_request))
    active_token=_active.set(None)
    try:yield
    finally:
        _active.reset(active_token)
        _entry.reset(token)


@contextmanager
def bind_prepared(db, native, source, original_request, attempt_id):
    """INTERNAL registry use only; never export through a router/DTO/provider."""
    from uuid import UUID
    if not isinstance(attempt_id,UUID):raise HTTPException(409,'Original attempt reference required')
    source_values(source)
    if source.native_fingerprint != fingerprint(native):
        raise HTTPException(409,'Prepared transaction fingerprint differs')
    token=_active.set(_Binding(attempt_id,db,native.client_sale_id,fingerprint(native),source,original_request))
    try:yield
    finally:_active.reset(token)

async def check(db,native,actor,*,final=False):
    # This import resolves only to the statically assembled backend registry.
    # Missing registry/activation support must never imply a row-based exemption.
    from .checkout_admission_registry import current_policy,current_authority,resolve_entry,revalidate_binding
    policy=await current_policy(db)
    if not policy.admission_required:return
    authority=await current_authority(db,actor,native)
    binding=_active.get()
    if binding is None:
        entry=_entry.get()
        if type(entry)is not EntryReference:raise HTTPException(409,'Original server entry reference required')
        from uuid import UUID
        try:attempt_id=entry.attempt_id if isinstance(entry.attempt_id,UUID) else UUID(entry.attempt_id)
        except (ValueError,TypeError,AttributeError):raise HTTPException(409,'Original attempt reference required') from None
        source=await resolve_entry(db,actor,native,entry)
        source_values(source)
        binding=_Binding(attempt_id,db,native.client_sale_id,fingerprint(native),source,entry.original_request)
        _active.set(binding)
    else:
        if binding.database is not db or binding.client_sale_id!=native.client_sale_id or binding.native_fingerprint!=fingerprint(native):
            raise HTTPException(409,'Prepared transaction belongs to another writer/context')
        source=await revalidate_binding(db,actor,native,binding.source,binding.original_request,final=final)
        if source!=binding.source:raise HTTPException(409,'Original transaction source changed')
    await assert_admitted(db,native,authority,source,policy,binding.attempt_id)

async def before_commit(db,native,actor):
    await check(db,native,actor,final=True)

async def before_repository_commit(db,sale,native,actor):
    # Refunds own their separately authenticated command/budget/proof pipeline.
    if sale.original_sale_id is not None:return
    if native is None:
        from .checkout_admission_registry import current_policy
        if (await current_policy(db)).admission_required:
            raise HTTPException(409,'Original admitted writer context is required')
        return
    await before_commit(db,native,actor)
    from .checkout_posting_v2 import stage_posting
    await stage_posting(db,sale,native)
