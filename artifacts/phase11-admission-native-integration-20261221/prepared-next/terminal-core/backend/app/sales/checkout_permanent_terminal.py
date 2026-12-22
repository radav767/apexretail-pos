"""Owned v2 slot finalization from actual immutable AY/AV proofs, no commit.

Caller holds existing native UUID mutex; invokes inside original cancellation
transaction immediately before commit. Never manufactures a cancellation.
"""
import json
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_abandonment import CheckoutAbandonment
from app.models.split_capture import SplitCaptureOrigin
from app.models import SaleCommandReceipt,Sale,RefundCommandReceipt
from .commands import fingerprint
from .split_capture_proof import canonical,digest

async def finalize_permanent(db,actor,native,attempt_id,*,kind):
    from .checkout_admission_registry import current_authority
    if not isinstance(attempt_id,UUID):raise HTTPException(409,'Exact original attempt required')
    before=await current_authority(db,actor,native)
    row=(await db.execute(select(CheckoutAdmissionV2).where(CheckoutAdmissionV2.attempt_id==attempt_id,
        CheckoutAdmissionV2.client_sale_id==native.client_sale_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if row is None or kind not in {'legacy-online','split-capture'} or row.purpose!=kind:
        raise HTTPException(409,'Exact original cancellation attempt required')
    expected=(native.company_id,before['actor_type'],before['actor_id'],native.branch_id,native.device_id,native.assignment_revision)
    if (row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision)!=expected:
        raise HTTPException(403,'Original cancellation belongs to another actor/register')
    projected=native.model_copy(deep=True)
    if actor.actor_type=='employee':projected.employee_id=actor.employee.id
    if row.native_fingerprint!=fingerprint(projected):raise HTTPException(409,'Original cancellation financial proof differs')
    await db.flush() # genuine AY/AV proof must be present for SQL terminal guard
    if await db.get(SaleCommandReceipt,row.client_sale_id) or await db.get(RefundCommandReceipt,row.client_sale_id) or (await db.execute(select(Sale.id).where(Sale.client_sale_id==row.client_sale_id))).first():
        raise HTTPException(409,'Committed original requires exact recovery; never free its slot as cancelled')
    if kind=='legacy-online':
        proof=await db.get(CheckoutAbandonment,row.client_sale_id,populate_existing=True)
        if proof is None or (proof.company_id,proof.actor_type,proof.actor_id,proof.branch_id,proof.device_id,proof.assignment_revision,proof.declared_financial_sha256)!=(row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision,row.declared_financial_sha256) or digest(proof.proof_json)!=proof.proof_sha256:
            raise HTTPException(409,'Actual original permanent abandonment proof required')
        proof_hash=proof.proof_sha256
    else:
        proof=await db.get(SplitCaptureOrigin,row.client_sale_id,populate_existing=True)
        if proof is None or proof.outcome!='cancelled' or proof.sale_id is not None or (proof.company_id,proof.actor_type,proof.actor_id,proof.branch_id,proof.device_id,proof.assignment_revision,proof.native_fingerprint,proof.wrapper_sha256)!=(row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision,row.native_fingerprint,row.source_sha256) or not proof.cancellation_json or digest(proof.cancellation_json)!=proof.cancellation_sha256:
            raise HTTPException(409,'Actual original complete capture cancellation required')
        proof_hash=proof.cancellation_sha256
    result={'contract_version':'checkout-terminal-v2','status':'cancelled','attempt_id':str(row.attempt_id),
        'client_sale_id':str(row.client_sale_id),'purpose':kind,'permanent_native_fence':True,'financial_posting':False,'source_proof_sha256':proof_hash}
    encoded=canonical(result)
    if row.state=='cancelled':
        if row.outcome_json!=encoded or row.outcome_sha256!=digest(encoded):raise HTTPException(409,'Original terminal proof differs')
    elif row.state=='admitted':
        row.state='cancelled';row.outcome_json=encoded;row.outcome_sha256=digest(encoded)
        await db.flush()
    else:raise HTTPException(409,'Original attempt has another terminal outcome')
    if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Current cancellation authority changed')
    return result
