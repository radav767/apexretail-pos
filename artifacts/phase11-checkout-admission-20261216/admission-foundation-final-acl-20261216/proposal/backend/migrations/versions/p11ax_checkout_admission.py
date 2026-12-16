"""Unregistered metadata-only checkout foundation; native enforcement is absent."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11ax_checkout_admission'
down_revision='p11aw_split_capture_receipt'
branch_labels=depends_on=None
def upgrade():
    uid=lambda name,target=None,**kw:s.Column(name,UUID(as_uuid=True),*( [s.ForeignKey(target)] if target else []),**kw)
    op.create_table('pos_checkout_admissions',uid('client_sale_id',primary_key=True),uid('company_id','companies.id',nullable=False),s.Column('actor_type',s.String(10),nullable=False),uid('actor_id','employees.id',nullable=False),uid('branch_id','branches.id',nullable=False),uid('device_id','devices.id',nullable=False),s.Column('assignment_revision',s.Integer,nullable=False),s.Column('purpose',s.String(32),nullable=False),s.Column('declared_financial_sha256',s.String(64),nullable=False),s.Column('native_fingerprint',s.String(64),nullable=False),s.Column('wrapper_sha256',s.String(64)),s.Column('state',s.String(24),nullable=False),s.Column('outcome_json',s.Text),s.Column('outcome_sha256',s.String(64)),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.clock_timestamp(),nullable=False),
      s.CheckConstraint("actor_type='employee' AND assignment_revision>=1 AND declared_financial_sha256 ~ '^[a-f0-9]{64}$' AND native_fingerprint ~ '^[a-f0-9]{64}$' AND ((purpose='legacy-online-sale' AND wrapper_sha256 IS NULL) OR (purpose='split-capture' AND wrapper_sha256 IS NOT NULL AND wrapper_sha256 ~ '^[a-f0-9]{64}$'))",name='ck_checkout_admission_scope'),
      s.CheckConstraint("(state='admitted' AND outcome_json IS NULL AND outcome_sha256 IS NULL) OR (state IN ('acknowledged','metadata-abandoned') AND outcome_json IS NOT NULL AND outcome_sha256 IS NOT NULL AND octet_length(outcome_json) BETWEEN 2 AND 16384 AND outcome_sha256=encode(sha256(convert_to(outcome_json,'UTF8')),'hex'))",name='ck_checkout_admission_result'))
    op.create_index('uq_pos_checkout_active_actor','pos_checkout_admissions',['company_id','actor_type','actor_id'],unique=True,postgresql_where=s.text("state='admitted'"))
    op.execute("""CREATE FUNCTION guard_pos_checkout_admission_foundation() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Checkout admission evidence cannot be deleted';END IF;
      IF TG_OP='INSERT' THEN
        IF NOT EXISTS (SELECT 1 FROM branches WHERE id=NEW.branch_id AND company_id=NEW.company_id)
          OR NOT EXISTS (SELECT 1 FROM employees WHERE id=NEW.actor_id AND company_id=NEW.company_id)
          OR NOT EXISTS (SELECT 1 FROM devices WHERE id=NEW.device_id AND company_id=NEW.company_id AND branch_id=NEW.branch_id)
          THEN RAISE EXCEPTION 'Original checkout scope must belong to its tenant';END IF;
        IF NEW.state<>'admitted' THEN RAISE EXCEPTION 'Foundation cannot invent unseen cancellation';END IF;
      ELSE
        IF OLD.state<>'admitted' OR NEW.state NOT IN ('acknowledged','metadata-abandoned')
          OR (to_jsonb(NEW)-ARRAY['state','outcome_json','outcome_sha256']) IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['state','outcome_json','outcome_sha256'])
          THEN RAISE EXCEPTION 'Original checkout metadata or terminal proof is immutable';END IF;
        IF NEW.outcome_json IS NULL OR NEW.outcome_sha256 IS NULL OR NEW.outcome_sha256<>encode(sha256(convert_to(NEW.outcome_json,'UTF8')),'hex')
          OR (NEW.outcome_json::jsonb->'writer_enforcement') IS DISTINCT FROM 'false'::jsonb
          OR (NEW.outcome_json::jsonb->'financial_posting') IS DISTINCT FROM 'false'::jsonb
          OR (NEW.outcome_json::jsonb->'permanent_fence') IS DISTINCT FROM 'false'::jsonb
          OR (NEW.outcome_json::jsonb->'release_enabled') IS DISTINCT FROM 'false'::jsonb
          OR (NEW.outcome_json::jsonb->'provider_confirmed') IS DISTINCT FROM 'false'::jsonb
          OR NEW.outcome_json::jsonb->>'action' IS DISTINCT FROM (CASE WHEN NEW.state='acknowledged' THEN 'acknowledge' ELSE 'abandon-metadata' END)
          THEN RAISE EXCEPTION 'Foundation proof cannot claim native writer enforcement';END IF;
      END IF;
      RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER pos_checkout_admission_foundation_guard BEFORE INSERT OR UPDATE OR DELETE ON pos_checkout_admissions FOR EACH ROW EXECUTE FUNCTION guard_pos_checkout_admission_foundation()")
    # Only this additive table; match the established narrow app-ACL pattern.
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON TABLE public.pos_checkout_admissions TO apex_user; GRANT UPDATE(state,outcome_json,outcome_sha256) ON TABLE public.pos_checkout_admissions TO apex_user; END IF; END $$")
def downgrade():raise RuntimeError('Forward recovery only; retain original checkout metadata')
