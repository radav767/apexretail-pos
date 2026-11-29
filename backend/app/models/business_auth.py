"""Business identity credentials; never shared with platform authentication."""
import uuid
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, LargeBinary, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base


class BusinessSession(Base):
    __tablename__ = 'business_sessions'
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False, index=True)
    session_version = Column(Integer, nullable=False)
    remembered = Column(Boolean, nullable=False, default=False)
    audience = Column(String(30), nullable=False, default='backoffice')
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True))


class BusinessRefreshCredential(Base):
    __tablename__ = 'business_refresh_credentials'
    token_hash = Column(String(64), primary_key=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey('business_sessions.id'), nullable=False, index=True)
    consumed_at = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True), nullable=False)


class PasswordResetGrant(Base):
    __tablename__ = 'business_password_resets'
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False)
    session_version = Column(Integer, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))


class BusinessEmailOutbox(Base):
    __tablename__ = 'business_email_outbox'
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False)
    ciphertext = Column(LargeBinary, nullable=False)
    status = Column(String(20), nullable=False, default='queued')
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    sink_written_at = Column(DateTime(timezone=True))
    delivery_channel = Column(String(20), nullable=False, default='test_sink', server_default='test_sink')
    attempt_count = Column(Integer, nullable=False, default=0, server_default='0')
    attempt_token = Column(UUID(as_uuid=True))
    lease_expires_at = Column(DateTime(timezone=True))
    next_attempt_at = Column(DateTime(timezone=True))
    message_id = Column(String(255))
    payload_sha256 = Column(String(64))
    sender_snapshot = Column(String(254))
    last_outcome = Column(String(64))
    smtp_code = Column(Integer)
    submitted_at = Column(DateTime(timezone=True))


class BusinessAuthThrottle(Base):
    __tablename__ = 'business_auth_throttles'
    bucket = Column(String(64), primary_key=True)
    attempts = Column(Integer, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class BackofficeHandoff(Base):
    __tablename__ = 'business_backoffice_handoffs'
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey('companies.id'), nullable=False)
    branch_id = Column(UUID(as_uuid=True), ForeignKey('branches.id'), nullable=False)
    source_session_id = Column(UUID(as_uuid=True), ForeignKey('business_sessions.id'))
    session_version = Column(Integer, nullable=False)
    role = Column(String(40), nullable=False)
    audience = Column(String(30), nullable=False, default='backoffice')
    receiver_hash = Column(String(64))
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))
