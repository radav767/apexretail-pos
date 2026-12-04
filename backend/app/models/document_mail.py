"""Separate consent/original SMTP job metadata; no sink/reset channel promotion."""
from sqlalchemy import Column,String,Integer,ForeignKey,LargeBinary,DateTime,UniqueConstraint,CheckConstraint,Index,text,func
from sqlalchemy.dialects.postgresql import UUID,JSONB
from app.db.base import Base

class DocumentMailConsent(Base):
    __tablename__='document_mail_consents'
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False,index=True)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'))
    recipient_hmac=Column(String(64),nullable=False)
    recipient_ciphertext=Column(LargeBinary,nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())

class DocumentMailJob(Base):
    __tablename__='document_mail_jobs'
    __table_args__=(Index('uq_document_mail_root','output_id','consent_id',unique=True,postgresql_where=text('resend_of_id IS NULL')),UniqueConstraint('resend_of_id',name='uq_document_mail_resend_once'),CheckConstraint("attempt_count BETWEEN 0 AND 3 AND attachment_bytes BETWEEN 5 AND 1000000",name='ck_document_mail_job_bounds'))
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False,index=True)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'))
    output_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False,index=True)
    consent_id=Column(UUID(as_uuid=True),ForeignKey('document_mail_consents.id'),nullable=False)
    consent_version=Column(Integer,nullable=False)
    resend_of_id=Column(UUID(as_uuid=True),ForeignKey('document_mail_jobs.id'))
    authority=Column(JSONB,nullable=False)
    ciphertext=Column(LargeBinary,nullable=False)
    attachment_sha256=Column(String(64),nullable=False)
    attachment_bytes=Column(Integer,nullable=False)
    payload_sha256=Column(String(64),nullable=False)
    message_id=Column(String(255),nullable=False)
    sender_snapshot=Column(String(254),nullable=False)
    transport_fingerprint=Column(String(64),nullable=False)
    attempt_count=Column(Integer,nullable=False,default=0,server_default='0')
    attempt_token=Column(UUID(as_uuid=True))
    lease_expires_at=Column(DateTime(timezone=True))
    next_attempt_at=Column(DateTime(timezone=True))
    last_outcome=Column(String(64))
    smtp_code=Column(Integer)
    submitted_at=Column(DateTime(timezone=True))
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())

class DocumentMailEvent(Base):
    __tablename__='document_mail_events'
    id=Column(UUID(as_uuid=True),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False,index=True)
    job_id=Column(UUID(as_uuid=True),ForeignKey('document_mail_jobs.id'),nullable=False,index=True)
    attempt_token=Column(UUID(as_uuid=True))
    attempt_index=Column(Integer,nullable=False)
    state=Column(String(24),nullable=False)
    reason=Column(String(64),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
