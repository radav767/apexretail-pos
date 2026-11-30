"""Bind original supplier receipt identities and ledger rows to immutable workflow proofs."""
from alembic import op
revision='p11an_supplier_command_bound'
down_revision='p11am_supplier_proof_guard'
branch_labels=depends_on=None

def upgrade():
    op.execute("""CREATE FUNCTION validate_supplier_command_binding() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE w record; e record; c record; native_ids jsonb; saved_ids jsonb;
      BEGIN
        IF TG_TABLE_NAME='supplier_invoice_receipts' THEN
          SELECT * INTO e FROM supplier_ledger_entries WHERE id=NEW.invoice_id;
          SELECT * INTO w FROM workflow_records WHERE id=e.id;
        ELSE SELECT * INTO w FROM workflow_records WHERE id=NEW.id; END IF;
        IF w.id IS NULL OR NOT EXISTS(SELECT FROM workflow_commands q WHERE q.record_id=w.id AND q.company_id=w.company_id
          AND q.kind=w.kind AND q.result->>'id'=w.id::text AND q.result->>'kind'=w.kind
          AND q.result->>'company_id'=w.company_id::text AND q.result->>'branch_id'=w.branch_id::text
          AND q.result->>'request_id'=q.request_id::text AND q.result->'payload'=(w.payload-'data_base64'))
        THEN RAISE EXCEPTION 'Supplier record requires its original immutable workflow command proof'; END IF;
        IF w.kind IN ('supplier_invoice','supplier_credit') THEN
          SELECT * INTO e FROM supplier_ledger_entries WHERE id=w.id;
          IF e.id IS NULL OR w.payload->>'source_return_id' IS DISTINCT FROM e.source_return_id::text
            OR (w.payload->>'issued_on')::date IS NULL THEN RAISE EXCEPTION 'Original supplier document identity differs'; END IF;
          SELECT coalesce(jsonb_agg(receipt_id::text ORDER BY receipt_id::text),'[]'::jsonb) INTO native_ids FROM supplier_invoice_receipts WHERE invoice_id=e.id;
          SELECT coalesce(jsonb_agg(value ORDER BY value),'[]'::jsonb) INTO saved_ids FROM jsonb_array_elements_text(w.payload->'receipt_ids');
          IF native_ids IS DISTINCT FROM saved_ids THEN RAISE EXCEPTION 'Matched supplier receipt identities differ from frozen document'; END IF;
        ELSIF w.kind='supplier_application' THEN
          SELECT * INTO c FROM supplier_ledger_entries WHERE id=(w.payload->>'credit_id')::uuid;
          IF w.payload->>'currency_code' IS DISTINCT FROM c.currency_code OR w.payload->>'base_currency_code' IS DISTINCT FROM c.base_currency_code
          THEN RAISE EXCEPTION 'Supplier application currency disclosure differs'; END IF;
        ELSIF w.kind='supplier_evidence' THEN
          IF w.payload->>'purpose' IS NULL OR w.payload->>'declared_content_type' NOT IN ('application/pdf','image/png','image/jpeg','image/webp','text/plain')
            OR w.payload->>'declared_content_type' IS NULL OR w.payload->>'data_base64' IS NULL
            OR (w.payload->>'size_bytes')::int IS DISTINCT FROM octet_length(decode(w.payload->>'data_base64','base64'))
          THEN RAISE EXCEPTION 'Original supplier attachment disclosure differs'; END IF;
        END IF;
        RETURN NULL;
      END $$""")
    op.execute("CREATE CONSTRAINT TRIGGER supplier_record_command_bound AFTER INSERT ON workflow_records DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.kind IN ('supplier_evidence','supplier_invoice','supplier_credit','supplier_application')) EXECUTE FUNCTION validate_supplier_command_binding()")
    op.execute('CREATE CONSTRAINT TRIGGER supplier_receipt_identity_bound AFTER INSERT ON supplier_invoice_receipts DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_command_binding()')

def downgrade():raise RuntimeError('Retain supplier command bindings and all revocations/queues; recover forward')
