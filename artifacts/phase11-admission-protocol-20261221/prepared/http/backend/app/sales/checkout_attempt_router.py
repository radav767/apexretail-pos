"""UNREGISTERED fixed-source protocol routes. No financial posting or grants.

Order and manager resolution use their own service-bound domain adapters; this
router cannot accept a serialized source descriptor, actor or policy.
"""
from fastapi import APIRouter,Depends,HTTPException
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from .checkout_attempt_schema import NativeAttempt,CaptureAttempt,NativeRecovery,CaptureRecovery,OfflineRetirement
from .checkout_admission_v2 import admit
from .checkout_terminal_v2 import lookup_or_ack,retire_attempt
from .checkout_admission_registry import _registry,LegacyRequest,CaptureRequest,OfflineRequest
from .checkout_writer_binding import EntryReference
from .commands import fingerprint
from .split_capture_proof import canonical,digest
router=APIRouter(prefix='/sales/checkout-attempts-v2',tags=['Unregistered checkout attempts'])

def command_native(original,actor):
    # Identical to existing SalesService's command_data attribution. Never edits
    # the envelope's original DTO or stored queue; historical sale actor stays
    # separately resolved by the unchanged financial service.
    native=original.model_copy(deep=True)
    if actor.actor_type=='employee':
        if actor.employee is None:raise HTTPException(403,'Current employee authority required')
        native.employee_id=actor.employee.id
    return native

@router.post('/native/admit')
async def admit_native(data:NativeAttempt,db=Depends(get_db),actor=Depends(get_auth_actor)):
    registry=_registry()
    if data.original.client_created_at is not None or data.original.offline_shift_token:
        return await registry.admit_offline(db,actor,data.original,attempt_id=data.attempt_id,predecessor_id=data.predecessor_id)
    native=command_native(data.original,actor)
    return await admit(db,native,fingerprint(data.original),attempt_id=data.attempt_id,predecessor_id=data.predecessor_id,
        derive=lambda current_db,original:registry.derive_native_source(current_db,actor,original),
        current=lambda current_db,original:registry.current_authority(current_db,actor,original),qualified=registry.current_policy)

@router.post('/capture/admit')
async def admit_capture(data:CaptureAttempt,db=Depends(get_db),actor=Depends(get_auth_actor)):
    registry=_registry();native=command_native(data.original.original_v2,actor)
    reference=EntryReference('split-capture',data.attempt_id,CaptureRequest(data.original.model_copy(deep=True)))
    return await admit(db,native,digest(canonical(data.original)),attempt_id=data.attempt_id,predecessor_id=data.predecessor_id,
        derive=lambda current_db,original:registry.resolve_entry(current_db,actor,original,reference),
        current=lambda current_db,original:registry.current_authority(current_db,actor,original),qualified=registry.current_policy)

async def recover_native(data,db,actor,acknowledge):
    return await lookup_or_ack(db,command_native(data.original,actor),actor,attempt_id=data.attempt_id,acknowledge=acknowledge)

@router.post('/native/lookup')
async def lookup_native(data:NativeRecovery,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await recover_native(data,db,actor,False)
@router.post('/native/acknowledge')
async def acknowledge_native(data:NativeRecovery,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await recover_native(data,db,actor,True)
@router.post('/capture/lookup')
async def lookup_capture(data:CaptureRecovery,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await lookup_or_ack(db,command_native(data.original.original_v2,actor),actor,attempt_id=data.attempt_id)
@router.post('/capture/acknowledge')
async def acknowledge_capture(data:CaptureRecovery,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await lookup_or_ack(db,command_native(data.original.original_v2,actor),actor,attempt_id=data.attempt_id,acknowledge=True)
@router.post('/offline/retire')
async def retire_offline(data:OfflineRetirement,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await retire_attempt(db,command_native(data.original,actor),actor,attempt_id=data.attempt_id,reason=data.reason,
        original_request=OfflineRequest(data.original.model_copy(deep=True)))
