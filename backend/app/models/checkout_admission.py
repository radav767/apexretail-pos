"""Staged metadata foundation; no native writer enforcement is implied."""
from sqlalchemy import Column,String,Integer,Text,ForeignKey,DateTime,func,Index
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
class CheckoutAdmission(Base):
    __tablename__='pos_checkout_admissions'
    client_sale_id=Column(UUID(as_uuid=True),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    actor_type=Column(String(10),nullable=False)
    actor_id=Column(UUID(as_uuid=True),ForeignKey('employees.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    device_id=Column(UUID(as_uuid=True),ForeignKey('devices.id'),nullable=False)
    assignment_revision=Column(Integer,nullable=False)
    purpose=Column(String(32),nullable=False)
    declared_financial_sha256=Column(String(64),nullable=False)
    native_fingerprint=Column(String(64),nullable=False)
    wrapper_sha256=Column(String(64))
    state=Column(String(24),nullable=False)
    outcome_json=Column(Text)
    outcome_sha256=Column(String(64))
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.clock_timestamp())
    __table_args__=(Index('uq_pos_checkout_active_actor','company_id','actor_type','actor_id',unique=True,postgresql_where=state=='admitted'),)
