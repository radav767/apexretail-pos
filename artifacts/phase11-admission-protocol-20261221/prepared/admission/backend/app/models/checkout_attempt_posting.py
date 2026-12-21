"""Immutable same-transaction admission→native financial posting link; BA owns DDL."""
from sqlalchemy import Column,String,Integer,ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
class CheckoutAttemptPosting(Base):
    __tablename__='pos_checkout_attempt_postings'
    attempt_id=Column(UUID(as_uuid=True),ForeignKey('pos_checkout_admissions_v2.attempt_id'),primary_key=True)
    client_sale_id=Column(UUID(as_uuid=True),nullable=False,unique=True)
    sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id',deferrable=True,initially='DEFERRED'),nullable=False,unique=True)
    native_fingerprint=Column(String(64),nullable=False)
    source_kind=Column(String(24),nullable=False)
    source_id=Column(UUID(as_uuid=True),nullable=False)
    source_version=Column(Integer,nullable=False)
    source_sha256=Column(String(64),nullable=False)
    profile_sha256=Column(String(64),nullable=False)
    original_queue_sha256=Column(String(64))
    original_queue_payload_sha256=Column(String(64))
    source_command_sha256=Column(String(64))
