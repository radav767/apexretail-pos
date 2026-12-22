"""Separate versioned multi-ingress actor slot; no AX rewrite or backfill."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11az_checkout_admission_v2'
down_revision='p11ay_checkout_abandonment'
branch_labels=depends_on=None
def upgrade():
    cols=[s.Column('attempt_id',UUID(as_uuid=True),primary_key=True),s.Column('client_sale_id',UUID(as_uuid=True),nullable=False),s.Column('generation',s.Integer,nullable=False),s.Column('predecessor_id',UUID(as_uuid=True),s.ForeignKey('pos_checkout_admissions_v2.attempt_id'))]
    for name,target in [('company_id','companies.id'),('branch_id','branches.id'),('device_id','devices.id')]:
        cols.append(s.Column(name,UUID(as_uuid=True),s.ForeignKey(target),nullable=False))
    cols += [s.Column('actor_type',s.String(10),nullable=False),s.Column('actor_id',UUID(as_uuid=True),nullable=False),
        s.Column('assignment_revision',s.Integer),s.Column('purpose',s.String(24),nullable=False),
        s.Column('source_id',UUID(as_uuid=True),nullable=False),s.Column('source_version',s.Integer,nullable=False)]
    cols += [s.Column(n,s.String(64),nullable=False) for n in ['source_sha256','declared_financial_sha256','native_fingerprint','profile_sha256']]
    cols += [s.Column('command_branch_id',UUID(as_uuid=True),nullable=False),s.Column('command_device_id',UUID(as_uuid=True)),s.Column('command_assignment_revision',s.Integer),s.Column('source_command_sha256',s.String(64))]
    cols += [s.Column('original_queue_sha256',s.String(64)),s.Column('original_queue_payload_sha256',s.String(64))]
    cols += [s.Column('state',s.String(16),nullable=False),s.Column('outcome_json',s.Text),s.Column('outcome_sha256',s.String(64)),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.clock_timestamp(),nullable=False)]
    op.create_table('pos_checkout_admissions_v2',*cols,
        s.CheckConstraint("actor_type IN ('employee','user') AND ((assignment_revision IS NOT NULL AND assignment_revision>=1) OR (purpose IN ('commerce-order','offline-auto','offline-manager') AND assignment_revision IS NULL)) AND source_version>=1 AND purpose IN ('legacy-online','split-capture','commerce-order','offline-auto','offline-manager')",name='ck_checkout_v2_scope'),
        s.CheckConstraint("(command_assignment_revision IS NULL OR command_assignment_revision>=1) AND (source_command_sha256 IS NULL OR source_command_sha256 ~ '^[a-f0-9]{64}$') AND (purpose NOT IN ('commerce-order','offline-manager') OR source_command_sha256 IS NOT NULL) AND ((purpose IN ('offline-auto','offline-manager') AND original_queue_sha256 ~ '^[a-f0-9]{64}$' AND original_queue_payload_sha256 ~ '^[a-f0-9]{64}$' AND original_queue_sha256 IS NOT NULL AND original_queue_payload_sha256 IS NOT NULL) OR (purpose NOT IN ('offline-auto','offline-manager') AND original_queue_sha256 IS NULL AND original_queue_payload_sha256 IS NULL))",name='ck_checkout_v2_command_scope'),
        s.CheckConstraint("source_sha256 ~ '^[a-f0-9]{64}$' AND declared_financial_sha256 ~ '^[a-f0-9]{64}$' AND native_fingerprint ~ '^[a-f0-9]{64}$' AND profile_sha256 ~ '^[a-f0-9]{64}$'",name='ck_checkout_v2_hashes'),
        s.CheckConstraint("(state='admitted' AND outcome_json IS NULL AND outcome_sha256 IS NULL) OR (state IN ('acknowledged','cancelled','retired','transferred') AND outcome_json IS NOT NULL AND outcome_sha256 IS NOT NULL AND octet_length(outcome_json) BETWEEN 2 AND 16384 AND outcome_sha256=encode(sha256(convert_to(outcome_json,'UTF8')),'hex'))",name='ck_checkout_v2_result'))
    op.create_unique_constraint('uq_checkout_v2_native_generation','pos_checkout_admissions_v2',['client_sale_id','generation'])
    op.create_unique_constraint('uq_checkout_v2_successor','pos_checkout_admissions_v2',['predecessor_id'])
    op.create_index('uq_checkout_v2_active_native','pos_checkout_admissions_v2',['client_sale_id'],unique=True,postgresql_where=s.text("state='admitted'"))
    op.create_index('uq_checkout_v2_active_actor','pos_checkout_admissions_v2',['company_id','actor_type','actor_id'],unique=True,postgresql_where=s.text("state='admitted'"))
    op.execute("""CREATE FUNCTION guard_checkout_admission_v2() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE command sale_command_receipts%ROWTYPE; prior pos_checkout_admissions_v2%ROWTYPE;
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Original admission evidence cannot be deleted';END IF;
      PERFORM pg_advisory_xact_lock(hashtextextended('phase11-sale:'||NEW.client_sale_id::text,0));
      IF TG_OP='INSERT' THEN
        IF NEW.predecessor_id IS NULL THEN
          IF NEW.generation<>1 OR EXISTS(SELECT 1 FROM pos_checkout_admissions_v2 WHERE client_sale_id=NEW.client_sale_id) THEN RAISE EXCEPTION 'Original first attempt generation required';END IF;
        ELSE
          SELECT * INTO prior FROM pos_checkout_admissions_v2 WHERE attempt_id=NEW.predecessor_id;
          IF NOT FOUND OR prior.state NOT IN ('retired','transferred') OR prior.purpose NOT IN ('commerce-order','offline-auto','offline-manager')
            OR prior.client_sale_id<>NEW.client_sale_id OR NEW.generation<>prior.generation+1
            OR (prior.state='retired' AND (prior.company_id,prior.actor_type,prior.actor_id,prior.branch_id,prior.device_id,prior.assignment_revision,prior.purpose,prior.source_id)
              IS DISTINCT FROM (NEW.company_id,NEW.actor_type,NEW.actor_id,NEW.branch_id,NEW.device_id,NEW.assignment_revision,NEW.purpose,NEW.source_id))
            OR (prior.state='transferred' AND (prior.purpose<>'offline-auto' OR NEW.purpose<>'offline-manager' OR prior.company_id<>NEW.company_id OR prior.source_id<>NEW.source_id OR prior.original_queue_sha256 IS DISTINCT FROM NEW.original_queue_sha256 OR prior.original_queue_payload_sha256 IS DISTINCT FROM NEW.original_queue_payload_sha256 OR prior.outcome_json::jsonb->>'successor_attempt_id' IS DISTINCT FROM NEW.attempt_id::text))
            OR NEW.source_version<prior.source_version THEN RAISE EXCEPTION 'Exact retired original predecessor required';END IF;
        END IF;
        IF NEW.state<>'admitted'
          OR NOT EXISTS(SELECT 1 FROM branches WHERE id=NEW.command_branch_id AND company_id=NEW.company_id)
          OR (NEW.command_device_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM devices WHERE id=NEW.command_device_id AND company_id=NEW.company_id AND branch_id=NEW.command_branch_id))
          OR NOT EXISTS(SELECT 1 FROM branches WHERE id=NEW.branch_id AND company_id=NEW.company_id)
          OR NOT EXISTS(SELECT 1 FROM devices WHERE id=NEW.device_id AND company_id=NEW.company_id AND branch_id=NEW.branch_id)
          OR (NEW.actor_type='employee' AND NOT EXISTS(SELECT 1 FROM employees WHERE id=NEW.actor_id AND company_id=NEW.company_id))
          OR (NEW.actor_type='user' AND NOT EXISTS(SELECT 1 FROM users WHERE id=NEW.actor_id AND company_id=NEW.company_id))
          OR EXISTS(SELECT 1 FROM pos_checkout_abandonments WHERE client_sale_id=NEW.client_sale_id)
          OR EXISTS(SELECT 1 FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id)
          OR EXISTS(SELECT 1 FROM refund_command_receipts WHERE request_id=NEW.client_sale_id)
          OR EXISTS(SELECT 1 FROM sales WHERE client_sale_id=NEW.client_sale_id)
          THEN RAISE EXCEPTION 'Original admission scope/evidence conflicts';END IF;
      ELSE
        IF OLD.state<>'admitted' OR NEW.state NOT IN ('acknowledged','cancelled','retired','transferred')
          OR (to_jsonb(NEW)-ARRAY['state','outcome_json','outcome_sha256']) IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['state','outcome_json','outcome_sha256'])
          THEN RAISE EXCEPTION 'Original admission identities and terminal proof are immutable';END IF;
        IF NEW.state='acknowledged' THEN
          SELECT * INTO command FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id;
          IF NOT FOUND OR (command.company_id,command.actor_type,command.actor_id,command.branch_id,command.device_id,command.assignment_revision,command.payload_hash)
             IS DISTINCT FROM (NEW.company_id,NEW.actor_type,NEW.actor_id,NEW.command_branch_id,NEW.command_device_id,NEW.command_assignment_revision,NEW.native_fingerprint)
            OR NEW.outcome_json::jsonb->>'sale_id' IS DISTINCT FROM command.sale_id::text
            THEN RAISE EXCEPTION 'Exact original native command proof required';END IF;
        ELSIF NEW.state='transferred' THEN
          IF NEW.purpose<>'offline-auto' OR NEW.original_queue_sha256 IS NULL
            OR EXISTS(SELECT 1 FROM sales WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM refund_command_receipts WHERE request_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM pos_checkout_abandonments WHERE client_sale_id=NEW.client_sale_id)
            OR NEW.outcome_json::jsonb->>'status' IS DISTINCT FROM 'transferred'
            OR NEW.outcome_json::jsonb->>'attempt_id' IS DISTINCT FROM NEW.attempt_id::text
            OR NEW.outcome_json::jsonb->>'original_queue_sha256' IS DISTINCT FROM NEW.original_queue_sha256
            OR NEW.outcome_json::jsonb->>'successor_attempt_id' IS NULL
            THEN RAISE EXCEPTION 'Exact original offline transfer proof required';END IF;
        ELSIF NEW.state='retired' THEN
          IF NEW.purpose NOT IN ('commerce-order','offline-auto','offline-manager')
            OR EXISTS(SELECT 1 FROM sales WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM refund_command_receipts WHERE request_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM split_capture_origins WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM pos_checkout_abandonments WHERE client_sale_id=NEW.client_sale_id)
            OR NEW.outcome_json::jsonb->>'status' IS DISTINCT FROM 'retired'
            OR NEW.outcome_json::jsonb->'no_financial_commit' IS DISTINCT FROM 'true'::jsonb
            OR NEW.outcome_json::jsonb->>'attempt_id' IS DISTINCT FROM NEW.attempt_id::text
            THEN RAISE EXCEPTION 'Exact no-financial-effect original domain retirement required';END IF;
        ELSE
          IF NEW.outcome_json::jsonb->>'status' IS DISTINCT FROM 'cancelled'
            OR NEW.outcome_json::jsonb->>'attempt_id' IS DISTINCT FROM NEW.attempt_id::text
            OR NEW.outcome_json::jsonb->>'client_sale_id' IS DISTINCT FROM NEW.client_sale_id::text
            OR NEW.outcome_json::jsonb->>'purpose' IS DISTINCT FROM NEW.purpose
            OR NEW.outcome_json::jsonb->'permanent_native_fence' IS DISTINCT FROM 'true'::jsonb
            OR EXISTS(SELECT 1 FROM sales WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id)
            OR EXISTS(SELECT 1 FROM refund_command_receipts WHERE request_id=NEW.client_sale_id)
            OR NOT (
              (NEW.purpose='legacy-online' AND EXISTS(SELECT 1 FROM pos_checkout_abandonments a
                WHERE (a.client_sale_id,a.company_id,a.actor_type,a.actor_id,a.branch_id,a.device_id,a.assignment_revision,a.declared_financial_sha256)
                  IS NOT DISTINCT FROM (NEW.client_sale_id,NEW.company_id,NEW.actor_type,NEW.actor_id,NEW.branch_id,NEW.device_id,NEW.assignment_revision,NEW.declared_financial_sha256)
                  AND a.proof_sha256=encode(sha256(convert_to(a.proof_json,'UTF8')),'hex')
                  AND NEW.outcome_json::jsonb->>'source_proof_sha256'=a.proof_sha256))
              OR (NEW.purpose='split-capture' AND EXISTS(SELECT 1 FROM split_capture_origins o
                WHERE (o.client_sale_id,o.company_id,o.actor_type,o.actor_id,o.branch_id,o.device_id,o.assignment_revision,o.native_fingerprint,o.wrapper_sha256)
                  IS NOT DISTINCT FROM (NEW.client_sale_id,NEW.company_id,NEW.actor_type,NEW.actor_id,NEW.branch_id,NEW.device_id,NEW.assignment_revision,NEW.native_fingerprint,NEW.source_sha256)
                  AND o.outcome='cancelled' AND o.sale_id IS NULL AND o.cancellation_json IS NOT NULL
                  AND o.cancellation_sha256=encode(sha256(convert_to(o.cancellation_json,'UTF8')),'hex')
                  AND NEW.outcome_json::jsonb->>'source_proof_sha256'=o.cancellation_sha256))
            ) THEN RAISE EXCEPTION 'Exact original permanent cancellation required';END IF;
        END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER checkout_admission_v2_guard BEFORE INSERT OR UPDATE OR DELETE ON pos_checkout_admissions_v2 FOR EACH ROW EXECUTE FUNCTION guard_checkout_admission_v2()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON pos_checkout_admissions_v2 TO apex_user; GRANT UPDATE(state,outcome_json,outcome_sha256) ON pos_checkout_admissions_v2 TO apex_user; END IF; END $$")
def downgrade():raise RuntimeError('Forward recovery only; retain admission and revocation evidence')
