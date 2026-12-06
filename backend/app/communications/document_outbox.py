"""Separate original-document SMTP jobs; no sink/reset promotion or auto-send."""
import asyncio,hashlib,hmac,json
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from sqlalchemy import select,text,or_,func
from app.models import WorkflowRecord,User,BusinessSession
from app.models.document_mail import DocumentMailConsent as Consent,DocumentMailJob as Job,DocumentMailEvent as Event
from app.auth.dependencies import AuthActor
from app.core.config import get_settings
from app.workflows.core import WorkflowService,atomic
from app.workflows.outputs import OutputService
from app.subscriptions.write_policy import require_new_write
from .document_settings import configured
from .document_transport import DocumentEnvelope,SMTPDocumentTransport,render_document,endpoint_fingerprint
from .smtp_transport import address
UTC=timezone.utc
MAX_ATTEMPTS=3
MAX_PENDING_JOBS=100

class ClaimConflict(RuntimeError):pass
@dataclass(frozen=True)
class Claim:
    job_id:UUID
    attempt_token:UUID

def public(record,job=None):
    value={'id':str(record.id),'company_id':str(record.company_id),'branch_id':str(record.branch_id) if record.branch_id else None,'kind':record.kind,'state':record.state,'version':record.version,'payload':record.payload}
    if job:value['submission']={'attempt_count':job.attempt_count,'last_outcome':job.last_outcome,'smtp_code':job.smtp_code,'submitted_at':job.submitted_at.isoformat() if job.submitted_at else None,'delivered':False}
    return value

def event(db,record,job,state,reason):
    db.add(Event(id=uuid4(),company_id=record.company_id,job_id=job.id,attempt_token=job.attempt_token,attempt_index=job.attempt_count,state=state,reason=reason))

def transition(db,record,job,state,reason):
    record.state=state;record.version+=1;job.last_outcome=reason;event(db,record,job,state,reason)

async def session_actor(db,company,authority,*,lock=False,now=None):
    # Only currently provisioned Backoffice User sessions may originate SMTP
    # jobs. A cashier must use the existing fresh owner handoff; no POS token
    # or register is implicitly transferred into background administration.
    uid=UUID(authority['actor_id']);sid=UUID(authority['business_session_id'])
    query=select(User).where(User.id==uid)
    if lock:query=query.with_for_update(key_share=True)
    user=(await db.execute(query.execution_options(populate_existing=True))).scalar_one_or_none()
    query=select(BusinessSession).where(BusinessSession.id==sid)
    if lock:query=query.with_for_update(key_share=True)
    session=(await db.execute(query.execution_options(populate_existing=True))).scalar_one_or_none();now=now or datetime.now(UTC)
    if (not user or not session or not user.active or user.deleted or user.company_id!=company or user.role not in {'owner','administrator'} or user.session_version!=authority['actor_session_version'] or session.user_id!=uid or session.company_id!=company or session.session_version!=user.session_version or session.audience!='backoffice' or session.revoked_at or session.expires_at<=now):raise HTTPException(403,'Original document-mail session authority was revoked or expired')
    return AuthActor('user',company,user.role,user=user,business_session_id=sid,authenticated_session_version=authority['actor_session_version'])

def decrypt_envelope(box,job,config,raw):
    if not job.ciphertext or len(job.ciphertext)>32768:raise ValueError('Original encrypted envelope unavailable')
    value=json.loads(box.decrypt(job.ciphertext))
    if config.sender!=job.sender_snapshot or endpoint_fingerprint(config)!=job.transport_fingerprint:raise ValueError('Original transport configuration changed')
    envelope=DocumentEnvelope(job.id,datetime.fromisoformat(value['created_at']),job.output_id,value['recipient'],value['subject'],value['text'],raw,value['pdf_sha256'])
    identity,encoded=render_document(config,envelope)
    if identity!=job.message_id or hashlib.sha256(encoded).hexdigest()!=job.payload_sha256 or len(raw)!=job.attachment_bytes or hashlib.sha256(raw).hexdigest()!=job.attachment_sha256:raise ValueError('Original message/output proof differs')
    return envelope

class DocumentMailService(WorkflowService):
    def __init__(self,db,actor,*,settings=None):super().__init__(db,actor);self.settings=settings
    def permission(self,company):self.authorize(company,'business_settings_manage',owner=True)
    def configuration(self):
        try:return configured(self.settings or get_settings())
        except (ValueError,TypeError,AttributeError):raise HTTPException(503,'Document email is unavailable until approved SMTP/encryption commissioning') from None
    async def authority(self,company,branch=None):
        self.permission(company)
        if self.actor.actor_type!='user' or not self.actor.business_session_id:raise HTTPException(403,'Sign in to a current Backoffice business session before document email')
        proof=await self.current_context(company,branch);self.permission(company)
        authority={'actor_type':self.actor.actor_type,'actor_id':str(proof['actor_id']),'actor_session_version':self.actor.user.session_version,'business_session_id':str(self.actor.business_session_id),'device_id':str(proof['device_id']) if proof['device_id'] else None,'assignment_revision':proof['assignment_revision']}
        await session_actor(self.db,company,authority)
        return authority
    @atomic
    async def consent(self,data):
        await self.authority(data.company_id,data.branch_id)
        old,proof=await self.begin(data,'document_mail_consent',data.branch_id)
        await self.authority(data.company_id,data.branch_id)
        if old:return old
        if data.branch_id:await self.branch(data.company_id,data.branch_id)
        config,box=self.configuration();del config
        if not data.confirmed:raise HTTPException(422,'Explicit recipient permission attestation is required')
        try:recipient=str(data.recipient).strip();address(recipient)
        except ValueError:raise HTTPException(422,'A supported single recipient mailbox is required') from None
        key=(self.settings or get_settings()).business_email_key.get_secret_value().encode();tag=hmac.new(key,('document-email:'+str(data.company_id)+':document_copy:'+recipient).encode(),hashlib.sha256).hexdigest()
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'document-email-consent:'+str(data.company_id)+':'+tag})
        existing=(await self.db.execute(select(WorkflowRecord).join(Consent,Consent.id==WorkflowRecord.id).where(WorkflowRecord.company_id==data.company_id,Consent.recipient_hmac==tag,WorkflowRecord.branch_id==data.branch_id,WorkflowRecord.state=='granted'))).scalar_one_or_none()
        if existing:
            return await self.finish(data,'document_mail_consent',existing,proof,public(existing))
        await self.authority(data.company_id,data.branch_id);await require_new_write(self.db,data.company_id)
        record=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='delivery_mail_consent',state='granted',payload={'contract_version':'document-email-v1','channel':'smtp','purpose':'document_copy','recipient_hmac':tag})
        self.db.add(record);await self.db.flush([record]);self.db.add(Consent(id=record.id,company_id=data.company_id,branch_id=data.branch_id,recipient_hmac=tag,recipient_ciphertext=box.encrypt(recipient.encode())))
        return await self.finish(data,'document_mail_consent',record,proof,public(record))
    @atomic
    async def revoke(self,consent_id,data):
        await self.authority(data.company_id)
        old,proof=await self.begin(data,'document_mail_revoke',record_id=consent_id,license_required=False)
        await self.authority(data.company_id)
        if old:return old
        record=await self.record(data.company_id,consent_id,'delivery_mail_consent',True);self.version(record,data,{'granted'})
        await self.authority(data.company_id,record.branch_id)
        record.state='revoked';record.version+=1
        return await self.finish(data,'document_mail_revoke',record,proof,public(record))
    @atomic
    async def enqueue(self,data):
        authority=await self.authority(data.company_id,data.branch_id)
        output,raw=await OutputService(self.db,self.actor).download(data.company_id,data.output_id)
        if output.branch_id!=data.branch_id or output.payload['format']!='pdf' or output.payload['content_type']!='application/pdf':raise HTTPException(409,'Select the original PDF in its original branch')
        old,proof=await self.begin(data,'document_mail_enqueue',output.branch_id)
        await self.authority(data.company_id,output.branch_id)
        if old:return old
        from app.workflows.po_issue import require_current_po_mail
        config,box=self.configuration()
        if output.branch_id:await self.branch(data.company_id,output.branch_id)
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'document-email-budget:'+str(data.company_id)})
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'document-email-copy:{data.company_id}:{data.output_id}:{data.consent_id}'})
        consent=await self.record(data.company_id,data.consent_id,'delivery_mail_consent',True);private=await self.db.get(Consent,consent.id)
        if not private or consent.state!='granted' or consent.payload['channel']!='smtp' or consent.branch_id and consent.branch_id!=output.branch_id:raise HTTPException(403,'Current SMTP document consent does not cover this original copy')
        await require_current_po_mail(self.db,data.company_id,output)
        query=select(Job).where(Job.company_id==data.company_id,Job.output_id==output.id,Job.consent_id==consent.id)
        if data.resend_of_job_id:
            prior=await self.db.get(Job,data.resend_of_job_id);prior_record=await self.record(data.company_id,data.resend_of_job_id,'delivery_mail_job')
            if not data.resend_reason.strip() or not prior or prior.company_id!=data.company_id or prior.output_id!=output.id or prior.consent_id!=consent.id or prior_record.state not in {'submitted','rejected','cancelled','blocked'}:raise HTTPException(409,'Replacement needs explicit conclusive prior outcome and the same original output/consent; unknown is not retryable')
            query=query.where(Job.resend_of_id==prior.id)
        else:query=query.where(Job.resend_of_id.is_(None))
        existing=(await self.db.execute(query)).scalar_one_or_none()
        if existing:
            if existing.authority['actor_id']!=authority['actor_id']:raise HTTPException(403,'Original copy belongs to another actor; retain its evidence')
            record=await self.record(data.company_id,existing.id,'delivery_mail_job')
            return await self.finish(data,'document_mail_enqueue',record,proof,public(record,existing))
        pending=(await self.db.execute(select(func.count()).select_from(WorkflowRecord).join(Job,Job.id==WorkflowRecord.id).where(Job.company_id==data.company_id,WorkflowRecord.state.in_(['queued','deferred','claimed','sending','uncertain','blocked'])))).scalar_one()
        if pending>=MAX_PENDING_JOBS:raise HTTPException(409,'Pending document-copy limit reached; retain/reconcile existing jobs before adding more')
        try:recipient=box.decrypt(private.recipient_ciphertext).decode();address(recipient)
        except (InvalidToken,ValueError,UnicodeError):raise HTTPException(409,'Original consent encryption is unavailable; preserve it and explicitly review replacement') from None
        now=datetime.now(UTC);identity=uuid4();pdf_hash=hashlib.sha256(raw).hexdigest()
        envelope=DocumentEnvelope(identity,now,output.id,recipient,'Original business document copy','You requested a copy of this original business document. The attached PDF reuses its saved original bytes. This email is not payment or fiscal confirmation.',raw,pdf_hash)
        try:message_id,encoded=render_document(config,envelope)
        except ValueError:raise HTTPException(413,'Original PDF or encoded email exceeds supported attachment/message bounds; retain original download') from None
        fresh=await self.authority(data.company_id,data.branch_id);self.permission(data.company_id);await require_new_write(self.db,data.company_id)
        if fresh!=authority:raise HTTPException(403,'Original mail authority changed while waiting; retain the request')
        checksum=hashlib.sha256(encoded).hexdigest();payload={'contract_version':'document-email-v1','channel':'smtp','purpose':'document_copy','output_id':str(output.id),'document_id':output.payload['document_id'],'source_kind':output.payload['source_kind'],'source_digest':output.payload['source_digest'],'output_digest':pdf_hash,'consent_id':str(consent.id),'consent_version':consent.version,'message_id':message_id,'payload_sha256':checksum,'attachment_size_bytes':len(raw),'resend_of_job_id':str(data.resend_of_job_id) if data.resend_of_job_id else None}
        record=WorkflowRecord(id=identity,company_id=data.company_id,branch_id=output.branch_id,kind='delivery_mail_job',state='queued',payload=payload);self.db.add(record);await self.db.flush([record])
        encrypted={'created_at':now.isoformat(),'recipient':recipient,'subject':envelope.subject,'text':envelope.text,'pdf_sha256':pdf_hash}
        job=Job(id=identity,company_id=data.company_id,branch_id=output.branch_id,output_id=output.id,consent_id=consent.id,consent_version=consent.version,resend_of_id=data.resend_of_job_id,authority=authority,ciphertext=box.encrypt(json.dumps(encrypted,separators=(',',':')).encode()),attachment_sha256=pdf_hash,attachment_bytes=len(raw),payload_sha256=checksum,message_id=message_id,sender_snapshot=config.sender,transport_fingerprint=endpoint_fingerprint(config),attempt_count=0,created_at=now)
        self.db.add(job);await self.db.flush([job]);return await self.finish(data,'document_mail_enqueue',record,proof,public(record,job))
    @atomic
    async def cancel(self,job_id,data):
        await self.authority(data.company_id)
        old,proof=await self.begin(data,'document_mail_cancel',record_id=job_id,license_required=False)
        await self.authority(data.company_id)
        if old:return old
        record=await self.record(data.company_id,job_id,'delivery_mail_job',True);job=await self.db.get(Job,record.id);self.version(record,data,{'queued','deferred','claimed','blocked'})
        if job.authority['actor_id']!=str(proof['actor_id']):raise HTTPException(403,'Only the original currently authorized actor may cancel this copy')
        if not data.reason.strip():raise HTTPException(422,'An explicit cancellation reason is required')
        await self.authority(data.company_id,record.branch_id)
        job.lease_expires_at=None;transition(self.db,record,job,'cancelled','operator_cancelled')
        return await self.finish(data,'document_mail_cancel',record,proof,public(record,job))
    async def consents(self,company,branch=None,limit=100,offset=0):
        await self.authority(company,branch)
        rows=(await self.db.execute(select(WorkflowRecord,Consent).join(Consent,Consent.id==WorkflowRecord.id).where(WorkflowRecord.company_id==company,or_(WorkflowRecord.branch_id==branch,WorkflowRecord.branch_id.is_(None))).order_by(Consent.created_at.desc(),Consent.id).offset(offset).limit(limit))).all()
        settings=self.settings or get_settings();key=settings.business_email_key;box=None
        if key:
            try:
                from cryptography.fernet import Fernet
                box=Fernet(key.get_secret_value().encode())
            except ValueError:pass
        result=[]
        for record,private in rows:
            value=public(record);value['recipient_display']=None
            if box:
                try:value['recipient_display']=box.decrypt(private.recipient_ciphertext).decode()
                except (InvalidToken,UnicodeError):pass
            result.append(value)
        return result
    async def jobs(self,company,branch=None,limit=50,offset=0):
        await self.authority(company,branch)
        rows=(await self.db.execute(select(WorkflowRecord,Job).join(Job,Job.id==WorkflowRecord.id).where(WorkflowRecord.company_id==company,WorkflowRecord.branch_id==branch).order_by(Job.created_at.desc(),Job.id).offset(offset).limit(limit))).all()
        for record,job in rows:
            source=await self.record(company,job.output_id,'document_output');self.authorize_record(source)
        return [public(r,j) for r,j in rows]

async def claim_one(db,*,job_id=None,company_id=None,now=None):
    now=now or datetime.now(UTC);query=select(WorkflowRecord,Job).join(Job,Job.id==WorkflowRecord.id).where(WorkflowRecord.kind=='delivery_mail_job',WorkflowRecord.state.in_(['queued','deferred']),or_(Job.next_attempt_at.is_(None),Job.next_attempt_at<=now))
    if job_id:query=query.where(Job.id==job_id)
    if company_id:query=query.where(Job.company_id==company_id)
    pair=(await db.execute(query.order_by(Job.created_at,Job.id).limit(1).with_for_update(of=WorkflowRecord,skip_locked=True).execution_options(populate_existing=True))).first()
    if not pair:await db.commit();return None
    record,job=pair
    if job.attempt_count>=MAX_ATTEMPTS:transition(db,record,job,'rejected','retry_limit');await db.commit();return None
    job.attempt_count+=1;job.attempt_token=uuid4();job.lease_expires_at=now+timedelta(seconds=120);transition(db,record,job,'claimed','claimed');claim=Claim(job.id,job.attempt_token);await db.commit();return claim

async def start_submission(db,claim,*,config,box,now=None):
    now=now or datetime.now(UTC);job=await db.get(Job,claim.job_id,populate_existing=True)
    if not job:raise ClaimConflict('Original mail job unavailable')
    try:actor=await session_actor(db,job.company_id,job.authority,lock=True,now=now)
    except (HTTPException,ValueError,KeyError):actor=None
    consent=(await db.execute(select(WorkflowRecord).where(WorkflowRecord.id==job.consent_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    record=(await db.execute(select(WorkflowRecord).where(WorkflowRecord.id==job.id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none();await db.refresh(job)
    if not record or record.state!='claimed' or job.attempt_token!=claim.attempt_token or not job.lease_expires_at or job.lease_expires_at<=now:await db.rollback();raise ClaimConflict('Original claim expired or was replaced')
    if not actor or not consent or consent.state!='granted' or consent.version!=job.consent_version or consent.company_id!=job.company_id:
        job.lease_expires_at=None;transition(db,record,job,'cancelled','original_authority_or_consent_revoked');await db.commit();return None
    try:
        service=DocumentMailService(db,actor);await service.authority(job.company_id,job.branch_id);await require_new_write(db,job.company_id)
        original,raw=await OutputService(db,actor).download(job.company_id,job.output_id)
        from app.workflows.po_issue import require_current_po_mail
        await require_current_po_mail(db,job.company_id,original)
        envelope=decrypt_envelope(box,job,config,raw)
        if original.branch_id!=job.branch_id or raw!=envelope.pdf:raise ValueError('Original source output differs')
        private=await db.get(Consent,job.consent_id)
        if not private or box.decrypt(private.recipient_ciphertext).decode()!=envelope.recipient:raise ValueError('Original recipient differs')
    except (HTTPException,InvalidToken,ValueError,TypeError,KeyError):
        job.lease_expires_at=None;transition(db,record,job,'blocked','source_configuration_or_permission_requires_review');await db.commit();return None
    job.lease_expires_at=now+timedelta(seconds=120);transition(db,record,job,'sending','sending');await db.commit();return envelope

_ALLOWED={'submitted':{'smtp_submission_accepted'},'rejected':{'smtp_explicit_permanent_rejection','unexpected_smtp_response','tls_verification_failed','authentication_failed','smtp_authentication_encoding_unsupported','starttls_required'},'deferred':{'smtp_explicit_temporary_rejection','authentication_failed','smtp_connection_unavailable'},'uncertain':{'unexpected_smtp_response','tls_verification_failed','smtp_connection_outcome_unknown'}}
async def finish_submission(db,claim,outcome,*,now=None):
    now=now or datetime.now(UTC);pair=(await db.execute(select(WorkflowRecord,Job).join(Job,Job.id==WorkflowRecord.id).where(Job.id==claim.job_id).with_for_update(of=WorkflowRecord).execution_options(populate_existing=True))).first()
    if not pair:await db.rollback();raise ClaimConflict('Original mail job unavailable')
    record,job=pair
    if (job.attempt_token!=claim.attempt_token or job.message_id!=outcome.message_id or job.payload_sha256!=outcome.payload_sha256 or outcome.state not in _ALLOWED or outcome.reason not in _ALLOWED[outcome.state] or outcome.delivered or outcome.provider_message_id is not None or outcome.smtp_code is not None and (type(outcome.smtp_code) is not int or not 100<=outcome.smtp_code<=599) or outcome.state=='submitted' and outcome.smtp_code!=250):await db.rollback();raise ClaimConflict('Outcome does not match original bounded SMTP attempt')
    if record.state==outcome.state and job.last_outcome==outcome.reason and job.smtp_code==outcome.smtp_code:await db.commit();return record.state
    if record.state not in {'sending','uncertain'}:await db.rollback();raise ClaimConflict('Original attempt already has a different outcome')
    transition(db,record,job,outcome.state,outcome.reason);job.smtp_code=outcome.smtp_code;job.lease_expires_at=None
    if outcome.state=='submitted':job.submitted_at=now
    elif outcome.state=='deferred':job.next_attempt_at=now+timedelta(seconds=min(60*2**(job.attempt_count-1),300))
    await db.commit();return record.state

async def recover_stale_claims(db,*,job_id=None,company_id=None,now=None):
    now=now or datetime.now(UTC);query=select(WorkflowRecord,Job).join(Job,Job.id==WorkflowRecord.id).where(WorkflowRecord.state.in_(['claimed','sending']),Job.lease_expires_at<=now)
    if job_id:query=query.where(Job.id==job_id)
    if company_id:query=query.where(Job.company_id==company_id)
    pairs=(await db.execute(query.limit(100).with_for_update(of=WorkflowRecord,skip_locked=True).execution_options(populate_existing=True))).all()
    for record,job in pairs:
        if record.state=='claimed':transition(db,record,job,'deferred','claim_expired_before_send');job.next_attempt_at=now;job.attempt_token=None
        else:transition(db,record,job,'uncertain','sending_result_unknown')
        job.lease_expires_at=None
    await db.commit();return len(pairs)

async def submit_claim(db,claim,*,transport:SMTPDocumentTransport,box,provider_delivery_authorized=False):
    if provider_delivery_authorized is not True:raise PermissionError('Explicit provider-delivery authorization required')
    if not isinstance(transport,SMTPDocumentTransport):raise TypeError('Original PDF SMTP transport required')
    envelope=await start_submission(db,claim,config=transport.config,box=box)
    if envelope is None:return 'not_submitted'
    outcome=await asyncio.to_thread(transport.submit,envelope,provider_delivery_authorized=True)
    return await finish_submission(db,claim,outcome)
