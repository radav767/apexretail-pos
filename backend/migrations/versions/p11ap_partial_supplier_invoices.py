"""Additive versioned receipt matching/variance and combined noncash applications."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID,JSONB
revision='p11ap_partial_supplier_invoices'
down_revision='p11ao_supplier_return_plans'
branch_labels=depends_on=None

def upgrade():
    u=lambda name,target,**kw:s.Column(name,UUID(as_uuid=True),s.ForeignKey(target),**kw)
    op.create_table('supplier_invoices_v2',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('supplier_id','workflow_records.id',nullable=False),u('po_id','workflow_records.id',nullable=False),u('evidence_id','workflow_records.id',nullable=False),s.Column('reference',s.String(120),nullable=False),s.Column('currency_code',s.String(8),nullable=False),s.Column('currency_places',s.Integer,nullable=False),s.Column('base_currency_code',s.String(8),nullable=False),s.Column('exchange_rate',s.Numeric(20,10),nullable=False),s.Column('amount_original',s.Numeric(18,4),nullable=False),s.Column('amount_base',s.Numeric(12,2),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('company_id','supplier_id','reference',name='uq_supplier_invoice_v2_reference'),s.UniqueConstraint('company_id','supplier_id','evidence_id',name='uq_supplier_invoice_v2_evidence'),s.CheckConstraint("amount_original>0 AND amount_base>0 AND currency_places BETWEEN 0 AND 4 AND exchange_rate>0 AND amount_original=round(amount_original,currency_places) AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND exchange_rate::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_supplier_invoice_v2_amount'))
    op.create_table('supplier_invoice_matches',u('invoice_id','supplier_invoices_v2.id',primary_key=True),u('receipt_id','workflow_commands.request_id',primary_key=True),s.Column('line_id',UUID(as_uuid=True),primary_key=True),s.Column('quantity',s.Numeric(12,3),nullable=False),s.Column('payload',JSONB,nullable=False),s.CheckConstraint("quantity>0 AND quantity::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_supplier_invoice_match_quantity'))
    op.create_index('ix_supplier_match_capacity','supplier_invoice_matches',['receipt_id','line_id'])
    op.create_table('supplier_applications_v2',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('supplier_id','workflow_records.id',nullable=False),u('credit_id','supplier_ledger_entries.id',nullable=False),u('legacy_invoice_id','supplier_ledger_entries.id'),u('invoice_v2_id','supplier_invoices_v2.id'),s.Column('amount_original',s.Numeric(18,4),nullable=False),s.Column('credit_base',s.Numeric(12,2),nullable=False),s.Column('invoice_base',s.Numeric(12,2),nullable=False),s.Column('variance_base',s.Numeric(12,2),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.CheckConstraint("(legacy_invoice_id IS NULL)<>(invoice_v2_id IS NULL) AND amount_original>0 AND credit_base>=0 AND invoice_base>=0 AND variance_base=credit_base-invoice_base AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND credit_base::text NOT IN ('NaN','Infinity','-Infinity') AND invoice_base::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_supplier_application_v2_amount'))
    for table in ['supplier_invoices_v2','supplier_applications_v2']:
        op.execute(f'CREATE TRIGGER {table}_lock BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION lock_supplier_ledger()')
    for table in ['supplier_invoices_v2','supplier_invoice_matches','supplier_applications_v2']:
        op.execute(f'CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
        op.execute(f"DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON {table} TO apex_user; END IF; END $$")
    op.execute("CREATE TRIGGER supplier_v2_records_immutable BEFORE UPDATE OR DELETE ON workflow_records FOR EACH ROW WHEN(OLD.kind IN ('supplier_invoice_v2','supplier_application_v2')) EXECUTE FUNCTION reject_tip_mutation()")
    op.execute("""CREATE FUNCTION supplier_contract_exclusion() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE e record; BEGIN
      IF TG_TABLE_NAME='supplier_invoice_receipts' THEN
        SELECT * INTO e FROM supplier_ledger_entries WHERE id=NEW.invoice_id;
        PERFORM pg_advisory_xact_lock(hashtextextended('supplier-match:'||NEW.receipt_id::text,0));
        IF EXISTS(SELECT FROM supplier_invoice_matches WHERE receipt_id=NEW.receipt_id) THEN RAISE EXCEPTION 'Receipt already partially invoiced; use v2'; END IF;
      ELSIF TG_TABLE_NAME='supplier_credit_applications' THEN
        IF EXISTS(SELECT FROM supplier_applications_v2 WHERE credit_id=NEW.credit_id OR legacy_invoice_id=NEW.invoice_id) THEN RAISE EXCEPTION 'Combined original allocation requires v2'; END IF;
      ELSIF TG_TABLE_NAME='supplier_ledger_entries' THEN
        IF NEW.kind='invoice' AND EXISTS(SELECT FROM supplier_invoices_v2 WHERE company_id=NEW.company_id AND supplier_id=NEW.supplier_id AND (reference=NEW.reference OR evidence_id=NEW.evidence_id)) THEN RAISE EXCEPTION 'Actual document already acknowledged'; END IF;
      ELSE
        IF EXISTS(SELECT FROM supplier_ledger_entries WHERE company_id=NEW.company_id AND supplier_id=NEW.supplier_id AND kind='invoice' AND (reference=NEW.reference OR evidence_id=NEW.evidence_id)) THEN RAISE EXCEPTION 'Actual document already acknowledged'; END IF;
      END IF; RETURN NEW; END $$""")
    for table in ['supplier_invoice_receipts','supplier_credit_applications','supplier_ledger_entries','supplier_invoices_v2']:
        op.execute(f'CREATE TRIGGER {table}_v2_exclusion BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION supplier_contract_exclusion()')
    op.execute("""CREATE FUNCTION validate_supplier_match_v2() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE e record; q record; source jsonb; p jsonb; used numeric; total numeric; places int; field text; digits int; expected numeric; previous_native numeric; previous_base numeric; delta numeric; n numeric; b numeric;
      BEGIN
        SELECT * INTO e FROM supplier_invoices_v2 WHERE id=NEW.invoice_id;
        SELECT * INTO q FROM workflow_commands WHERE request_id=NEW.receipt_id;
        p=NEW.payload;places=e.currency_places;
        IF q.kind IS DISTINCT FROM 'po_receive' OR q.company_id IS DISTINCT FROM e.company_id OR q.record_id IS DISTINCT FROM e.po_id
          OR p->>'receipt_id' IS DISTINCT FROM NEW.receipt_id::text OR p->>'line_id' IS DISTINCT FROM NEW.line_id::text OR (p->>'quantity')::numeric IS DISTINCT FROM NEW.quantity
          OR p->'matched'->>'line_id' IS DISTINCT FROM NEW.line_id::text OR (p->'matched'->>'quantity')::numeric IS DISTINCT FROM NEW.quantity
          OR p->>'tax_treatment' IS DISTINCT FROM 'supplier-stated-net-and-tax' OR EXISTS(SELECT FROM supplier_invoice_receipts WHERE receipt_id=NEW.receipt_id)
        THEN RAISE EXCEPTION 'Original invoice slice source differs'; END IF;
        SELECT r INTO source FROM jsonb_array_elements(q.result->'financial_allocations'->'rows') r WHERE r->>'line_id'=NEW.line_id::text;
        total=(source->>'quantity')::numeric;used=(p->>'used_quantity_before')::numeric;
        IF source IS NULL OR used IS NULL OR used<0 OR used+NEW.quantity>total
          OR EXISTS(SELECT FROM (SELECT (payload->>'used_quantity_before')::numeric AS first,lag((payload->>'used_quantity_before')::numeric+quantity,1,0::numeric) OVER(ORDER BY (payload->>'used_quantity_before')::numeric) AS prior FROM supplier_invoice_matches WHERE receipt_id=NEW.receipt_id AND line_id=NEW.line_id) x WHERE first<>prior)
        THEN RAISE EXCEPTION 'Original received capacity is duplicated or exceeded'; END IF;
        FOREACH field IN ARRAY ARRAY['net_original','tax_original','net_base','tax_base','inventory_value_base'] LOOP
          digits=CASE WHEN field LIKE '%_original' THEN places ELSE 2 END;
          expected=round((source->>field)::numeric*(used+NEW.quantity)/total,digits)-round((source->>field)::numeric*used/total,digits);
          IF (p->'matched'->>field)::numeric IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Original receipt residual differs'; END IF;
        END LOOP;
        FOREACH field IN ARRAY ARRAY['net_original','tax_original','gross_original'] LOOP
          n=(p->'actual'->>field)::numeric;
          IF n IS NULL OR n<0 OR n<>round(n,places) OR n::text IN ('NaN','Infinity','-Infinity') OR (p->'variance'->>field)::numeric IS DISTINCT FROM n-(p->'matched'->>field)::numeric THEN RAISE EXCEPTION 'Supplied native components differ'; END IF;
        END LOOP;
        IF (p->'matched'->>'gross_original')::numeric IS DISTINCT FROM (p->'matched'->>'net_original')::numeric+(p->'matched'->>'tax_original')::numeric
          OR (p->'matched'->>'gross_base')::numeric IS DISTINCT FROM (p->'matched'->>'net_base')::numeric+(p->'matched'->>'tax_base')::numeric
          OR (p->'actual'->>'gross_original')::numeric IS DISTINCT FROM (p->'actual'->>'net_original')::numeric+(p->'actual'->>'tax_original')::numeric
        THEN RAISE EXCEPTION 'Supplied gross components differ'; END IF;
        IF ((p->'variance'->>'net_original')::numeric<>0 OR (p->'variance'->>'tax_original')::numeric<>0) AND (p->'variance_reviewed' IS DISTINCT FROM 'true'::jsonb OR length(trim(p->>'variance_reason')) IS NULL OR length(trim(p->>'variance_reason'))=0) THEN RAISE EXCEPTION 'Supplier variance review missing'; END IF;
        FOREACH field IN ARRAY ARRAY['net','gross'] LOOP
          SELECT coalesce(sum((payload->'variance'->>(field||'_original'))::numeric),0),coalesce(sum((payload->'variance'->>(field||'_base'))::numeric),0) INTO previous_native,previous_base FROM supplier_invoice_matches WHERE receipt_id=NEW.receipt_id AND line_id=NEW.line_id AND (payload->>'used_quantity_before')::numeric<used;
          delta=round((previous_native+(p->'variance'->>(field||'_original'))::numeric)/e.exchange_rate,2)-previous_base;
          IF (p->'variance'->>(field||'_base'))::numeric IS DISTINCT FROM delta OR (p->'actual'->>(field||'_base'))::numeric IS DISTINCT FROM (p->'matched'->>(field||'_base'))::numeric+delta THEN RAISE EXCEPTION 'Frozen original variance residual differs'; END IF;
        END LOOP;
        IF (p->'actual'->>'tax_base')::numeric IS DISTINCT FROM (p->'actual'->>'gross_base')::numeric-(p->'actual'->>'net_base')::numeric OR (p->'variance'->>'tax_base')::numeric IS DISTINCT FROM (p->'actual'->>'tax_base')::numeric-(p->'matched'->>'tax_base')::numeric OR EXISTS(SELECT FROM jsonb_each_text(p->'actual') a WHERE a.key LIKE '%_base' AND (a.value::numeric<0 OR a.value::numeric>9999999999.99)) THEN RAISE EXCEPTION 'Supplied base components differ'; END IF;
        RETURN NULL;
      END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER supplier_match_v2_bound AFTER INSERT ON supplier_invoice_matches DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_match_v2()')
    op.execute("""CREATE FUNCTION validate_supplier_invoice_v2() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE e record; w record; p record; d record; matches jsonb; n numeric; b numeric; BEGIN
      IF TG_TABLE_NAME='supplier_invoice_matches' THEN SELECT * INTO e FROM supplier_invoices_v2 WHERE id=NEW.invoice_id; ELSE SELECT * INTO e FROM supplier_invoices_v2 WHERE id=NEW.id; END IF;
      SELECT * INTO w FROM workflow_records WHERE id=e.id;SELECT * INTO p FROM workflow_records WHERE id=e.po_id;SELECT * INTO d FROM workflow_records WHERE id=e.evidence_id;
      IF w.kind IS DISTINCT FROM 'supplier_invoice_v2' OR w.company_id IS DISTINCT FROM e.company_id OR w.branch_id IS DISTINCT FROM e.branch_id OR p.kind IS DISTINCT FROM 'po' OR p.company_id IS DISTINCT FROM e.company_id OR p.branch_id IS DISTINCT FROM e.branch_id OR p.payload->>'supplier_id' IS DISTINCT FROM e.supplier_id::text
        OR d.kind IS DISTINCT FROM 'supplier_evidence' OR d.company_id IS DISTINCT FROM e.company_id OR d.branch_id IS DISTINCT FROM e.branch_id OR d.payload->>'supplier_id' IS DISTINCT FROM e.supplier_id::text OR d.payload->>'purpose' IS DISTINCT FROM 'invoice'
        OR w.payload->>'contract_version' IS DISTINCT FROM 'supplier-invoice-v2' OR w.payload->>'evidence_id' IS DISTINCT FROM e.evidence_id::text OR w.payload->>'evidence_sha256' IS DISTINCT FROM d.payload->>'sha256' OR w.payload->>'reference' IS DISTINCT FROM e.reference OR w.payload->>'po_id' IS DISTINCT FROM e.po_id::text OR w.payload->>'supplier_id' IS DISTINCT FROM e.supplier_id::text
        OR w.payload->>'currency_code' IS DISTINCT FROM e.currency_code OR (w.payload->>'currency_places')::int IS DISTINCT FROM e.currency_places OR w.payload->>'base_currency_code' IS DISTINCT FROM e.base_currency_code OR (w.payload->>'exchange_rate_snapshot')::numeric IS DISTINCT FROM e.exchange_rate
        OR p.payload->'financial_terms'->>'currency_code' IS DISTINCT FROM e.currency_code OR (p.payload->'financial_terms'->>'currency_places')::int IS DISTINCT FROM e.currency_places OR p.payload->'financial_terms'->>'base_currency_code' IS DISTINCT FROM e.base_currency_code OR (p.payload->'financial_terms'->>'exchange_rate_snapshot')::numeric IS DISTINCT FROM e.exchange_rate
        OR (w.payload->>'amount_original')::numeric IS DISTINCT FROM e.amount_original OR (w.payload->>'amount_base')::numeric IS DISTINCT FROM e.amount_base OR (w.payload->>'issued_on')::date IS NULL OR w.payload->'payment_moved' IS DISTINCT FROM 'false'::jsonb OR w.payload->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb
      THEN RAISE EXCEPTION 'Original supplied invoice v2 scope/disclosure differs'; END IF;
      SELECT jsonb_agg(payload ORDER BY receipt_id::text,line_id::text),sum((payload->'actual'->>'gross_original')::numeric),sum((payload->'actual'->>'gross_base')::numeric) INTO matches,n,b FROM supplier_invoice_matches WHERE invoice_id=e.id;
      IF matches IS NULL OR matches IS DISTINCT FROM w.payload->'matches' OR n IS DISTINCT FROM e.amount_original OR b IS DISTINCT FROM e.amount_base THEN RAISE EXCEPTION 'Original supplied invoice v2 totals/matches differ'; END IF;
      IF NOT EXISTS(SELECT FROM workflow_commands q WHERE q.record_id=w.id AND q.company_id=w.company_id AND q.kind=w.kind AND q.result->'payload'=w.payload AND q.result->>'request_id'=q.request_id::text AND q.result->>'id'=w.id::text AND q.result->>'company_id'=w.company_id::text AND q.result->>'branch_id'=w.branch_id::text) THEN RAISE EXCEPTION 'Original supplied invoice v2 proof missing'; END IF;
      RETURN NULL; END $$""")
    for table in ['supplier_invoices_v2','supplier_invoice_matches']:
        op.execute(f'CREATE CONSTRAINT TRIGGER {table}_bound AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_invoice_v2()')
    op.execute("""CREATE FUNCTION validate_supplier_application_v2() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE c record; i record; w record; old_used numeric; old_base numeric; n numeric; b numeric; target uuid; contract text; prior numeric;
      BEGIN
        SELECT * INTO c FROM supplier_ledger_entries WHERE id=NEW.credit_id;SELECT * INTO w FROM workflow_records WHERE id=NEW.id;
        IF NEW.legacy_invoice_id IS NOT NULL THEN SELECT * INTO i FROM supplier_ledger_entries WHERE id=NEW.legacy_invoice_id;target=NEW.legacy_invoice_id;contract='legacy';IF i.kind IS DISTINCT FROM 'invoice' THEN RAISE EXCEPTION 'Actual legacy invoice required'; END IF;
        ELSE SELECT * INTO i FROM supplier_invoices_v2 WHERE id=NEW.invoice_v2_id;target=NEW.invoice_v2_id;contract='v2'; END IF;
        IF c.kind IS DISTINCT FROM 'credit' OR c.company_id IS DISTINCT FROM NEW.company_id OR i.company_id IS DISTINCT FROM NEW.company_id OR c.branch_id IS DISTINCT FROM NEW.branch_id OR i.branch_id IS DISTINCT FROM NEW.branch_id OR c.supplier_id IS DISTINCT FROM NEW.supplier_id OR i.supplier_id IS DISTINCT FROM NEW.supplier_id OR c.currency_code IS DISTINCT FROM i.currency_code OR c.currency_places IS DISTINCT FROM i.currency_places OR c.base_currency_code IS DISTINCT FROM i.base_currency_code OR NEW.amount_original<>round(NEW.amount_original,c.currency_places)
          OR w.kind IS DISTINCT FROM 'supplier_application_v2' OR w.company_id IS DISTINCT FROM NEW.company_id OR w.branch_id IS DISTINCT FROM NEW.branch_id OR w.payload->>'contract_version' IS DISTINCT FROM 'supplier-application-v2' OR w.payload->>'invoice_contract' IS DISTINCT FROM contract OR w.payload->>'invoice_id' IS DISTINCT FROM target::text OR w.payload->>'credit_id' IS DISTINCT FROM c.id::text OR w.payload->>'supplier_id' IS DISTINCT FROM NEW.supplier_id::text OR w.payload->>'currency_code' IS DISTINCT FROM c.currency_code OR (w.payload->>'currency_places')::int IS DISTINCT FROM c.currency_places OR w.payload->>'base_currency_code' IS DISTINCT FROM c.base_currency_code
          OR (w.payload->>'amount_original')::numeric IS DISTINCT FROM NEW.amount_original OR (w.payload->>'credit_base')::numeric IS DISTINCT FROM NEW.credit_base OR (w.payload->>'invoice_base')::numeric IS DISTINCT FROM NEW.invoice_base OR (w.payload->>'variance_base')::numeric IS DISTINCT FROM NEW.variance_base OR w.payload->'payment_moved' IS DISTINCT FROM 'false'::jsonb OR w.payload->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb
        THEN RAISE EXCEPTION 'Original application v2 scope/disclosure differs'; END IF;
        SELECT coalesce(sum(amount_original),0),coalesce(sum(credit_base),0) INTO old_used,old_base FROM supplier_credit_applications WHERE credit_id=c.id;
        SELECT coalesce(sum(amount_original),0)+old_used,coalesce(sum(credit_base),0)+old_base INTO n,b FROM supplier_applications_v2 WHERE credit_id=c.id;
        prior=(w.payload->>'credit_used_before')::numeric;
        IF n>c.amount_original OR b<>round(c.amount_base*n/c.amount_original,2) OR prior IS NULL OR NEW.credit_base<>round(c.amount_base*(prior+NEW.amount_original)/c.amount_original,2)-round(c.amount_base*prior/c.amount_original,2)
          OR EXISTS(SELECT FROM (SELECT (r.payload->>'credit_used_before')::numeric AS first,lag((r.payload->>'credit_used_before')::numeric+a.amount_original,1,old_used) OVER(ORDER BY (r.payload->>'credit_used_before')::numeric) AS previous FROM supplier_applications_v2 a JOIN workflow_records r ON r.id=a.id WHERE a.credit_id=c.id) x WHERE first<>previous)
        THEN RAISE EXCEPTION 'Combined original credit capacity/residual differs'; END IF;
        IF contract='legacy' THEN SELECT coalesce(sum(amount_original),0),coalesce(sum(invoice_base),0) INTO old_used,old_base FROM supplier_credit_applications WHERE invoice_id=i.id;ELSE old_used=0;old_base=0; END IF;
        SELECT coalesce(sum(amount_original),0)+old_used,coalesce(sum(invoice_base),0)+old_base INTO n,b FROM supplier_applications_v2 WHERE legacy_invoice_id=target OR invoice_v2_id=target;
        prior=(w.payload->>'invoice_used_before')::numeric;
        IF n>i.amount_original OR b<>round(i.amount_base*n/i.amount_original,2) OR prior IS NULL OR NEW.invoice_base<>round(i.amount_base*(prior+NEW.amount_original)/i.amount_original,2)-round(i.amount_base*prior/i.amount_original,2)
          OR EXISTS(SELECT FROM (SELECT (r.payload->>'invoice_used_before')::numeric AS first,lag((r.payload->>'invoice_used_before')::numeric+a.amount_original,1,old_used) OVER(ORDER BY (r.payload->>'invoice_used_before')::numeric) AS previous FROM supplier_applications_v2 a JOIN workflow_records r ON r.id=a.id WHERE a.legacy_invoice_id=target OR a.invoice_v2_id=target) x WHERE first<>previous)
        THEN RAISE EXCEPTION 'Combined original payable capacity/residual differs'; END IF;
        IF NOT EXISTS(SELECT FROM workflow_commands q WHERE q.record_id=w.id AND q.company_id=w.company_id AND q.kind=w.kind AND q.result->'payload'=w.payload AND q.result->>'request_id'=q.request_id::text AND q.result->>'id'=w.id::text AND q.result->>'company_id'=w.company_id::text AND q.result->>'branch_id'=w.branch_id::text) THEN RAISE EXCEPTION 'Original application v2 proof missing'; END IF;
        RETURN NULL;
      END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER supplier_application_v2_bound AFTER INSERT ON supplier_applications_v2 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_application_v2()')

def downgrade():raise RuntimeError('Preserve original matches, variances, combined applications, revocations and immutable evidence; recover forward')
