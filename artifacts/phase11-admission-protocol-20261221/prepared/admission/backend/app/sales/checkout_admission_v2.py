"""Unregistered candidate core. Does not mint trusted source/policy authority.

The ingress and protected-profile modules must derive these facts independently;
this module must never be registered with client-supplied descriptor/policy facts.
"""
from dataclasses import dataclass
import json
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.models import SaleCommandReceipt, RefundCommandReceipt, Sale
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_abandonment import CheckoutAbandonment
from app.models.split_capture import SplitCaptureOrigin
from .commands import fingerprint
from .split_capture_proof import canonical, digest

PURPOSES = frozenset({'legacy-online', 'split-capture', 'commerce-order', 'offline-auto', 'offline-manager'})

@dataclass(frozen=True)
class SourceDescriptor:
    kind: str
    source_id: UUID
    version: int
    source_sha256: str
    native_fingerprint: str
    original_queue_sha256: str | None = None
    original_queue_payload_sha256: str | None = None
    source_command_sha256: str | None = None
    command_branch_id: UUID | None = None
    command_device_id: UUID | None = None
    command_assignment_revision: int | None = None

@dataclass(frozen=True)
class QualifiedPolicy:
    """Independent protected-profile result, not a serialized request DTO."""
    profile_sha256: str
    admission_required: bool

def source_values(source):
    if type(source) is not SourceDescriptor or source.kind not in PURPOSES:
        raise HTTPException(409, 'Original transaction ingress requires review')
    if type(source.version) is not int or source.version < 1 or not isinstance(source.source_id, UUID):
        raise HTTPException(409, 'Original transaction source version requires review')
    import re
    if any(not isinstance(v,str) or not re.fullmatch('[a-f0-9]{64}',v)
           for v in [source.source_sha256,source.native_fingerprint]):
        raise HTTPException(409, 'Original transaction source proof requires review')
    if source.kind in {'offline-auto','offline-manager'} and (not isinstance(source.original_queue_sha256,str) or not re.fullmatch('[a-f0-9]{64}',source.original_queue_sha256)):
        raise HTTPException(409,'Original pre-actor queue financial digest required')
    if source.kind in {'offline-auto','offline-manager'} and (not isinstance(source.original_queue_payload_sha256,str) or not re.fullmatch('[a-f0-9]{64}',source.original_queue_payload_sha256)):
        raise HTTPException(409,'Original retained queue payload digest required')
    return (source.kind,source.source_id,source.version,source.source_sha256,source.native_fingerprint)

def command_scope(source):
    if not isinstance(source.command_branch_id, UUID) or (source.command_device_id is not None and not isinstance(source.command_device_id,UUID)):
        raise HTTPException(409, "Actual native command attribution required")
    revision=source.command_assignment_revision
    if revision is not None and (type(revision)is not int or revision<1):
        raise HTTPException(409, "Actual native command revision requires review")
    return source.command_branch_id,source.command_device_id,revision

def scope_values(native, authority):
    return (native.company_id,authority['actor_type'],authority['actor_id'],native.branch_id,
            native.device_id,native.assignment_revision)

def original(row,native,authority,source,policy):
    if (row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision) != scope_values(native,authority):
        raise HTTPException(403,'Original admission belongs to another actor/register')
    if (row.purpose,row.source_id,row.source_version,row.source_sha256,row.native_fingerprint) != source_values(source):
        raise HTTPException(409,'Original ingress or native financial proof differs')
    if fingerprint(native) != row.native_fingerprint:
        raise HTTPException(409,'Original native transaction fingerprint differs')
    if row.original_queue_sha256!=source.original_queue_sha256 or row.original_queue_payload_sha256!=source.original_queue_payload_sha256:
        raise HTTPException(409,'Original queue financial projection differs')
    if (row.command_branch_id,row.command_device_id,row.command_assignment_revision)!=command_scope(source) or row.source_command_sha256!=source.source_command_sha256:
        raise HTTPException(409, "Original effective command attribution differs")
    if row.profile_sha256 != policy.profile_sha256:
        raise HTTPException(409,'Original admission configuration requires recovery review')

def view(row):
    return {'contract_version':'checkout-admission-v2','attempt_id':str(row.attempt_id),'generation':row.generation,'client_sale_id':str(row.client_sale_id),
            'state':row.state,'purpose':row.purpose,'native_fingerprint':row.native_fingerprint,
            'declared_financial_sha256':row.declared_financial_sha256,'profile_sha256':row.profile_sha256,
            'financial_posting':False,'outcome':json.loads(row.outcome_json) if row.outcome_json else None}

async def assert_admitted(db,native,authority,source,policy,attempt_id):
    """After valid replay/UUID mutex and again before the actual outer commit.

    Policy/source MUST be checked by their trusted providers at both boundaries.
    A missing row cannot infer a disabled policy. No slot is created/freed here.
    """
    if type(policy) is not QualifiedPolicy:
        raise HTTPException(503,'Qualified checkout policy is unavailable')
    if not policy.admission_required:
        return
    source_values(source)
    if not isinstance(attempt_id,UUID):
        raise HTTPException(409,'Original admission attempt reference required')
    if native.client_sale_id is None:
        raise HTTPException(409,'Original checkout identity and admission required')
    row=(await db.execute(select(CheckoutAdmissionV2).where(
        CheckoutAdmissionV2.attempt_id==attempt_id,CheckoutAdmissionV2.client_sale_id==native.client_sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
    if row is None or row.state!='admitted':
        raise HTTPException(409,'Original admission required; retain the original request')
    original(row,native,authority,source,policy)

async def admit(db,native,declared_digest,*,attempt_id,predecessor_id=None,derive,current,qualified):
    """Short transaction only; callbacks are internal registry/profile functions.

    derive must read/rederive the actual supported source without domain locks;
    current refreshes canonical authority; qualified reads trusted activation.
    None can be accepted from an HTTP request or arbitrary native-writer flag.
    """
    try:
        if not isinstance(attempt_id,UUID) or native.client_sale_id is None:
            raise HTTPException(422,'Original native and attempt identities required')
        authority=await current(db,native)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),
                         {'key':'phase11-sale:'+str(native.client_sale_id)})
        if await current(db,native)!=authority:
            raise HTTPException(403,'Checkout authority changed while waiting')
        source=await derive(db,native)
        policy=await qualified(db)
        if type(policy) is not QualifiedPolicy or not policy.admission_required:
            raise HTTPException(503,'Qualified checkout admission is unavailable')
        source_values(source)
        row=(await db.execute(select(CheckoutAdmissionV2).where(
            CheckoutAdmissionV2.attempt_id==attempt_id).with_for_update()
            .execution_options(populate_existing=True))).scalar_one_or_none()
        if row:
            if row.client_sale_id!=native.client_sale_id:raise HTTPException(409,'Original attempt belongs to another native identity')
            original(row,native,authority,source,policy)
            if row.declared_financial_sha256!=declared_digest:
                raise HTTPException(409,'Original local financial projection differs')
            if await current(db,native)!=authority:
                raise HTTPException(403,'Original admission authority changed')
            result=view(row);await db.rollback();return result
        if any([await db.get(SaleCommandReceipt,native.client_sale_id),
                await db.get(RefundCommandReceipt,native.client_sale_id),
                await db.get(SplitCaptureOrigin,native.client_sale_id),
                await db.get(CheckoutAbandonment,native.client_sale_id)]):
            raise HTTPException(409,'Original committed/cancelled source requires exact recovery; no adoption')
        if (await db.execute(select(Sale.id).where(Sale.client_sale_id==native.client_sale_id))).first():
            raise HTTPException(409,'Original committed source requires review')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(db,native.company_id)
        import re
        if not isinstance(declared_digest,str) or not re.fullmatch('[a-f0-9]{64}',declared_digest):
            raise HTTPException(422,'Exact local financial digest required')
        if source.native_fingerprint!=fingerprint(native):
            raise HTTPException(409,'Derived native fingerprint differs')
        generation=1
        if predecessor_id is not None:
            from .domain_attempt_policy import AttemptIdentity,VerifiedRetirement,require_successor
            previous=await db.get(CheckoutAdmissionV2,predecessor_id,populate_existing=True)
            if previous is None or previous.state!='retired' or not previous.outcome_json:
                raise HTTPException(409,'Exact verified retired predecessor required')
            outcome=json.loads(previous.outcome_json)
            if outcome.get('status')!='retired' or outcome.get('no_financial_commit') is not True or digest(previous.outcome_json)!=previous.outcome_sha256:
                raise HTTPException(409,'Original no-effect proof requires review')
            def identity(r):
                return AttemptIdentity(r.attempt_id,r.client_sale_id,r.source_id,r.purpose,r.generation,
                    (r.company_id,r.actor_type,r.actor_id,r.branch_id,r.device_id,r.assignment_revision),r.native_fingerprint,r.source_sha256,r.source_version)
            old=identity(previous);generation=previous.generation+1
            candidate=AttemptIdentity(attempt_id,native.client_sale_id,source.source_id,source.kind,generation,scope_values(native,authority),fingerprint(native),source.source_sha256,source.version)
            try:require_successor(VerifiedRetirement(old,previous.outcome_sha256,True,False),candidate)
            except ValueError as error:raise HTTPException(409,str(error)) from None
        row=CheckoutAdmissionV2(attempt_id=attempt_id,generation=generation,predecessor_id=predecessor_id,client_sale_id=native.client_sale_id,
            company_id=native.company_id,actor_type=authority['actor_type'],actor_id=authority['actor_id'],
            branch_id=native.branch_id,device_id=native.device_id,assignment_revision=native.assignment_revision,
            command_branch_id=command_scope(source)[0],command_device_id=command_scope(source)[1],command_assignment_revision=command_scope(source)[2],source_command_sha256=source.source_command_sha256,
            original_queue_payload_sha256=source.original_queue_payload_sha256,original_queue_sha256=source.original_queue_sha256,purpose=source.kind,source_id=source.source_id,source_version=source.version,
            source_sha256=source.source_sha256,native_fingerprint=source.native_fingerprint,
            declared_financial_sha256=declared_digest,profile_sha256=policy.profile_sha256,state='admitted')
        db.add(row);await db.flush()
        if await current(db,native)!=authority or await derive(db,native)!=source or await qualified(db)!=policy:
            raise HTTPException(403,'Admission source, policy or authority changed before commit')
        result=view(row);await db.commit();return result
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Another original request owns this actor slot') from None
    except Exception:
        await db.rollback();raise

async def transfer_offline_manager(db,native,actor,*,predecessor_id,attempt_id,reason,original_request):
    """Audited same-UUID auto→manager transfer; registry verifies signed origin.

    A different manager actor is allowed only by this specific existing source
    workflow. No generic successor/owner fallback or queued-body rewrite.
    """
    from .checkout_admission_registry import current_policy,current_authority,validate_manager_transfer
    try:
        if not isinstance(attempt_id,UUID) or not isinstance(predecessor_id,UUID) or attempt_id==predecessor_id or not isinstance(reason,str) or not 3<=len(reason)<=500 or reason!=reason.strip():
            raise HTTPException(422,'Exact original transfer identities/reason required')
        before=await current_authority(db,actor,native)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-sale:'+str(native.client_sale_id)})
        if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Manager authority changed while waiting')
        previous=(await db.execute(select(CheckoutAdmissionV2).where(CheckoutAdmissionV2.attempt_id==predecessor_id,CheckoutAdmissionV2.client_sale_id==native.client_sale_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if previous is None or previous.company_id!=native.company_id or previous.purpose!='offline-auto':raise HTTPException(409,'Original automatic-upload admission required')
        source=await validate_manager_transfer(db,actor,previous,native,original_request)
        source_values(source)
        if source.kind!='offline-manager' or source.source_id!=previous.source_id or source.original_queue_sha256!=previous.original_queue_sha256 or source.original_queue_payload_sha256!=previous.original_queue_payload_sha256 or not source.original_queue_sha256 or source.native_fingerprint!=fingerprint(native):raise HTTPException(409,'Original signed shift/queue financial identity differs')
        successor=await db.get(CheckoutAdmissionV2,attempt_id,populate_existing=True)
        if previous.state=='transferred':
            proof=json.loads(previous.outcome_json)
            if not successor or successor.predecessor_id!=previous.attempt_id or proof.get('successor_attempt_id')!=str(attempt_id) or proof.get('reason')!=reason or digest(previous.outcome_json)!=previous.outcome_sha256:raise HTTPException(409,'Original manager transfer differs')
            original(successor,native,before,source,QualifiedPolicy(successor.profile_sha256,True))
            if await current_authority(db,actor,native)!=before:raise HTTPException(403,'Manager authority changed during recovery')
            result=view(successor);await db.rollback();return result
        if previous.state!='admitted' or successor is not None:raise HTTPException(409,'Original automatic-upload attempt is not transferable')
        # No successful original UUID is ever transferred or adopted.
        if any([await db.get(SaleCommandReceipt,native.client_sale_id),await db.get(RefundCommandReceipt,native.client_sale_id),await db.get(SplitCaptureOrigin,native.client_sale_id),await db.get(CheckoutAbandonment,native.client_sale_id)]) or (await db.execute(select(Sale.id).where(Sale.client_sale_id==native.client_sale_id))).first():raise HTTPException(409,'Original financial/terminal evidence requires committed recovery')
        policy=await current_policy(db)
        if type(policy)is not QualifiedPolicy or not policy.admission_required:raise HTTPException(503,'Qualified admission policy unavailable')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(db,native.company_id)
        proof={'contract_version':'checkout-transfer-v2','status':'transferred','attempt_id':str(previous.attempt_id),'successor_attempt_id':str(attempt_id),'client_sale_id':str(previous.client_sale_id),'original_queue_sha256':previous.original_queue_sha256,'reason':reason,'manager_actor_type':before['actor_type'],'manager_actor_id':str(before['actor_id']),'financial_posting':False}
        previous.state='transferred';previous.outcome_json=canonical(proof);previous.outcome_sha256=digest(previous.outcome_json)
        await db.flush() # free ONLY original auto slot within this metadata tx
        row=CheckoutAdmissionV2(attempt_id=attempt_id,client_sale_id=native.client_sale_id,generation=previous.generation+1,predecessor_id=previous.attempt_id,
            company_id=native.company_id,actor_type=before['actor_type'],actor_id=before['actor_id'],branch_id=native.branch_id,device_id=native.device_id,assignment_revision=native.assignment_revision,
            purpose=source.kind,source_id=source.source_id,source_version=source.version,source_sha256=source.source_sha256,native_fingerprint=source.native_fingerprint,
            command_branch_id=command_scope(source)[0],command_device_id=command_scope(source)[1],command_assignment_revision=command_scope(source)[2],source_command_sha256=source.source_command_sha256,
            original_queue_payload_sha256=source.original_queue_payload_sha256,original_queue_sha256=source.original_queue_sha256,declared_financial_sha256=fingerprint(original_request.resolution.model_copy(update={'idempotency_key':original_request.resolution.idempotency_key.strip()})),profile_sha256=policy.profile_sha256,state='admitted')
        db.add(row);await db.flush()
        if await current_authority(db,actor,native)!=before or await current_policy(db)!=policy or await validate_manager_transfer(db,actor,previous,native,original_request)!=source:raise HTTPException(403,'Manager/source/policy changed before transfer commit')
        result=view(row);await db.commit();return result
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Manager original-request slot is occupied; automatic admission retained') from None
    except Exception:
        await db.rollback();raise
