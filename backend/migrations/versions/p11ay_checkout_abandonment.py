"""Immutable online UUID abandonment, preserving old AX and native proofs."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID

revision = 'p11ay_checkout_abandonment'
down_revision = 'p11ax_checkout_admission'
branch_labels = depends_on = None


def upgrade():
    def uid(name, target=None, **kw):
        return s.Column(name, UUID(as_uuid=True), *([s.ForeignKey(target)] if target else []), **kw)
    op.create_table('pos_checkout_abandonments',
        uid('client_sale_id', primary_key=True), uid('company_id', 'companies.id', nullable=False),
        s.Column('actor_type', s.String(10), nullable=False), uid('actor_id', 'employees.id', nullable=False),
        uid('branch_id', 'branches.id', nullable=False), uid('device_id', 'devices.id', nullable=False),
        s.Column('assignment_revision', s.Integer, nullable=False),
        s.Column('declared_financial_sha256', s.String(64), nullable=False),
        s.Column('native_fingerprint', s.String(64)), s.Column('reason', s.String(500), nullable=False),
        s.Column('proof_json', s.Text, nullable=False), s.Column('proof_sha256', s.String(64), nullable=False),
        s.Column('created_at', s.DateTime(timezone=True), server_default=s.func.clock_timestamp(), nullable=False),
        s.CheckConstraint("actor_type='employee' AND assignment_revision>=1 AND declared_financial_sha256 ~ '^[a-f0-9]{64}$' AND (native_fingerprint IS NULL OR native_fingerprint ~ '^[a-f0-9]{64}$') AND length(reason) BETWEEN 3 AND 500 AND reason=btrim(reason)", name='ck_checkout_abandonment_scope'),
        s.CheckConstraint("octet_length(proof_json) BETWEEN 2 AND 16384 AND proof_sha256=encode(sha256(convert_to(proof_json,'UTF8')),'hex')", name='ck_checkout_abandonment_hash'))
    op.execute("""CREATE FUNCTION guard_pos_checkout_abandonment() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE admission pos_checkout_admissions%ROWTYPE; expected jsonb;
    BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Original checkout abandonment is immutable';END IF;
      PERFORM pg_advisory_xact_lock(hashtextextended('phase11-sale:'||NEW.client_sale_id::text,0));
      IF NOT EXISTS(SELECT 1 FROM employees WHERE id=NEW.actor_id AND company_id=NEW.company_id)
        OR NOT EXISTS(SELECT 1 FROM branches WHERE id=NEW.branch_id AND company_id=NEW.company_id)
        OR NOT EXISTS(SELECT 1 FROM devices WHERE id=NEW.device_id AND company_id=NEW.company_id AND branch_id=NEW.branch_id)
        THEN RAISE EXCEPTION 'Abandonment scope must belong to its original tenant';END IF;
      IF EXISTS(SELECT 1 FROM sales WHERE client_sale_id=NEW.client_sale_id)
        OR EXISTS(SELECT 1 FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id)
        OR EXISTS(SELECT 1 FROM refund_command_receipts WHERE request_id=NEW.client_sale_id)
        OR EXISTS(SELECT 1 FROM split_capture_origins WHERE client_sale_id=NEW.client_sale_id)
        OR EXISTS(SELECT 1 FROM commerce_orders WHERE id=NEW.client_sale_id)
        THEN RAISE EXCEPTION 'Existing native or domain evidence prevents abandonment';END IF;
      SELECT * INTO admission FROM pos_checkout_admissions WHERE client_sale_id=NEW.client_sale_id;
      IF FOUND THEN
        IF admission.purpose<>'legacy-online-sale' OR admission.state='acknowledged'
          OR (admission.company_id,admission.actor_type,admission.actor_id,admission.branch_id,admission.device_id,admission.assignment_revision,admission.declared_financial_sha256,admission.native_fingerprint)
             IS DISTINCT FROM (NEW.company_id,NEW.actor_type,NEW.actor_id,NEW.branch_id,NEW.device_id,NEW.assignment_revision,NEW.declared_financial_sha256,NEW.native_fingerprint)
          THEN RAISE EXCEPTION 'Original admitted scope or native fingerprint differs';END IF;
      ELSIF NEW.native_fingerprint IS NOT NULL THEN RAISE EXCEPTION 'Unseen original has no native fingerprint';END IF;
      expected=jsonb_build_object('contract_version','checkout-abandonment-v1','status','cancelled','permanent_fence',true,
        'financial_posting',false,'provider_invoked',false,'release_enabled',false,'client_sale_id',NEW.client_sale_id::text,
        'company_id',NEW.company_id::text,'actor_type',NEW.actor_type,'actor_id',NEW.actor_id::text,'branch_id',NEW.branch_id::text,
        'device_id',NEW.device_id::text,'assignment_revision',NEW.assignment_revision,
        'declared_financial_sha256',NEW.declared_financial_sha256,'native_fingerprint',NEW.native_fingerprint,'reason',NEW.reason);
      IF NEW.proof_json::jsonb IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Exact original abandonment proof required';END IF;
      RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER pos_checkout_abandonment_guard BEFORE INSERT OR UPDATE OR DELETE ON pos_checkout_abandonments FOR EACH ROW EXECUTE FUNCTION guard_pos_checkout_abandonment()")
    op.execute("""CREATE FUNCTION guard_checkout_abandoned_writer() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='UPDATE' AND OLD.client_sale_id IS DISTINCT FROM NEW.client_sale_id
        THEN RAISE EXCEPTION 'Original client transaction identity is immutable';END IF;
      IF NEW.client_sale_id IS NOT NULL THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('phase11-sale:'||NEW.client_sale_id::text,0));
        IF EXISTS(SELECT 1 FROM pos_checkout_abandonments WHERE client_sale_id=NEW.client_sale_id)
          THEN RAISE EXCEPTION 'Original checkout UUID was permanently abandoned';END IF;
      END IF;
      RETURN NEW;
    END $$""")
    for table in ['sales', 'split_capture_origins', 'pos_checkout_admissions']:
        events = 'INSERT OR UPDATE OF client_sale_id' if table == 'sales' else 'INSERT'
        op.execute(f'CREATE TRIGGER checkout_abandoned_writer_guard BEFORE {events} ON {table} FOR EACH ROW EXECUTE FUNCTION guard_checkout_abandoned_writer()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON TABLE public.pos_checkout_abandonments TO apex_user; END IF; END $$")


def downgrade():
    raise RuntimeError('Forward recovery only; retain original UUID fences and revocations')
