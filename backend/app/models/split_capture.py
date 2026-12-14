"""Immutable original first-party capture/cancellation, separate from legacy DTOs."""
from sqlalchemy import Column,String,Integer,ForeignKey,DateTime,Text,func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
class SplitCaptureOrigin(Base):
    __tablename__='split_capture_origins'
    client_sale_id=Column(UUID(as_uuid=True),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    device_id=Column(UUID(as_uuid=True),ForeignKey('devices.id'),nullable=False)
    assignment_revision=Column(Integer,nullable=False)
    actor_type=Column(String(10),nullable=False)
    actor_id=Column(UUID(as_uuid=True),ForeignKey('employees.id'),nullable=False)
    pos_session_id=Column(UUID(as_uuid=True),ForeignKey('pos_sessions.id'),nullable=False)
    session_version=Column(Integer,nullable=False)
    outcome=Column(String(10),nullable=False)
    wrapper_json=Column(Text,nullable=False)
    wrapper_sha256=Column(String(64),nullable=False)
    native_json=Column(Text,nullable=False)
    native_fingerprint=Column(String(64),nullable=False)
    sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id'))
    result_json=Column(Text)
    result_sha256=Column(String(64))
    cancellation_json=Column(Text)
    cancellation_sha256=Column(String(64))
    reason=Column(String(500))
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.clock_timestamp())
