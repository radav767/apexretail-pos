"""Durable recovery-mail claims. No scheduler, settings mode or live send enabled.

Trusted callers supply explicit cipher/config/origin; no public send endpoint.
Each function commits its phase and requires a dedicated worker DB session.
"""
import asyncio,hashlib,json
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from cryptography.fernet import InvalidToken
from sqlalchemy import select,or_
from app.models import BusinessEmailOutbox,PasswordResetGrant,User,AuditEvent
from app.auth.security import hash_session_token
from .smtp_transport import Envelope,SMTPConfig,SMTPTransport,render
UTC=timezone.utc
MAX_ATTEMPTS=3

class ClaimConflict(RuntimeError):pass

@dataclass(frozen=True)
class Claim:
    job_id:UUID
    attempt_token:UUID

def event(db,row,reason):
    db.add(AuditEvent(company_id=row.company_id,actor_user_id=row.user_id,action='business_email_attempt',
        details={'job_id':str(row.id),'attempt':row.attempt_count,'state':row.status,'reason':reason}))

def payload(box,row):
    if not row.ciphertext or len(row.ciphertext)>2*1024*1024:raise ValueError('Unreadable encrypted payload')
    value=json.loads(box.decrypt(row.ciphertext))
    if not isinstance(value,dict):raise ValueError('Invalid encrypted payload')
    return value

async def valid(db,row,value,origin,now,lock=False):
    prefix=origin+'/#reset='
    url=value.get('reset_url')
    if not isinstance(url,str) or not url.startswith(prefix):return None
    token=url[len(prefix):]
    if not 32<=len(token)<=128:return None
    if lock:
        # Match reset-password's User -> grant lock order. Serialize revocation
        # with the short durable sending boundary, never with SMTP network I/O.
        user=(await db.execute(select(User).where(User.id==row.user_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        grant=(await db.execute(select(PasswordResetGrant).where(PasswordResetGrant.token_hash==hash_session_token(token)).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    else:
        user=await db.get(User,row.user_id,populate_existing=True)
        grant=await db.get(PasswordResetGrant,hash_session_token(token),populate_existing=True)
    if (not user or not grant or not user.active or user.deleted or user.role not in {'owner','administrator'}
            or user.company_id!=row.company_id or grant.company_id!=row.company_id or grant.user_id!=user.id
            or grant.session_version!=user.session_version or grant.consumed_at or grant.expires_at<=now
            or value.get('to')!=user.email):return None
    return grant

def prepared(row,value,config):
    original=value['prepared']
    if row.sender_snapshot!=config.sender:raise ValueError('Original sender configuration changed')
    envelope=Envelope(row.id,datetime.fromisoformat(original['created_at']),value['to'],value['subject'],original['text'])
    identity,raw=render(config,envelope)
    if identity!=row.message_id or hashlib.sha256(raw).hexdigest()!=row.payload_sha256:raise ValueError('Original mail changed')
    return envelope

async def claim_one(db,*,config:SMTPConfig,box,origin,company_id=None,job_id=None,now=None):
    now=now or datetime.now(UTC)
    query=select(BusinessEmailOutbox).where(BusinessEmailOutbox.delivery_channel=='smtp',BusinessEmailOutbox.submitted_at.is_(None),BusinessEmailOutbox.status.in_(['queued','deferred']),
        or_(BusinessEmailOutbox.next_attempt_at.is_(None),BusinessEmailOutbox.next_attempt_at<=now))
    if company_id is not None:query=query.where(BusinessEmailOutbox.company_id==company_id)
    if job_id is not None:query=query.where(BusinessEmailOutbox.id==job_id)
    row=(await db.execute(query
        .order_by(BusinessEmailOutbox.created_at,BusinessEmailOutbox.id).limit(1).with_for_update(skip_locked=True)
        .execution_options(populate_existing=True))).scalar_one_or_none()
    if not row:await db.commit();return None
    reason=None
    try:
        value=payload(box,row);grant=await valid(db,row,value,origin,now)
        if not grant:reason='reset_context_expired_or_revoked';row.status='cancelled';row.ciphertext=b''
        elif row.attempt_count>=MAX_ATTEMPTS:reason='retry_limit';row.status='rejected'
        else:
            if row.payload_sha256 is None:
                text='Use this one-use link to reset your ApexRetail password:\n'+value['reset_url']+'\nExpires '+grant.expires_at.isoformat()+'.'
                value['prepared']={'created_at':row.created_at.isoformat(),'text':text}
                envelope=Envelope(row.id,row.created_at,value['to'],value['subject'],text)
                identity,raw=render(config,envelope)
                row.sender_snapshot=config.sender;row.message_id=identity;row.payload_sha256=hashlib.sha256(raw).hexdigest()
                row.ciphertext=box.encrypt(json.dumps(value,sort_keys=True).encode())
            else:prepared(row,value,config)
    except (InvalidToken,ValueError,KeyError,TypeError):
        reason='payload_or_configuration_requires_review';row.status='blocked'
    if reason:
        row.last_outcome=reason;event(db,row,reason);await db.commit();return None
    row.attempt_count+=1;row.attempt_token=uuid4();row.lease_expires_at=now+timedelta(seconds=30)
    row.next_attempt_at=None;row.status='claimed';row.last_outcome='claimed'
    claim=Claim(row.id,row.attempt_token);event(db,row,'claimed');await db.commit();return claim

async def start_submission(db,claim,*,config,box,origin,now=None):
    now=now or datetime.now(UTC)
    row=(await db.execute(select(BusinessEmailOutbox).where(BusinessEmailOutbox.id==claim.job_id)
        .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if not row or row.delivery_channel!='smtp' or row.submitted_at is not None or row.status!='claimed' or row.attempt_token!=claim.attempt_token or not row.lease_expires_at or row.lease_expires_at<=now:
        await db.rollback();raise ClaimConflict('Claim expired or replaced; no submission permitted')
    try:
        value=payload(box,row);grant=await valid(db,row,value,origin,now,lock=True)
        if not grant:
            row.status='cancelled';row.last_outcome='reset_context_expired_or_revoked';row.ciphertext=b''
            event(db,row,row.last_outcome);await db.commit();return None
        envelope=prepared(row,value,config)
    except (InvalidToken,ValueError,KeyError,TypeError):
        row.status='blocked';row.last_outcome='payload_or_configuration_requires_review';event(db,row,row.last_outcome);await db.commit();return None
    # Durable irreversible boundary. Crash from here becomes uncertain, not queued.
    row.status='sending';row.lease_expires_at=now+timedelta(seconds=120);row.last_outcome='sending'
    event(db,row,'sending');await db.commit();return envelope

async def finish_submission(db,claim,outcome,*,now=None):
    now=now or datetime.now(UTC)
    row=(await db.execute(select(BusinessEmailOutbox).where(BusinessEmailOutbox.id==claim.job_id)
        .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if (not row or row.attempt_token!=claim.attempt_token
            or row.message_id!=outcome.message_id or row.payload_sha256!=outcome.payload_sha256):
        await db.rollback();raise ClaimConflict('Attempt/outcome does not match original submission')
    if outcome.state not in ['submitted','rejected','deferred','uncertain']:
        await db.rollback();raise ClaimConflict('Unknown submission outcome')
    allowed={'submitted':{'smtp_submission_accepted'},'rejected':{'smtp_explicit_permanent_rejection','unexpected_smtp_response','tls_verification_failed','authentication_failed','smtp_authentication_encoding_unsupported','starttls_required'},'deferred':{'smtp_explicit_temporary_rejection','authentication_failed','smtp_connection_unavailable'},'uncertain':{'unexpected_smtp_response','tls_verification_failed','smtp_connection_outcome_unknown'}}
    if (outcome.reason not in allowed[outcome.state] or outcome.delivered or outcome.provider_message_id is not None
            or outcome.smtp_code is not None and (type(outcome.smtp_code) is not int or not 100<=outcome.smtp_code<=599)
            or outcome.state=='submitted' and outcome.smtp_code!=250):
        await db.rollback();raise ClaimConflict('Outcome is not a valid redacted SMTP submission result')
    if row.status==outcome.state and row.last_outcome==outcome.reason and row.smtp_code==outcome.smtp_code:
        await db.commit();return row.status  # Lost local acknowledgement, no new send.
    if row.status not in ['sending','uncertain']:
        await db.rollback();raise ClaimConflict('Submission already has a different recorded outcome')
    row.status=outcome.state;row.last_outcome=outcome.reason;row.smtp_code=outcome.smtp_code;row.lease_expires_at=None
    if outcome.state=='submitted':row.submitted_at=now;row.ciphertext=b''
    elif outcome.state=='deferred':row.next_attempt_at=now+timedelta(seconds=min(60*2**(row.attempt_count-1),300))
    event(db,row,outcome.reason);await db.commit();return row.status

async def recover_stale_claims(db,*,company_id=None,job_id=None,now=None):
    now=now or datetime.now(UTC)
    query=select(BusinessEmailOutbox).where(BusinessEmailOutbox.delivery_channel=='smtp',BusinessEmailOutbox.status.in_(['claimed','sending']),BusinessEmailOutbox.lease_expires_at<=now)
    if company_id is not None:query=query.where(BusinessEmailOutbox.company_id==company_id)
    if job_id is not None:query=query.where(BusinessEmailOutbox.id==job_id)
    rows=(await db.execute(query.limit(100).with_for_update(skip_locked=True)
        .execution_options(populate_existing=True))).scalars().all()
    for row in rows:
        if row.status=='claimed':row.status='deferred';row.next_attempt_at=now;row.attempt_token=None;reason='claim_expired_before_send'
        else:row.status='uncertain';reason='sending_result_unknown'
        row.lease_expires_at=None;row.last_outcome=reason;event(db,row,reason)
    await db.commit();return len(rows)

async def submit_claim(db,claim,*,transport:SMTPTransport,box,origin,provider_delivery_authorized=False):
    if provider_delivery_authorized is not True:raise PermissionError('Explicit provider-delivery authorization required')
    envelope=await start_submission(db,claim,config=transport.config,box=box,origin=origin)
    if envelope is None:return 'not_submitted'
    # No authentication/database locks are held across network I/O. Revocation
    # after this boundary invalidates the link, not a promise to recall email.
    outcome=await asyncio.to_thread(transport.submit,envelope,provider_delivery_authorized=True)
    return await finish_submission(db,claim,outcome)
