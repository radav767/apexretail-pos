"""Separately versioned authoritative slot; AX historical meaning is unchanged."""
from sqlalchemy import Column, String, Integer, Text, ForeignKey, DateTime, func, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base

class CheckoutAdmissionV2(Base):
    __tablename__ = 'pos_checkout_admissions_v2'
    attempt_id = Column(UUID(as_uuid=True), primary_key=True)
    client_sale_id = Column(UUID(as_uuid=True), nullable=False)
    generation = Column(Integer, nullable=False)
    predecessor_id = Column(UUID(as_uuid=True), ForeignKey('pos_checkout_admissions_v2.attempt_id'))
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False)
    actor_type = Column(String(10), nullable=False)
    actor_id = Column(UUID(as_uuid=True), nullable=False)
    branch_id = Column(UUID(as_uuid=True), ForeignKey('branches.id'), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey('devices.id'), nullable=False)
    assignment_revision = Column(Integer)
    command_branch_id = Column(UUID(as_uuid=True), nullable=False)
    command_device_id = Column(UUID(as_uuid=True))
    command_assignment_revision = Column(Integer)
    source_command_sha256 = Column(String(64))
    purpose = Column(String(24), nullable=False)
    source_id = Column(UUID(as_uuid=True), nullable=False)
    source_version = Column(Integer, nullable=False)
    source_sha256 = Column(String(64), nullable=False)
    declared_financial_sha256 = Column(String(64), nullable=False)
    native_fingerprint = Column(String(64), nullable=False)
    original_queue_sha256 = Column(String(64))
    original_queue_payload_sha256 = Column(String(64))
    profile_sha256 = Column(String(64), nullable=False)
    state = Column(String(16), nullable=False)
    outcome_json = Column(Text)
    outcome_sha256 = Column(String(64))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp())
    __table_args__ = (Index('uq_checkout_v2_active_actor', 'company_id', 'actor_type', 'actor_id',
                           unique=True, postgresql_where=state == 'admitted'),
        Index('uq_checkout_v2_active_native','client_sale_id',unique=True,postgresql_where=state=='admitted'),
        UniqueConstraint('client_sale_id','generation',name='uq_checkout_v2_native_generation'),
        UniqueConstraint('predecessor_id',name='uq_checkout_v2_successor'))
