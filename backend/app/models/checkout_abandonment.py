"""Immutable original online UUID abandonment; never payment evidence."""
from sqlalchemy import Column, String, Integer, Text, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base


class CheckoutAbandonment(Base):
    __tablename__ = 'pos_checkout_abandonments'
    client_sale_id = Column(UUID(as_uuid=True), primary_key=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False)
    actor_type = Column(String(10), nullable=False)
    actor_id = Column(UUID(as_uuid=True), ForeignKey('employees.id'), nullable=False)
    branch_id = Column(UUID(as_uuid=True), ForeignKey('branches.id'), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey('devices.id'), nullable=False)
    assignment_revision = Column(Integer, nullable=False)
    declared_financial_sha256 = Column(String(64), nullable=False)
    native_fingerprint = Column(String(64))
    reason = Column(String(500), nullable=False)
    proof_json = Column(Text, nullable=False)
    proof_sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp())
