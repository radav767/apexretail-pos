"""Append-only receipt-evidence accounting preparation, never vendor posting."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID,JSONB
revision='p11ar_accounting_outbox'
down_revision='p11aq_supplier_match_source'
branch_labels=depends_on=None

def upgrade():
    u=lambda name,target,**kw:s.Column(name,UUID(as_uuid=True),s.ForeignKey(target),**kw)
    op.create_table('accounting_mapping_versions',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),s.Column('target_key',s.String(80),nullable=False),s.Column('mapping_version',s.Integer,nullable=False),s.Column('payload',JSONB,nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('company_id','target_key','mapping_version',name='uq_account_mapping_version'),s.CheckConstraint("mapping_version>0 AND target_key ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$'",name='ck_account_mapping_version'))
    op.create_table('accounting_outbox_intents',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('mapping_id','accounting_mapping_versions.id',nullable=False),s.Column('target_key',s.String(80),nullable=False),u('source_sale_id','sales.id',nullable=False),s.Column('source_kind',s.String(24),nullable=False),s.Column('source_json',s.Text,nullable=False),s.Column('source_sha256',s.String(64),nullable=False),s.Column('status',s.String(24),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('company_id','target_key','source_sale_id',name='uq_account_intent_source'),s.CheckConstraint("status='prepared' AND source_kind='receipt_evidence' AND octet_length(source_json) BETWEEN 2 AND 65536 AND source_sha256=encode(sha256(convert_to(source_json,'UTF8')),'hex')",name='ck_account_intent_unsubmitted'))
    for table in ['accounting_mapping_versions','accounting_outbox_intents']:
        op.execute(f'CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
        op.execute(f"DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON {table} TO apex_user; END IF; END $$")
    op.execute("CREATE TRIGGER accounting_preparation_records_immutable BEFORE UPDATE OR DELETE ON workflow_records FOR EACH ROW WHEN(OLD.kind IN ('accounting_mapping','accounting_intent')) EXECUTE FUNCTION reject_tip_mutation()")
    op.execute("""CREATE FUNCTION validate_accounting_preparation() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE w record;m record; original record;p jsonb; expected jsonb;
      BEGIN
       SELECT * INTO w FROM workflow_records WHERE id=NEW.id;
       IF w.id IS NULL OR w.company_id IS DISTINCT FROM NEW.company_id OR w.branch_id IS DISTINCT FROM NEW.branch_id
        OR NOT EXISTS(SELECT FROM workflow_commands q WHERE q.record_id=w.id AND q.company_id=w.company_id AND q.kind=w.kind AND q.result->'payload'=w.payload AND q.result->>'request_id'=q.request_id::text AND q.result->>'id'=w.id::text AND q.result->>'company_id'=w.company_id::text AND q.result->>'branch_id'=w.branch_id::text)
       THEN RAISE EXCEPTION 'Original accounting preparation scope/proof differs'; END IF;
       IF TG_TABLE_NAME='accounting_mapping_versions' THEN
        IF w.kind IS DISTINCT FROM 'accounting_mapping' OR w.state IS DISTINCT FROM 'published' OR w.payload IS DISTINCT FROM NEW.payload OR w.payload->>'contract_version' IS DISTINCT FROM 'accounting-mapping-v1'
         OR w.payload->>'target_key' IS DISTINCT FROM NEW.target_key OR (w.payload->>'mapping_version')::int IS DISTINCT FROM NEW.mapping_version OR w.payload->'vendor_verified' IS DISTINCT FROM 'false'::jsonb
         OR w.payload->'adapter_available' IS DISTINCT FROM 'false'::jsonb OR length(trim(w.payload->>'target_label')) NOT BETWEEN 1 AND 160
         OR jsonb_typeof(w.payload->'mappings') IS DISTINCT FROM 'array' OR jsonb_array_length(w.payload->'mappings') NOT BETWEEN 1 AND 4
         OR (SELECT count(DISTINCT v->>'measure') FROM jsonb_array_elements(w.payload->'mappings') v) IS DISTINCT FROM jsonb_array_length(w.payload->'mappings')
         OR EXISTS(SELECT FROM jsonb_array_elements(w.payload->'mappings') v WHERE coalesce(v->>'measure','') NOT IN ('billed','subtotal','tax','discount') OR jsonb_typeof(v->'account_id') IS DISTINCT FROM 'string' OR length(trim(v->>'account_id')) NOT BETWEEN 1 AND 120 OR (v->'tax_code' IS NOT NULL AND v->'tax_code'<>'null'::jsonb AND (jsonb_typeof(v->'tax_code') IS DISTINCT FROM 'string' OR length(trim(v->>'tax_code')) NOT BETWEEN 1 AND 120)))
        THEN RAISE EXCEPTION 'Unverified mapping snapshot differs'; END IF;
       ELSE
        SELECT * INTO m FROM accounting_mapping_versions WHERE id=NEW.mapping_id;SELECT * INTO original FROM sales WHERE id=NEW.source_sale_id;
        p=NEW.source_json::jsonb;
        expected=jsonb_build_object('source_id',original.id::text,'original_sale_id',original.original_sale_id::text,'branch_id',original.branch_id::text,'shift_id',original.shift_id::text,'occurred_at',original.created_at,'receipt_number',original.receipt_number,'kind',CASE WHEN original.original_sale_id IS NULL THEN 'sale' ELSE 'refund' END,'base_code',original.base_currency_code,'subtotal',original.subtotal_amount::text,'tax',original.tax_amount::text,'billed',original.total_amount::text,'discount',original.discount_amount::text);
        IF w.kind IS DISTINCT FROM 'accounting_intent' OR w.state IS DISTINCT FROM 'prepared' OR original.company_id IS DISTINCT FROM NEW.company_id OR original.branch_id IS DISTINCT FROM NEW.branch_id OR original.id IS NULL
         OR m.company_id IS DISTINCT FROM NEW.company_id OR m.branch_id IS DISTINCT FROM NEW.branch_id OR m.target_key IS DISTINCT FROM NEW.target_key OR m.id IS NULL OR p IS DISTINCT FROM expected
         OR w.payload->>'contract_version' IS DISTINCT FROM 'accounting-intent-v1' OR w.payload->>'mapping_id' IS DISTINCT FROM NEW.mapping_id::text OR w.payload->>'target_key' IS DISTINCT FROM NEW.target_key
         OR w.payload->>'source_kind' IS DISTINCT FROM NEW.source_kind OR w.payload->>'source_sha256' IS DISTINCT FROM NEW.source_sha256 OR w.payload->'source' IS DISTINCT FROM p
         OR w.payload->'submitted' IS DISTINCT FROM 'false'::jsonb OR w.payload->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb OR w.payload->'payment_moved' IS DISTINCT FROM 'false'::jsonb
        THEN RAISE EXCEPTION 'Original receipt-evidence intent differs or claims submission'; END IF;
       END IF;
       RETURN NULL;
      END $$""")
    for table in ['accounting_mapping_versions','accounting_outbox_intents']:
        op.execute(f'CREATE CONSTRAINT TRIGGER {table}_bound AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_accounting_preparation()')

def downgrade():raise RuntimeError('Preserve original mappings, intents, immutable proof, sales and revocations; recover forward')
