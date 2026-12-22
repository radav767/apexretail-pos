"""Service-bound original terminal composition; never reprices historical orders.

Domain routers supply their statically constructed OrderRequest/OfflineRequest;
client retained original_native is only a fingerprint reference, never authority.
If that exact projection is unavailable, deny instead of reconstructing history.
"""
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field
from fastapi import HTTPException
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from .schema import SaleCreate
from .commands import fingerprint
from .checkout_terminal_v2 import lookup_or_ack,retire_attempt

class DomainTerminal(BaseModel):
    model_config=ConfigDict(extra='forbid')
    attempt_id:UUID
    original_native:SaleCreate

class DomainRetirement(DomainTerminal):
    reason:str=Field(min_length=3,max_length=500)

async def terminal_native(db,actor,data,request,*,purpose):
    from .checkout_admission_registry import OrderRequest,OfflineRequest,current_authority
    if purpose=='commerce-order' and type(request)is OrderRequest:
        if request.service.db is not db or request.service.actor is not actor:raise HTTPException(403,'Original domain service differs')
        command_hash=fingerprint(request.data)
    elif purpose=='offline-manager' and type(request)is OfflineRequest and request.manager_service is not None:
        if request.manager_service.repo.db is not db:raise HTTPException(403,'Original manager service differs')
        command_hash=fingerprint(request.resolution.model_copy(update={'idempotency_key':request.resolution.idempotency_key.strip()}))
    else:raise HTTPException(409,'Fixed original domain request required')
    native=data.original_native.model_copy(deep=True)
    if actor.actor_type=='employee':native.employee_id=actor.employee.id
    await current_authority(db,actor,native)
    row=await db.get(CheckoutAdmissionV2,data.attempt_id,populate_existing=True)
    if row is None:raise HTTPException(404,'Original attempt unavailable; retain original request')
    if row.purpose!=purpose or row.client_sale_id!=native.client_sale_id or row.native_fingerprint!=fingerprint(native) or row.source_command_sha256!=command_hash:
        raise HTTPException(409,'Exact retained domain/native request required; no historical reconstruction')
    if purpose=='commerce-order' and request.order_id!=row.source_id:raise HTTPException(409,'Original source identity differs')
    return native

async def recover_domain(db,actor,data,request,*,purpose,acknowledge=False):
    native=await terminal_native(db,actor,data,request,purpose=purpose)
    return await lookup_or_ack(db,native,actor,attempt_id=data.attempt_id,acknowledge=acknowledge)

async def retire_domain(db,actor,data,request,*,purpose):
    native=await terminal_native(db,actor,data,request,purpose=purpose)
    return await retire_attempt(db,native,actor,attempt_id=data.attempt_id,reason=data.reason,original_request=request)
