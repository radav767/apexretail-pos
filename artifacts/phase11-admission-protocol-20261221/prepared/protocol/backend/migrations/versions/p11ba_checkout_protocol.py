"""Owner-only sticky protocol activation and immutable actual posting links."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11ba_checkout_protocol'
down_revision='p11az_checkout_admission_v2'
branch_labels=depends_on=None

def upgrade():
    op.create_table('pos_checkout_protocol_activations',
        s.Column('generation',s.Integer,primary_key=True),s.Column('previous_sha256',s.String(64)),
        s.Column('record_json',s.Text,nullable=False),s.Column('record_sha256',s.String(64),nullable=False),
        s.Column('database_name',s.String(100),nullable=False),s.Column('synthetic',s.Boolean,nullable=False),
        s.Column('protocol',s.String(32),nullable=False),s.Column('profile_sha256',s.String(64),nullable=False),
        s.Column('activation_sha256',s.String(64),nullable=False),s.Column('release_marker_sha256',s.String(64),nullable=False),
        s.Column('source_commit',s.String(40),nullable=False),s.Column('schema_head',s.String(63),nullable=False),
        s.Column('code_sha256',s.String(64),nullable=False),s.Column('artifact_sha256',s.String(64),nullable=False),
        s.Column('runtime_lock_sha256',s.String(64),nullable=False),s.Column('public_ring_sha256',s.String(64),nullable=False),
        s.Column('configuration_sha256',s.String(64),nullable=False),s.Column('plan_sha256',s.String(64),nullable=False),
        s.Column('full_scope_review_sha256',s.String(64),nullable=False))
    op.execute("""CREATE FUNCTION guard_checkout_protocol_activation() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE prior pos_checkout_protocol_activations%ROWTYPE; expected jsonb; digest_value text;
    BEGIN
      IF TG_OP<>'INSERT' OR current_user<>'postgres' THEN RAISE EXCEPTION 'Owner-only append-only protocol activation';END IF;
      PERFORM pg_advisory_xact_lock(1100110012);
      SELECT * INTO prior FROM pos_checkout_protocol_activations ORDER BY generation DESC LIMIT 1;
      IF NEW.generation<>COALESCE(prior.generation,0)+1 OR NEW.previous_sha256 IS DISTINCT FROM prior.record_sha256
        THEN RAISE EXCEPTION 'Exact activation predecessor required';END IF;
      IF prior.protocol='admission-required-v2' AND NEW.protocol<>'admission-required-v2'
        THEN RAISE EXCEPTION 'Mandatory admission cannot downgrade';END IF;
      IF NEW.database_name<>current_database() OR NEW.protocol NOT IN ('legacy-reviewed-v1','admission-required-v2')
        OR (NOT NEW.synthetic AND (current_database()<>'apexretail_pos' OR current_setting('port')<>'5432' OR NEW.protocol<>'admission-required-v2'))
        OR (NEW.synthetic AND (current_database()='apexretail_pos' OR NOT (current_database() LIKE 'apexretail_phase7c_test_%' OR current_database() LIKE 'apex_phase11_release_%')))
        THEN RAISE EXCEPTION 'Activation target/protocol mismatch';END IF;
      IF NEW.schema_head<>(SELECT version_num FROM alembic_version) OR NEW.source_commit !~ '^[a-f0-9]{40}$'
        THEN RAISE EXCEPTION 'Actual source/schema activation required';END IF;
      FOREACH digest_value IN ARRAY ARRAY[NEW.profile_sha256,NEW.activation_sha256,NEW.release_marker_sha256,NEW.code_sha256,
        NEW.artifact_sha256,NEW.runtime_lock_sha256,NEW.public_ring_sha256,NEW.configuration_sha256,NEW.plan_sha256,NEW.full_scope_review_sha256] LOOP
        IF digest_value IS NULL OR digest_value !~ '^[a-f0-9]{64}$' THEN RAISE EXCEPTION 'Exact activation identity required';END IF;
      END LOOP;
      expected=to_jsonb(NEW)-ARRAY['record_json','record_sha256'];
      IF octet_length(NEW.record_json) NOT BETWEEN 2 AND 16384 OR NEW.record_json::jsonb IS DISTINCT FROM expected
        OR NEW.record_sha256<>encode(sha256(convert_to(NEW.record_json,'UTF8')),'hex')
        THEN RAISE EXCEPTION 'Exact activation record required';END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER checkout_protocol_activation_guard BEFORE INSERT OR UPDATE OR DELETE ON pos_checkout_protocol_activations FOR EACH ROW EXECUTE FUNCTION guard_checkout_protocol_activation()')
    op.execute("""CREATE FUNCTION checkout_protocol_required() RETURNS boolean LANGUAGE plpgsql STABLE AS $$
    DECLARE value text;
    BEGIN
      SELECT protocol INTO value FROM pos_checkout_protocol_activations ORDER BY generation DESC LIMIT 1;
      IF value IS NULL THEN RAISE EXCEPTION 'Protected protocol activation missing';END IF;
      RETURN value='admission-required-v2';
    END $$""")
    cols=[s.Column('attempt_id',UUID(as_uuid=True),s.ForeignKey('pos_checkout_admissions_v2.attempt_id'),primary_key=True),
        s.Column('client_sale_id',UUID(as_uuid=True),nullable=False,unique=True),
        s.Column('sale_id',UUID(as_uuid=True),s.ForeignKey('sales.id',deferrable=True,initially='DEFERRED'),nullable=False,unique=True)]
    for name in ['native_fingerprint','source_sha256','profile_sha256']:cols.append(s.Column(name,s.String(64),nullable=False))
    cols.extend([s.Column('source_kind',s.String(24),nullable=False),s.Column('source_id',UUID(as_uuid=True),nullable=False),
        s.Column('source_version',s.Integer,nullable=False),s.Column('original_queue_sha256',s.String(64)),s.Column('source_command_sha256',s.String(64)),s.Column('original_queue_payload_sha256',s.String(64))])
    op.create_table('pos_checkout_attempt_postings',*cols)
    op.execute("""CREATE FUNCTION guard_checkout_posting_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Actual attempt posting is immutable';END IF;RETURN NEW;END $$""")
    op.execute('CREATE TRIGGER checkout_posting_immutable BEFORE INSERT OR UPDATE OR DELETE ON pos_checkout_attempt_postings FOR EACH ROW EXECUTE FUNCTION guard_checkout_posting_immutable()')
    op.execute("""CREATE FUNCTION require_actual_checkout_posting() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE p pos_checkout_attempt_postings%ROWTYPE; a pos_checkout_admissions_v2%ROWTYPE;
      c sale_command_receipts%ROWTYPE; sale sales%ROWTYPE; config pos_checkout_protocol_activations%ROWTYPE;
    BEGIN
      IF TG_TABLE_NAME='sales' THEN
        IF NEW.original_sale_id IS NOT NULL THEN RETURN NULL;END IF;
        SELECT * INTO sale FROM sales WHERE id=NEW.id;
      ELSE SELECT * INTO sale FROM sales WHERE id=NEW.sale_id;END IF;
      IF NOT checkout_protocol_required() THEN
        IF TG_TABLE_NAME<>'sales' THEN RAISE EXCEPTION 'Legacy activation cannot mint qualified posting links';END IF;
        RETURN NULL;
      END IF;
      SELECT * INTO config FROM pos_checkout_protocol_activations ORDER BY generation DESC LIMIT 1;
      SELECT * INTO p FROM pos_checkout_attempt_postings WHERE sale_id=sale.id;
      IF NOT FOUND THEN RAISE EXCEPTION 'Actual original attempt posting required';END IF;
      SELECT * INTO a FROM pos_checkout_admissions_v2 WHERE attempt_id=p.attempt_id;
      SELECT * INTO c FROM sale_command_receipts WHERE client_sale_id=p.client_sale_id;
      IF a.attempt_id IS NULL OR a.state<>'admitted' OR c.client_sale_id IS NULL OR sale.id IS NULL
        OR (p.client_sale_id,p.native_fingerprint,p.source_kind,p.source_id,p.source_version,p.source_sha256,p.profile_sha256,p.original_queue_sha256,p.original_queue_payload_sha256,p.source_command_sha256)
          IS DISTINCT FROM (a.client_sale_id,a.native_fingerprint,a.purpose,a.source_id,a.source_version,a.source_sha256,a.profile_sha256,a.original_queue_sha256,a.original_queue_payload_sha256,a.source_command_sha256)
        OR (c.company_id,c.actor_type,c.actor_id,c.payload_hash,c.sale_id,c.branch_id,c.device_id,c.assignment_revision)
          IS DISTINCT FROM (a.company_id,a.actor_type,a.actor_id,a.native_fingerprint,sale.id,a.command_branch_id,a.command_device_id,a.command_assignment_revision)
        OR (sale.branch_id,sale.device_id) IS DISTINCT FROM (a.command_branch_id,a.command_device_id)
        OR sale.client_sale_id IS DISTINCT FROM p.client_sale_id OR sale.company_id IS DISTINCT FROM a.company_id
        OR p.profile_sha256<>config.profile_sha256
        THEN RAISE EXCEPTION 'Actual attempt/native/profile linkage differs';END IF;
      IF a.assignment_revision IS NULL AND a.purpose NOT IN ('commerce-order','offline-auto','offline-manager')
        THEN RAISE EXCEPTION 'Unqualified nullable attribution';END IF;
      IF a.purpose='commerce-order' AND NOT EXISTS(SELECT FROM commerce_orders o WHERE o.id=a.source_id
        AND o.id=p.client_sale_id AND o.company_id=a.company_id AND o.status='settled' AND o.version=a.source_version+1
        AND o.sale_id=sale.id AND o.settlement_actor_type=a.actor_type AND o.settlement_actor_id=a.actor_id
        AND o.settlement_payload_hash=p.source_command_sha256)
        THEN RAISE EXCEPTION 'Actual order settlement proof required';END IF;
      IF a.purpose='offline-manager' AND NOT EXISTS(SELECT FROM offline_sale_resolutions r JOIN shift_command_receipts q
        ON q.resolution_id=r.id AND q.company_id=r.company_id AND q.kind='resolution'
        WHERE r.company_id=a.company_id AND r.client_sale_id=p.client_sale_id AND r.sale_id=sale.id
        AND r.action='post_to_original_shift' AND r.original_shift_id=a.source_id AND q.shift_id=r.original_shift_id
        AND r.original_shift_id=sale.shift_id AND r.original_employee_id=sale.employee_id AND r.original_device_id=sale.device_id
        AND r.payload_sha256=p.original_queue_payload_sha256
        AND q.actor_type=a.actor_type AND q.actor_id=a.actor_id AND q.payload_hash=p.source_command_sha256
        AND ((a.actor_type='user' AND r.resolved_by_user_id=a.actor_id) OR (a.actor_type='employee' AND r.resolved_by_employee_id=a.actor_id)))
        THEN RAISE EXCEPTION 'Actual manager resolution journal required';END IF;
      RETURN NULL;
    END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER actual_checkout_sale AFTER INSERT ON sales DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION require_actual_checkout_posting()')
    op.execute('CREATE CONSTRAINT TRIGGER actual_checkout_link AFTER INSERT ON pos_checkout_attempt_postings DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION require_actual_checkout_posting()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT ON pos_checkout_protocol_activations TO apex_user; GRANT SELECT,INSERT ON pos_checkout_attempt_postings TO apex_user;END IF;END $$")

def downgrade():raise RuntimeError('Forward recovery only; mandatory protocol and posting evidence must survive')
