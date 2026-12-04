"""Short-lived one-attempt bridge authority; no reusable cloud credential."""
from sqlalchemy import Column,String,Integer,ForeignKey,DateTime,CheckConstraint,Index,func,text
from sqlalchemy.dialects.postgresql import UUID,JSONB
from app.db.base import Base
class DesktopPrintGrant(Base):
    __tablename__='desktop_print_grants'
    __table_args__=(CheckConstraint("purpose IN ('enumerate','select','print','status') AND assignment_revision>0 AND octet_length(actor_snapshot::text)<=4096 AND expires_at<=credential_expires_at AND expires_at>created_at AND expires_at<=created_at+interval '30 seconds' AND request_sha256 ~ '^[a-f0-9]{64}$' AND token_hash ~ '^[a-f0-9]{64}$' AND ((redeemed_at IS NULL AND redemption_sha256 IS NULL AND attempt_id IS NULL) OR (redeemed_at>=created_at AND redeemed_at<expires_at AND redemption_sha256 IS NOT NULL AND redemption_sha256 ~ '^[a-f0-9]{64}$' AND attempt_id IS NOT NULL))",name='ck_desktop_print_grant_bounds'),CheckConstraint("(purpose='print' AND job_id IS NOT NULL AND station_id IS NOT NULL AND claim_hash IS NOT NULL AND claim_hash ~ '^[a-f0-9]{64}$' AND payload_hash IS NOT NULL AND payload_hash ~ '^[a-f0-9]{64}$' AND output_sha256 IS NOT NULL AND output_sha256 ~ '^[a-f0-9]{64}$' AND output_bytes IS NOT NULL AND output_bytes BETWEEN 1 AND 2097152 AND printer_id IS NOT NULL AND printer_id ~ '^[a-f0-9]{64}$') OR (purpose='status' AND job_id IS NOT NULL AND station_id IS NOT NULL AND payload_hash IS NOT NULL AND payload_hash ~ '^[a-f0-9]{64}$' AND claim_hash IS NULL AND output_sha256 IS NULL AND output_bytes IS NULL AND printer_id IS NULL) OR (purpose IN ('enumerate','select') AND job_id IS NULL AND station_id IS NULL AND claim_hash IS NULL AND payload_hash IS NULL AND output_sha256 IS NULL AND output_bytes IS NULL AND printer_id IS NULL)",name='ck_desktop_print_grant_purpose'),Index('uq_desktop_print_attempt','job_id','claim_hash',unique=True,postgresql_where=text("purpose='print'")))
    id=Column(UUID(as_uuid=True),primary_key=True)
    request_id=Column(UUID(as_uuid=True),nullable=False,unique=True)
    request_sha256=Column(String(64),nullable=False)
    token_hash=Column(String(64),nullable=False,unique=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    device_id=Column(UUID(as_uuid=True),ForeignKey('devices.id'),nullable=False)
    assignment_revision=Column(Integer,nullable=False)
    pairing_id=Column(UUID(as_uuid=True),nullable=False)
    origin=Column(String(200),nullable=False)
    purpose=Column(String(16),nullable=False)
    actor_snapshot=Column(JSONB,nullable=False)
    credential_expires_at=Column(DateTime(timezone=True),nullable=False)
    job_id=Column(UUID(as_uuid=True),ForeignKey('print_jobs.id'))
    station_id=Column(UUID(as_uuid=True),ForeignKey('printer_stations.id'))
    claim_hash=Column(String(64))
    payload_hash=Column(String(64))
    output_sha256=Column(String(64))
    output_bytes=Column(Integer)
    printer_id=Column(String(64))
    expires_at=Column(DateTime(timezone=True),nullable=False)
    created_at=Column(DateTime(timezone=True),server_default=func.clock_timestamp(),nullable=False)
    redeemed_at=Column(DateTime(timezone=True))
    redemption_sha256=Column(String(64))
    attempt_id=Column(UUID(as_uuid=True))
