"""Durable reset-email attempts without enabling a live transport/worker."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11ad_recovery_submission'
down_revision='p11ac_quote_refund_evidence'
branch_labels=depends_on=None

def upgrade():
    columns=[s.Column('attempt_count',s.Integer(),nullable=False,server_default='0'),
        s.Column('attempt_token',UUID(as_uuid=True)),s.Column('lease_expires_at',s.DateTime(timezone=True)),
        s.Column('next_attempt_at',s.DateTime(timezone=True)),s.Column('message_id',s.String(255)),
        s.Column('payload_sha256',s.String(64)),s.Column('sender_snapshot',s.String(254)),
        s.Column('last_outcome',s.String(64)),s.Column('smtp_code',s.Integer()),s.Column('submitted_at',s.DateTime(timezone=True))]
    for column in columns:op.add_column('business_email_outbox',column)
    op.create_index('ix_business_email_outbox_due','business_email_outbox',['status','next_attempt_at','created_at'])
    op.create_check_constraint('ck_business_email_attempts','business_email_outbox','attempt_count >= 0')
    op.execute("""CREATE FUNCTION preserve_business_email_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Original business email evidence cannot be deleted'; END IF;
      IF NEW.id IS DISTINCT FROM OLD.id OR NEW.user_id IS DISTINCT FROM OLD.user_id
         OR NEW.company_id IS DISTINCT FROM OLD.company_id OR NEW.created_at IS DISTINCT FROM OLD.created_at
         OR NEW.attempt_count < OLD.attempt_count
         OR (OLD.payload_sha256 IS NOT NULL AND (NEW.payload_sha256 IS DISTINCT FROM OLD.payload_sha256
             OR NEW.message_id IS DISTINCT FROM OLD.message_id OR NEW.sender_snapshot IS DISTINCT FROM OLD.sender_snapshot
             OR (NEW.ciphertext IS DISTINCT FROM OLD.ciphertext AND NEW.ciphertext <> ''::bytea)))
         OR (OLD.submitted_at IS NOT NULL AND NEW.submitted_at IS DISTINCT FROM OLD.submitted_at)
      THEN RAISE EXCEPTION 'Original business email evidence is immutable'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_business_email_evidence BEFORE UPDATE OR DELETE ON business_email_outbox FOR EACH ROW EXECUTE FUNCTION preserve_business_email_evidence()')

def downgrade():
    raise RuntimeError('Retain original mail attempts, uncertain outcomes and reset revocations; use forward recovery')
