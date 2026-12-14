"""Immutable reviewed split capture/cancellation. Existing writers stay authoritative."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11av_split_capture'
down_revision='p11au_split_credit_refunds'
branch_labels=depends_on=None

def upgrade():
    def uid(name,target=None,**kw):return s.Column(name,UUID(as_uuid=True),*([s.ForeignKey(target)] if target else []),**kw)
    op.create_table('split_capture_origins',uid('client_sale_id',primary_key=True),uid('company_id','companies.id',nullable=False),uid('branch_id','branches.id',nullable=False),uid('device_id','devices.id',nullable=False),s.Column('assignment_revision',s.Integer,nullable=False),s.Column('actor_type',s.String(10),nullable=False),uid('actor_id','employees.id',nullable=False),uid('pos_session_id','pos_sessions.id',nullable=False),s.Column('session_version',s.Integer,nullable=False),s.Column('outcome',s.String(10),nullable=False),s.Column('wrapper_json',s.Text,nullable=False),s.Column('wrapper_sha256',s.String(64),nullable=False),s.Column('native_json',s.Text,nullable=False),s.Column('native_fingerprint',s.String(64),nullable=False),uid('sale_id','sales.id'),s.Column('result_json',s.Text),s.Column('result_sha256',s.String(64)),s.Column('cancellation_json',s.Text),s.Column('cancellation_sha256',s.String(64)),s.Column('reason',s.String(500)),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.clock_timestamp()),s.CheckConstraint("actor_type='employee' AND assignment_revision>=1 AND session_version>=0 AND octet_length(wrapper_json) BETWEEN 2 AND 524288 AND wrapper_sha256=encode(sha256(convert_to(wrapper_json,'UTF8')),'hex') AND octet_length(native_json) BETWEEN 2 AND 524288 AND native_fingerprint ~ '^[a-f0-9]{64}$'",name='ck_split_capture_original_bounds'),s.CheckConstraint("(outcome='captured' AND sale_id IS NOT NULL AND result_json IS NOT NULL AND result_sha256 IS NOT NULL AND octet_length(result_json) BETWEEN 2 AND 2097152 AND result_sha256=encode(sha256(convert_to(result_json,'UTF8')),'hex') AND cancellation_json IS NULL AND cancellation_sha256 IS NULL AND reason IS NULL) OR (outcome='cancelled' AND sale_id IS NULL AND result_json IS NULL AND result_sha256 IS NULL AND cancellation_json IS NOT NULL AND cancellation_sha256 IS NOT NULL AND reason IS NOT NULL AND octet_length(cancellation_json) BETWEEN 2 AND 524288 AND cancellation_sha256=encode(sha256(convert_to(cancellation_json,'UTF8')),'hex') AND length(reason) BETWEEN 3 AND 500)",name='ck_split_capture_outcome'))
    op.execute("""CREATE FUNCTION split_capture_canonical(j jsonb) RETURNS text LANGUAGE plpgsql IMMUTABLE STRICT AS $$
    DECLARE answer text;
    BEGIN
      CASE jsonb_typeof(j)
      WHEN 'object' THEN SELECT '{'||COALESCE(string_agg(to_jsonb(key)::text||':'||split_capture_canonical(value),',' ORDER BY key COLLATE "C"),'')||'}' INTO answer FROM jsonb_each(j);
      WHEN 'array' THEN SELECT '['||COALESCE(string_agg(split_capture_canonical(value),',' ORDER BY n),'')||']' INTO answer FROM jsonb_array_elements(j) WITH ORDINALITY a(value,n);
      ELSE answer=j::text;
      END CASE;RETURN answer;
    END $$""")
    op.execute("""CREATE FUNCTION split_capture_native_value(j jsonb,k text DEFAULT '') RETURNS jsonb LANGUAGE plpgsql IMMUTABLE STRICT AS $$
    DECLARE answer jsonb;
    BEGIN
      CASE jsonb_typeof(j)
      WHEN 'object' THEN SELECT COALESCE(jsonb_object_agg(key,split_capture_native_value(value,key)),'{}'::jsonb) INTO answer FROM jsonb_each(j) WHERE key NOT IN ('device_key','discount_authorization_token','price_override_authorization_token','offline_shift_token','manager_authorization_token');
      WHEN 'array' THEN SELECT COALESCE(jsonb_agg(split_capture_native_value(value,'') ORDER BY n),'[]'::jsonb) INTO answer FROM jsonb_array_elements(j) WITH ORDINALITY a(value,n);
      WHEN 'string' THEN
        IF k=ANY(ARRAY['quantity','unit_price','line_total','line_discount_amount','amount_received','discount_amount','sale_discount_amount','tendered_amount_original','exchange_rate_snapshot','expected_total','applied_original','tendered_original','applied_base']) THEN
          -- Decimal.normalize preserves a negative-zero sign in legacy native
          -- fingerprints. PostgreSQL numeric loses it; preserve the source sign
          -- only for zero, without changing any old DTO or guard function.
          IF (j#>>'{}')::numeric=0 AND left(j#>>'{}',1)='-' THEN answer=to_jsonb('-0'::text);
          ELSE answer=to_jsonb(trim_scale((j#>>'{}')::numeric)::text);END IF;
        ELSE answer=j;END IF;
      ELSE answer=j;
      END CASE;RETURN answer;
    END $$""")
    op.execute("""CREATE FUNCTION preserve_split_capture_origin() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Original split capture/cancellation cannot be changed or erased; recover forward';END $$""")
    op.execute('CREATE TRIGGER split_capture_origins_immutable BEFORE UPDATE OR DELETE ON split_capture_origins FOR EACH ROW EXECUTE FUNCTION preserve_split_capture_origin()')
    op.execute("""CREATE FUNCTION serialize_split_capture_origin() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      PERFORM pg_advisory_xact_lock(hashtextextended('phase11-sale:'||NEW.client_sale_id::text,0));RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER split_capture_origins_mutex BEFORE INSERT ON split_capture_origins FOR EACH ROW EXECUTE FUNCTION serialize_split_capture_origin()')
    op.execute("""CREATE FUNCTION fence_cancelled_split_capture() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.client_sale_id IS NOT NULL THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('phase11-sale:'||NEW.client_sale_id::text,0));
        IF EXISTS(SELECT FROM split_capture_origins WHERE client_sale_id=NEW.client_sale_id AND outcome='cancelled') THEN RAISE EXCEPTION 'Original split capture was cancelled; native route cannot post it';END IF;
      END IF;RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER sales_split_capture_fence BEFORE INSERT ON sales FOR EACH ROW EXECUTE FUNCTION fence_cancelled_split_capture()')
    op.execute('CREATE TRIGGER sale_commands_split_capture_fence BEFORE INSERT ON sale_command_receipts FOR EACH ROW EXECUTE FUNCTION fence_cancelled_split_capture()')
    op.execute("""CREATE FUNCTION validate_split_capture_origin() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE w jsonb; n jsonb; r jsonb; c jsonb; device record; employee record; session record; command record; sale record; leg record; tender jsonb; key text;
    BEGIN
      w=NEW.wrapper_json::jsonb;n=NEW.native_json::jsonb;
      -- CHECK treats NULL as satisfied: require the outcome-specific digest/
      -- reason explicitly and independently bind exact saved response/cancel
      -- bytes here. No nullable comparison may stand in for required evidence.
      IF NEW.outcome='captured' AND (NEW.result_json IS NULL OR NEW.result_sha256 IS NULL OR NEW.result_sha256 IS DISTINCT FROM encode(sha256(convert_to(NEW.result_json,'UTF8')),'hex'))
        OR NEW.outcome='cancelled' AND (NEW.cancellation_json IS NULL OR NEW.cancellation_sha256 IS NULL OR NEW.reason IS NULL OR NEW.cancellation_sha256 IS DISTINCT FROM encode(sha256(convert_to(NEW.cancellation_json,'UTF8')),'hex')) THEN RAISE EXCEPTION 'Required original split outcome proof is missing or digest differs';END IF;
      IF w->>'contract_version' IS DISTINCT FROM 'split-capture-v1' OR w->'original_v2' IS DISTINCT FROM n OR n->>'contract_version' IS DISTINCT FROM 'split-v2' OR n->>'payment_method' IS DISTINCT FROM 'split'
        OR n->>'client_sale_id' IS DISTINCT FROM NEW.client_sale_id::text OR n->>'company_id' IS DISTINCT FROM NEW.company_id::text OR n->>'branch_id' IS DISTINCT FROM NEW.branch_id::text OR n->>'device_id' IS DISTINCT FROM NEW.device_id::text OR (n->>'assignment_revision')::int IS DISTINCT FROM NEW.assignment_revision
        OR n->>'employee_id' IS DISTINCT FROM NEW.actor_id::text OR n->>'client_created_at' IS NOT NULL OR n->>'offline_shift_token' IS NOT NULL OR n->>'device_key' IS NOT NULL OR n->>'discount_authorization_token' IS NOT NULL OR n->>'price_override_authorization_token' IS NOT NULL
        OR encode(sha256(convert_to(split_capture_canonical(split_capture_native_value(n)),'UTF8')),'hex') IS DISTINCT FROM NEW.native_fingerprint THEN RAISE EXCEPTION 'Complete original split wrapper/native fingerprint differs';END IF;
      FOREACH key IN ARRAY ARRAY['client_sale_id','company_id','branch_id','device_id','assignment_revision','currency_config_version','customer_id','shift_id','discount_amount','sale_discount_amount'] LOOP
        IF w->'review_input'->key IS DISTINCT FROM n->key THEN RAISE EXCEPTION 'Original split review scope differs';END IF;
      END LOOP;
      SELECT * INTO device FROM devices WHERE id=NEW.device_id;SELECT * INTO employee FROM employees WHERE id=NEW.actor_id;SELECT * INTO session FROM pos_sessions WHERE id=NEW.pos_session_id;
      IF device.id IS NULL OR device.company_id IS DISTINCT FROM NEW.company_id OR device.branch_id IS DISTINCT FROM NEW.branch_id OR device.assignment_revision IS DISTINCT FROM NEW.assignment_revision OR NOT device.active OR device.deleted OR device.removed_at IS NOT NULL OR device.deactivated_at IS NOT NULL
        OR employee.id IS NULL OR employee.company_id IS DISTINCT FROM NEW.company_id OR NOT employee.active OR employee.deleted OR employee.session_version IS DISTINCT FROM NEW.session_version
        OR session.id IS NULL OR session.company_id IS DISTINCT FROM NEW.company_id OR session.employee_id IS DISTINCT FROM NEW.actor_id OR session.device_id IS DISTINCT FROM NEW.device_id OR session.branch_id IS DISTINCT FROM NEW.branch_id OR session.shop_id IS DISTINCT FROM device.shop_id OR session.session_version IS DISTINCT FROM NEW.session_version OR session.revoked_at IS NOT NULL OR session.expires_at<=clock_timestamp()
        OR (employee.device_restricted AND NOT EXISTS(SELECT FROM employee_device_access WHERE employee_id=employee.id AND device_id=device.id)) THEN RAISE EXCEPTION 'Current original capture actor/register is no longer authorized';END IF;
      SELECT * INTO command FROM sale_command_receipts WHERE client_sale_id=NEW.client_sale_id;
      SELECT * INTO sale FROM sales WHERE client_sale_id=NEW.client_sale_id;
      IF NEW.outcome='cancelled' THEN
        c=NEW.cancellation_json::jsonb;
        IF command.client_sale_id IS NOT NULL OR sale.id IS NOT NULL OR c->>'contract_version' IS DISTINCT FROM 'split-capture-cancel-v1' OR c->'original' IS DISTINCT FROM w OR c->>'reason' IS DISTINCT FROM NEW.reason OR NEW.reason IS DISTINCT FROM btrim(NEW.reason) THEN RAISE EXCEPTION 'Committed/native sale cannot be cancelled or cancellation body differs';END IF;
      ELSE
        r=NEW.result_json::jsonb;
        IF command.client_sale_id IS NULL OR command.company_id IS DISTINCT FROM NEW.company_id OR command.sale_id IS DISTINCT FROM NEW.sale_id OR command.actor_type IS DISTINCT FROM NEW.actor_type OR command.actor_id IS DISTINCT FROM NEW.actor_id OR command.branch_id IS DISTINCT FROM NEW.branch_id OR command.device_id IS DISTINCT FROM NEW.device_id OR command.assignment_revision IS DISTINCT FROM NEW.assignment_revision OR command.payload_hash IS DISTINCT FROM NEW.native_fingerprint
          OR sale.id IS DISTINCT FROM NEW.sale_id OR sale.company_id IS DISTINCT FROM NEW.company_id OR sale.branch_id IS DISTINCT FROM NEW.branch_id OR sale.device_id IS DISTINCT FROM NEW.device_id OR sale.employee_id IS DISTINCT FROM NEW.actor_id OR sale.payment_method IS DISTINCT FROM 'split' OR sale.total_amount IS DISTINCT FROM (n->>'expected_total')::numeric
          OR r->>'contract_version' IS DISTINCT FROM 'split-v2' OR r->'release_enabled' IS DISTINCT FROM 'false'::jsonb OR r->>'acceptance_scope' IS DISTINCT FROM 'synthetic online cash/credit only' OR r->'sale'->>'id' IS DISTINCT FROM sale.id::text THEN RAISE EXCEPTION 'Original captured sale/native command/result differs';END IF;
        FOREACH key IN ARRAY ARRAY['company_id','original_sale_id','client_sale_id','shop_id','branch_id','employee_id','customer_id','customer_name_snapshot','customer_code_snapshot','price_level_name_snapshot','shift_id','base_currency_code','payment_currency_code','exchange_rate_id','device_id','cashier_name','shop_name_snapshot','branch_name_snapshot','pos_name_snapshot','pos_number_snapshot','receipt_footer_snapshot','receipt_number','tax_name','tax_inclusive','payment_method','status','refund_reason','refund_method','reprint_count'] LOOP
          IF r->'sale'->>key IS DISTINCT FROM to_jsonb(sale)->>key THEN RAISE EXCEPTION 'Original captured receipt field differs: %',key;END IF;
        END LOOP;
        FOREACH key IN ARRAY ARRAY['exchange_rate_snapshot','payment_amount_original','tendered_amount_original','change_amount_original','subtotal_amount','tax_rate','tax_amount','total_amount','discount_amount','sale_discount_amount','amount_received','change_due'] LOOP
          IF (r->'sale'->>key)::numeric IS DISTINCT FROM (to_jsonb(sale)->>key)::numeric THEN RAISE EXCEPTION 'Original captured receipt amount differs: %',key;END IF;
        END LOOP;
        FOREACH key IN ARRAY ARRAY['created_at','client_created_at','last_reprinted_at'] LOOP
          IF (r->'sale'->>key)::timestamptz IS DISTINCT FROM (to_jsonb(sale)->>key)::timestamptz THEN RAISE EXCEPTION 'Original captured receipt date differs: %',key;END IF;
        END LOOP;
        IF r->'sale'->'shop_address_snapshot' IS DISTINCT FROM to_jsonb(sale)->'shop_address_snapshot' OR jsonb_typeof(r->'tenders') IS DISTINCT FROM 'array' OR jsonb_array_length(r->'tenders') IS DISTINCT FROM (SELECT count(*)::int FROM sale_tenders WHERE sale_id=NEW.sale_id) OR jsonb_array_length(r->'tenders') NOT BETWEEN 2 AND 20 THEN RAISE EXCEPTION 'Original captured tender set differs';END IF;
        IF (SELECT count(DISTINCT value->>'id') FROM jsonb_array_elements(r->'tenders')) IS DISTINCT FROM jsonb_array_length(r->'tenders') THEN RAISE EXCEPTION 'Duplicate captured tender evidence';END IF;
        FOR tender IN SELECT value FROM jsonb_array_elements(r->'tenders') LOOP
          SELECT * INTO leg FROM sale_tenders WHERE id=(tender->>'id')::uuid AND sale_id=NEW.sale_id AND company_id=NEW.company_id;
          IF leg.id IS NULL THEN RAISE EXCEPTION 'Captured tender source missing';END IF;
          FOREACH key IN ARRAY ARRAY['method','currency_code','currency_places','exchange_rate_id','currency_config_version'] LOOP IF tender->>key IS DISTINCT FROM to_jsonb(leg)->>key THEN RAISE EXCEPTION 'Captured tender field differs';END IF;END LOOP;
          FOREACH key IN ARRAY ARRAY['applied_original','tendered_original','change_original','applied_base','exchange_rate_snapshot'] LOOP IF (tender->>key)::numeric IS DISTINCT FROM (to_jsonb(leg)->>key)::numeric THEN RAISE EXCEPTION 'Captured tender amount differs';END IF;END LOOP;
        END LOOP;
      END IF;RETURN NULL;
    END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER split_capture_origin_bound AFTER INSERT ON split_capture_origins DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_split_capture_origin()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON split_capture_origins TO apex_user;END IF;END $$")

def downgrade():raise RuntimeError('Preserve original captures/cancellations, newer sales and revocations; recover forward')
