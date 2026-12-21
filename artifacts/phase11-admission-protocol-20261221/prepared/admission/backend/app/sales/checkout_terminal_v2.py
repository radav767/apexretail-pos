"""Original committed lookup/ack candidate. No invented original HTTP bytes."""
from fastapi import HTTPException
from sqlalchemy import select,text
from app.models import Sale,SaleCommandReceipt
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.split_capture import SplitCaptureOrigin
from .checkout_admission_v2 import original,view
from .split_capture_proof import canonical,digest

async def committed(db,row):
    command=await db.get(SaleCommandReceipt,row.client_sale_id,populate_existing=True)
    if command is None:return None
    if (command.company_id,command.actor_type,command.actor_id,command.branch_id,command.device_id,command.assignment_revision,command.payload_hash)!=(row.company_id,row.actor_type,row.actor_id,row.command_branch_id,row.command_device_id,row.command_assignment_revision,row.native_fingerprint):
        raise HTTPException(409,'Original native command proof differs')
    sale=await db.get(Sale,command.sale_id,populate_existing=True)
    if sale is None or (sale.company_id,sale.client_sale_id,sale.branch_id,sale.device_id)!=(row.company_id,row.client_sale_id,row.command_branch_id,row.command_device_id):
        raise HTTPException(409,'Original native sale linkage differs')
    result={'contract_version':'checkout-terminal-v2','status':'committed','client_sale_id':str(row.client_sale_id),
            'sale_id':str(sale.id),'native_fingerprint':row.native_fingerprint,'original_response_bytes_available':False}
    if row.purpose=='split-capture':
        origin=await db.get(SplitCaptureOrigin,row.client_sale_id,populate_existing=True)
        if not origin or origin.outcome!='captured' or origin.sale_id!=sale.id or origin.native_fingerprint!=row.native_fingerprint or not origin.result_json or digest(origin.result_json)!=origin.result_sha256:
            raise HTTPException(409,'Original complete capture result requires review')
        result.update(original_response_bytes_available=True,original_response_sha256=origin.result_sha256)
    return result

async def lookup_or_ack(db,native,actor,*,attempt_id,acknowledge=False):
    from .checkout_admission_registry import current_policy,current_authority,derive_terminal_source,validate_terminal_source
    try:
        before=await current_authority(db,actor,native)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-sale:'+str(native.client_sale_id)})
        if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed while waiting')
        row=(await db.execute(select(CheckoutAdmissionV2).where(CheckoutAdmissionV2.attempt_id==attempt_id,CheckoutAdmissionV2.client_sale_id==native.client_sale_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if row is None:raise HTTPException(404,'Original admission was not found; no terminal proof inferred')
        source=await derive_terminal_source(db,actor,native,row)
        # Historical recovery must not depend on a currently enabled mode or the
        # current profile digest. Preserve the ORIGINAL admission profile here.
        from .checkout_admission_v2 import QualifiedPolicy
        original(row,native,before,source,QualifiedPolicy(row.profile_sha256,True))
        proof=await committed(db,row)
        if proof is None:raise HTTPException(409,'Original transaction is unresolved; no absence/cancellation inferred')
        await validate_terminal_source(db,actor,row,proof)
        if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed before terminal recovery')
        if row.state=='admitted' and acknowledge:
            row.state='acknowledged';row.outcome_json=canonical(proof);row.outcome_sha256=digest(row.outcome_json)
            await db.flush()
            if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed before acknowledgement commit')
            await db.commit()
        else:await db.rollback()
        return proof
    except Exception:
        await db.rollback();raise

async def retire_attempt(db,native,actor,*,attempt_id,reason,original_request):
    """Explicit domain-only no-effect retirement, never native UUID cancellation.

    The static registry must verify original request digest and actual unlocked
    domain/lease/resolution source. No HTTP assertion may supply this evidence.
    """
    from uuid import UUID
    from app.models import RefundCommandReceipt
    from app.models.checkout_abandonment import CheckoutAbandonment
    from .checkout_admission_registry import current_authority,validate_no_effect_source
    try:
        if not isinstance(attempt_id,UUID) or not isinstance(reason,str) or not 3<=len(reason)<=500 or reason!=reason.strip():
            raise HTTPException(422,'Exact original attempt and review reason required')
        before=await current_authority(db,actor,native)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-sale:'+str(native.client_sale_id)})
        if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed while waiting')
        row=(await db.execute(select(CheckoutAdmissionV2).where(CheckoutAdmissionV2.attempt_id==attempt_id,CheckoutAdmissionV2.client_sale_id==native.client_sale_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if row is None:raise HTTPException(404,'Original attempt not found; no absence proof inferred')
        from .checkout_admission_v2 import scope_values
        if (row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision)!=scope_values(native,before):raise HTTPException(403,'Original attempt belongs to another actor/register')
        if row.purpose not in {'commerce-order','offline-auto','offline-manager'}:raise HTTPException(409,'Legacy/capture uses original permanent cancellation protocol')
        proof=await committed(db,row)
        if proof is not None:
            await db.rollback();return proof
        if await db.get(RefundCommandReceipt,row.client_sale_id) or await db.get(SplitCaptureOrigin,row.client_sale_id) or await db.get(CheckoutAbandonment,row.client_sale_id) or (await db.execute(select(Sale.id).where(Sale.client_sale_id==row.client_sale_id))).first():raise HTTPException(409,'Existing original financial/cancellation evidence requires recovery')
        if row.state=='retired':
            proof=__import__('json').loads(row.outcome_json)
            if proof.get('reason')!=reason or digest(row.outcome_json)!=row.outcome_sha256:raise HTTPException(409,'Exact original retirement proof differs')
            if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed')
            await db.rollback();return proof
        if row.state!='admitted':raise HTTPException(409,'Original attempt is already terminal')
        evidence=await validate_no_effect_source(db,actor,row,original_request)
        if type(evidence) is not dict or set(evidence)!={'source_id','source_kind','original_source_sha256','current_source_sha256','current_source_version'}:raise HTTPException(409,'Verified original domain evidence required')
        import re
        if evidence['source_id']!=str(row.source_id) or evidence['source_kind']!=row.purpose or evidence['original_source_sha256']!=row.source_sha256 or type(evidence['current_source_version'])is not int or evidence['current_source_version']<row.source_version or not isinstance(evidence['current_source_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',evidence['current_source_sha256']):raise HTTPException(409,'Original domain evidence differs')
        proof={'contract_version':'checkout-terminal-v2','status':'retired','attempt_id':str(row.attempt_id),'generation':row.generation,'client_sale_id':str(row.client_sale_id),'no_financial_commit':True,'permanent_native_fence':False,'reason':reason,'source_evidence':evidence}
        row.state='retired';row.outcome_json=canonical(proof);row.outcome_sha256=digest(row.outcome_json)
        await db.flush()
        if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Original authority changed before retirement commit')
        await db.commit();return proof
    except Exception:
        await db.rollback();raise
