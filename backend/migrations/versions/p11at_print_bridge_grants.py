"""One-attempt desktop print grants, no reusable cloud credential or physical receipt."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID,JSONB
revision='p11at_print_bridge_grants'
down_revision='p11as_document_mail'
branch_labels=depends_on=None

def upgrade():
    def uid(name,target=None,**kw):return s.Column(name,UUID(as_uuid=True),*([s.ForeignKey(target)] if target else []),**kw)
    op.create_table('desktop_print_grants',uid('id',primary_key=True),uid('request_id',nullable=False,unique=True),s.Column('request_sha256',s.String(64),nullable=False),s.Column('token_hash',s.String(64),nullable=False,unique=True),uid('company_id','companies.id',nullable=False),uid('branch_id','branches.id',nullable=False),uid('device_id','devices.id',nullable=False),s.Column('assignment_revision',s.Integer,nullable=False),uid('pairing_id',nullable=False),s.Column('origin',s.String(200),nullable=False),s.Column('purpose',s.String(16),nullable=False),s.Column('actor_snapshot',JSONB,nullable=False),s.Column('credential_expires_at',s.DateTime(timezone=True),nullable=False),uid('job_id','print_jobs.id'),uid('station_id','printer_stations.id'),s.Column('claim_hash',s.String(64)),s.Column('payload_hash',s.String(64)),s.Column('output_sha256',s.String(64)),s.Column('output_bytes',s.Integer),s.Column('printer_id',s.String(64)),s.Column('expires_at',s.DateTime(timezone=True),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.clock_timestamp()),s.Column('redeemed_at',s.DateTime(timezone=True)),s.Column('redemption_sha256',s.String(64)),uid('attempt_id'),s.CheckConstraint("purpose IN ('enumerate','select','print','status') AND assignment_revision>0 AND octet_length(actor_snapshot::text)<=4096 AND expires_at<=credential_expires_at AND expires_at>created_at AND expires_at<=created_at+interval '30 seconds' AND request_sha256 ~ '^[a-f0-9]{64}$' AND token_hash ~ '^[a-f0-9]{64}$' AND ((redeemed_at IS NULL AND redemption_sha256 IS NULL AND attempt_id IS NULL) OR (redeemed_at>=created_at AND redeemed_at<expires_at AND redemption_sha256 IS NOT NULL AND redemption_sha256 ~ '^[a-f0-9]{64}$' AND attempt_id IS NOT NULL))",name='ck_desktop_print_grant_bounds'),s.CheckConstraint("(purpose='print' AND job_id IS NOT NULL AND station_id IS NOT NULL AND claim_hash IS NOT NULL AND claim_hash ~ '^[a-f0-9]{64}$' AND payload_hash IS NOT NULL AND payload_hash ~ '^[a-f0-9]{64}$' AND output_sha256 IS NOT NULL AND output_sha256 ~ '^[a-f0-9]{64}$' AND output_bytes IS NOT NULL AND output_bytes BETWEEN 1 AND 2097152 AND printer_id IS NOT NULL AND printer_id ~ '^[a-f0-9]{64}$') OR (purpose='status' AND job_id IS NOT NULL AND station_id IS NOT NULL AND payload_hash IS NOT NULL AND payload_hash ~ '^[a-f0-9]{64}$' AND claim_hash IS NULL AND output_sha256 IS NULL AND output_bytes IS NULL AND printer_id IS NULL) OR (purpose IN ('enumerate','select') AND job_id IS NULL AND station_id IS NULL AND claim_hash IS NULL AND payload_hash IS NULL AND output_sha256 IS NULL AND output_bytes IS NULL AND printer_id IS NULL)",name='ck_desktop_print_grant_purpose'))
    op.create_index('uq_desktop_print_attempt','desktop_print_grants',['job_id','claim_hash'],unique=True,postgresql_where=s.text("purpose='print'"))
    op.execute("""CREATE FUNCTION preserve_desktop_print_grant() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Original print authority retained'; END IF;
      IF (to_jsonb(OLD)-ARRAY['redeemed_at','redemption_sha256','attempt_id']) IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['redeemed_at','redemption_sha256','attempt_id']) OR OLD.redeemed_at IS NOT NULL THEN RAISE EXCEPTION 'Original grant or redemption cannot be rewritten'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER desktop_print_grants_immutable BEFORE UPDATE OR DELETE ON desktop_print_grants FOR EACH ROW EXECUTE FUNCTION preserve_desktop_print_grant()')
    op.execute("""CREATE FUNCTION validate_desktop_print_grant() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE d record; j record; st record; p jsonb; u record; e record;
      BEGIN
        p=NEW.actor_snapshot;
        IF NEW.created_at>clock_timestamp()+interval '1 second' OR NEW.expires_at<=clock_timestamp() OR NEW.credential_expires_at<=clock_timestamp() OR NEW.origin !~ '^https://[^/?#@]+$'
          OR jsonb_typeof(p) IS DISTINCT FROM 'object' OR (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(p) k) IS DISTINCT FROM ARRAY['actor_assignment_revision','actor_device_id','actor_id','actor_type','business_session_id','pos_session_id','pos_token_hash','role','session_version']::text[]
          OR jsonb_typeof(p->'session_version') IS DISTINCT FROM 'number' THEN RAISE EXCEPTION 'Bounded original grant authority differs'; END IF;
        SELECT * INTO d FROM devices WHERE id=NEW.device_id;
        IF d.id IS NULL OR d.company_id IS DISTINCT FROM NEW.company_id OR d.branch_id IS DISTINCT FROM NEW.branch_id OR NOT d.active OR d.deleted OR d.removed_at IS NOT NULL OR d.deactivated_at IS NOT NULL OR d.assignment_revision IS DISTINCT FROM NEW.assignment_revision OR NOT EXISTS(SELECT FROM branches WHERE id=NEW.branch_id AND company_id=NEW.company_id AND active AND NOT deleted) THEN RAISE EXCEPTION 'Original target register no longer authorized'; END IF;
        IF p->>'actor_type'='user' THEN
          SELECT * INTO u FROM users WHERE id=(p->>'actor_id')::uuid;
          IF u.id IS NULL OR u.company_id IS DISTINCT FROM NEW.company_id OR NOT u.active OR u.deleted OR u.role NOT IN ('owner','administrator') OR u.role IS DISTINCT FROM p->>'role' OR u.session_version IS DISTINCT FROM (p->>'session_version')::int
            OR (p->>'business_session_id' IS NOT NULL AND NOT EXISTS(SELECT FROM business_sessions WHERE id=(p->>'business_session_id')::uuid AND user_id=u.id AND company_id=NEW.company_id AND audience='backoffice' AND session_version=u.session_version AND revoked_at IS NULL AND expires_at>clock_timestamp())) THEN RAISE EXCEPTION 'Original user grant no longer authorized'; END IF;
        ELSIF p->>'actor_type'='employee' THEN
          SELECT * INTO e FROM employees WHERE id=(p->>'actor_id')::uuid;
          IF e.id IS NULL OR e.company_id IS DISTINCT FROM NEW.company_id OR NOT e.active OR e.deleted OR e.role IS DISTINCT FROM p->>'role' OR e.session_version IS DISTINCT FROM (p->>'session_version')::int
            OR (p->>'pos_session_id' IS NOT NULL AND NOT EXISTS(SELECT FROM pos_sessions WHERE id=(p->>'pos_session_id')::uuid AND employee_id=e.id AND company_id=NEW.company_id AND token_hash=p->>'pos_token_hash' AND session_version=e.session_version AND revoked_at IS NULL AND expires_at>clock_timestamp())) THEN RAISE EXCEPTION 'Original employee grant no longer authorized'; END IF;
        ELSE RAISE EXCEPTION 'Unknown original actor'; END IF;
        IF NEW.job_id IS NOT NULL THEN
          SELECT * INTO j FROM print_jobs WHERE id=NEW.job_id;SELECT * INTO st FROM printer_stations WHERE id=NEW.station_id;
          IF j.id IS NULL OR st.id IS NULL OR j.company_id IS DISTINCT FROM NEW.company_id OR j.station_id IS DISTINCT FROM st.id OR st.company_id IS DISTINCT FROM NEW.company_id OR st.branch_id IS DISTINCT FROM NEW.branch_id OR st.device_id IS DISTINCT FROM NEW.device_id OR j.payload_hash IS DISTINCT FROM NEW.payload_hash THEN RAISE EXCEPTION 'Original immutable job source differs'; END IF;
          IF NEW.purpose='print' AND (NOT st.active OR j.status IS DISTINCT FROM 'sending' OR j.claim_hash IS DISTINCT FROM NEW.claim_hash OR j.payload->'printer'->>'transport' IS DISTINCT FROM 'system' OR j.payload->'printer'->>'address' IS DISTINCT FROM 'desktop:'||NEW.printer_id) THEN RAISE EXCEPTION 'Original output claim/queue differs'; END IF;
        END IF;
        RETURN NULL;
      END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER desktop_print_grants_bound AFTER INSERT OR UPDATE ON desktop_print_grants DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_desktop_print_grant()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON desktop_print_grants TO apex_user; GRANT UPDATE(redeemed_at,redemption_sha256,attempt_id) ON desktop_print_grants TO apex_user; END IF; END $$")

def downgrade():raise RuntimeError('Preserve original print grants, attempts, revocations and output evidence; recover forward')
