"""Immutable accounting preparation; no submission/provider result is stored here."""
from sqlalchemy import Column,String,Integer,ForeignKey,DateTime,Text,CheckConstraint,UniqueConstraint,func
from sqlalchemy.dialects.postgresql import UUID,JSONB
from app.db.base import Base
class AccountingMappingVersion(Base):
    __tablename__='accounting_mapping_versions'
    __table_args__=(UniqueConstraint('company_id','target_key','mapping_version',name='uq_account_mapping_version'),CheckConstraint('mapping_version>0',name='ck_account_mapping_version'))
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    target_key=Column(String(80),nullable=False)
    mapping_version=Column(Integer,nullable=False)
    payload=Column(JSONB,nullable=False)
    created_at=Column(DateTime(timezone=True),server_default=func.now(),nullable=False)
class AccountingOutboxIntent(Base):
    __tablename__='accounting_outbox_intents'
    __table_args__=(UniqueConstraint('company_id','target_key','source_sale_id',name='uq_account_intent_source'),CheckConstraint("status='prepared' AND source_kind='receipt_evidence' AND length(source_sha256)=64",name='ck_account_intent_unsubmitted'))
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    mapping_id=Column(UUID(as_uuid=True),ForeignKey('accounting_mapping_versions.id'),nullable=False)
    target_key=Column(String(80),nullable=False)
    source_sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id'),nullable=False)
    source_kind=Column(String(24),nullable=False)
    source_json=Column(Text,nullable=False)
    source_sha256=Column(String(64),nullable=False)
    status=Column(String(24),nullable=False)
    created_at=Column(DateTime(timezone=True),server_default=func.now(),nullable=False)
