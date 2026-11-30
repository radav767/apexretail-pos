"""Bind supplier attachments/result disclosure and prohibit one document acknowledged twice."""
from alembic import op
revision='p11am_supplier_proof_guard'
down_revision='p11al_supplier_ledger'
branch_labels=depends_on=None

def upgrade():
    op.create_unique_constraint('uq_supplier_document_evidence','supplier_ledger_entries',['company_id','supplier_id','kind','evidence_id'])
    op.execute("""CREATE FUNCTION validate_supplier_attachment() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE bytes bytea;
      BEGIN
        bytes=decode(NEW.payload->>'data_base64','base64');
        IF octet_length(bytes) NOT BETWEEN 1 AND 524288 OR NEW.payload->>'sha256' IS DISTINCT FROM encode(sha256(bytes),'hex')
          OR NEW.payload->>'purpose' NOT IN ('invoice','credit')
          OR NOT EXISTS(SELECT FROM workflow_records WHERE id=(NEW.payload->>'supplier_id')::uuid AND company_id=NEW.company_id AND kind='supplier')
          OR NOT EXISTS(SELECT FROM branches WHERE id=NEW.branch_id AND company_id=NEW.company_id)
        THEN RAISE EXCEPTION 'Supplier attachment scope or digest differs'; END IF;
        RETURN NEW;
      END $$""")
    op.execute("CREATE TRIGGER supplier_attachment_bound BEFORE INSERT ON workflow_records FOR EACH ROW WHEN(NEW.kind='supplier_evidence') EXECUTE FUNCTION validate_supplier_attachment()")
    op.execute("""CREATE FUNCTION validate_supplier_result_proof() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE p jsonb; evidence jsonb;
      BEGIN
        IF TG_TABLE_NAME='supplier_invoice_receipts' THEN
          IF NOT EXISTS(SELECT FROM supplier_ledger_entries WHERE id=NEW.invoice_id AND kind='invoice') THEN RAISE EXCEPTION 'Invoice link requires an actual supplier invoice'; END IF;
          RETURN NEW;
        END IF;
        SELECT payload INTO p FROM workflow_records WHERE id=NEW.id;
        IF p->'payment_moved' IS DISTINCT FROM 'false'::jsonb OR p->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'Supplier accounting is not provider/payment confirmation'; END IF;
        IF TG_TABLE_NAME='supplier_ledger_entries' THEN
          SELECT payload INTO evidence FROM workflow_records WHERE id=NEW.evidence_id;
          IF p->>'supplier_id' IS DISTINCT FROM NEW.supplier_id::text OR p->>'po_id' IS DISTINCT FROM NEW.po_id::text
            OR p->>'evidence_id' IS DISTINCT FROM NEW.evidence_id::text OR p->>'evidence_sha256' IS DISTINCT FROM evidence->>'sha256'
            OR p->>'currency_code' IS DISTINCT FROM NEW.currency_code OR (p->>'currency_places')::int IS DISTINCT FROM NEW.currency_places
            OR p->>'base_currency_code' IS DISTINCT FROM NEW.base_currency_code OR (p->>'exchange_rate_snapshot')::numeric IS DISTINCT FROM NEW.exchange_rate
          THEN RAISE EXCEPTION 'Supplier original document disclosure differs'; END IF;
        ELSE
          IF p->>'credit_id' IS DISTINCT FROM NEW.credit_id::text OR p->>'invoice_id' IS DISTINCT FROM NEW.invoice_id::text
            OR p->>'supplier_id' IS DISTINCT FROM NEW.supplier_id::text OR (p->>'amount_original')::numeric IS DISTINCT FROM NEW.amount_original
            OR (p->>'credit_base')::numeric IS DISTINCT FROM NEW.credit_base OR (p->>'invoice_base')::numeric IS DISTINCT FROM NEW.invoice_base
            OR (p->>'variance_base')::numeric IS DISTINCT FROM NEW.variance_base THEN RAISE EXCEPTION 'Supplier application disclosure differs'; END IF;
        END IF;
        RETURN NEW;
      END $$""")
    for table in ['supplier_ledger_entries','supplier_invoice_receipts','supplier_credit_applications']:
        op.execute(f'CREATE TRIGGER {table}_proof BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION validate_supplier_result_proof()')

def downgrade():raise RuntimeError('Retain supplier document identities, proofs, budgets and every revocation; use forward recovery')
