"""Original receipt/return-bound manual supplier documents and noncash credit applications."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11al_supplier_ledger'
down_revision='p11ak_collection_result_bound'
branch_labels=depends_on=None

def upgrade():
    u=lambda name,target,**kw:s.Column(name,UUID(as_uuid=True),s.ForeignKey(target),**kw)
    op.create_table('supplier_ledger_entries',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('supplier_id','workflow_records.id',nullable=False),u('po_id','workflow_records.id',nullable=False),s.Column('kind',s.String(10),nullable=False),u('source_return_id','workflow_commands.request_id'),s.Column('reference',s.String(120),nullable=False),u('evidence_id','workflow_records.id',nullable=False),s.Column('currency_code',s.String(8),nullable=False),s.Column('currency_places',s.Integer,nullable=False),s.Column('base_currency_code',s.String(8),nullable=False),s.Column('exchange_rate',s.Numeric(20,10),nullable=False),s.Column('amount_original',s.Numeric(18,4),nullable=False),s.Column('amount_base',s.Numeric(12,2),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('company_id','supplier_id','kind','reference',name='uq_supplier_document_reference'),s.CheckConstraint("kind IN ('invoice','credit') AND amount_original>0 AND amount_base>=0 AND currency_places BETWEEN 0 AND 4 AND amount_original=round(amount_original,currency_places) AND exchange_rate>0 AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND exchange_rate::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_supplier_ledger_units'))
    op.create_table('supplier_invoice_receipts',u('invoice_id','supplier_ledger_entries.id',primary_key=True),u('receipt_id','workflow_commands.request_id',primary_key=True,unique=True))
    op.create_table('supplier_credit_applications',u('id','workflow_records.id',primary_key=True),u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('supplier_id','workflow_records.id',nullable=False),u('credit_id','supplier_ledger_entries.id',nullable=False),u('invoice_id','supplier_ledger_entries.id',nullable=False),s.Column('amount_original',s.Numeric(18,4),nullable=False),s.Column('credit_base',s.Numeric(12,2),nullable=False),s.Column('invoice_base',s.Numeric(12,2),nullable=False),s.Column('variance_base',s.Numeric(12,2),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.CheckConstraint("amount_original>0 AND credit_base>=0 AND invoice_base>=0 AND variance_base=credit_base-invoice_base AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND credit_base::text NOT IN ('NaN','Infinity','-Infinity') AND invoice_base::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_supplier_credit_application'))
    for table in ['supplier_ledger_entries','supplier_invoice_receipts','supplier_credit_applications']:
        op.execute(f'CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
        op.execute(f"DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON {table} TO apex_user; END IF; END $$")
    op.execute("CREATE TRIGGER supplier_records_immutable BEFORE UPDATE OR DELETE ON workflow_records FOR EACH ROW WHEN(OLD.kind IN ('supplier_evidence','supplier_invoice','supplier_credit','supplier_application')) EXECUTE FUNCTION reject_tip_mutation()")
    op.execute("""CREATE FUNCTION lock_supplier_ledger() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      PERFORM pg_advisory_xact_lock(hashtextextended('phase11-supplier-ledger:'||NEW.company_id::text||':'||NEW.supplier_id::text,0)); RETURN NEW; END $$""")
    for table in ['supplier_ledger_entries','supplier_credit_applications']:
        op.execute(f'CREATE TRIGGER {table}_lock BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION lock_supplier_ledger()')
    op.execute("""CREATE FUNCTION validate_supplier_entry() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE e record; p record; d record; w record; c record; native numeric; base numeric; budget numeric; used numeric; target uuid;
      BEGIN
        IF TG_TABLE_NAME='supplier_invoice_receipts' THEN target=NEW.invoice_id; ELSE target=NEW.id; END IF;
        SELECT * INTO e FROM supplier_ledger_entries WHERE id=target;
        SELECT * INTO p FROM workflow_records WHERE id=e.po_id;
        SELECT * INTO d FROM workflow_records WHERE id=e.evidence_id;
        SELECT * INTO w FROM workflow_records WHERE id=e.id;
        IF e.id IS NULL OR p.kind IS DISTINCT FROM 'po' OR p.company_id IS DISTINCT FROM e.company_id OR p.branch_id IS DISTINCT FROM e.branch_id
          OR p.payload->>'supplier_id' IS DISTINCT FROM e.supplier_id::text OR w.company_id IS DISTINCT FROM e.company_id OR w.branch_id IS DISTINCT FROM e.branch_id
          OR w.kind IS DISTINCT FROM ('supplier_'||e.kind) OR d.kind IS DISTINCT FROM 'supplier_evidence' OR d.company_id IS DISTINCT FROM e.company_id OR d.branch_id IS DISTINCT FROM e.branch_id
          OR d.payload->>'supplier_id' IS DISTINCT FROM e.supplier_id::text OR d.payload->>'purpose' IS DISTINCT FROM e.kind
          OR p.payload->'financial_terms'->>'currency_code' IS DISTINCT FROM e.currency_code OR (p.payload->'financial_terms'->>'currency_places')::int IS DISTINCT FROM e.currency_places
          OR p.payload->'financial_terms'->>'base_currency_code' IS DISTINCT FROM e.base_currency_code OR (p.payload->'financial_terms'->>'exchange_rate_snapshot')::numeric IS DISTINCT FROM e.exchange_rate
          OR w.payload->>'reference' IS DISTINCT FROM e.reference OR (w.payload->>'amount_original')::numeric IS DISTINCT FROM e.amount_original OR (w.payload->>'amount_base')::numeric IS DISTINCT FROM e.amount_base
        THEN RAISE EXCEPTION 'Supplier document/source scope differs'; END IF;
        IF e.kind='invoice' THEN
          IF e.source_return_id IS NOT NULL OR e.amount_base<=0 OR NOT EXISTS(SELECT FROM supplier_invoice_receipts WHERE invoice_id=e.id) THEN RAISE EXCEPTION 'Supplier invoice requires received source evidence'; END IF;
          IF EXISTS(SELECT FROM supplier_invoice_receipts l JOIN workflow_commands q ON q.request_id=l.receipt_id WHERE l.invoice_id=e.id AND (q.kind<>'po_receive' OR q.company_id<>e.company_id OR q.record_id<>e.po_id OR q.result->'financial_allocations' IS NULL)) THEN RAISE EXCEPTION 'Supplier invoice receipt source differs'; END IF;
          SELECT sum((r->>'gross_original')::numeric),sum((r->>'gross_base')::numeric) INTO native,base FROM supplier_invoice_receipts l JOIN workflow_commands q ON q.request_id=l.receipt_id CROSS JOIN LATERAL jsonb_array_elements(q.result->'financial_allocations'->'rows') r WHERE l.invoice_id=e.id;
          IF native IS DISTINCT FROM e.amount_original OR base IS DISTINCT FROM e.amount_base THEN RAISE EXCEPTION 'Supplier invoice differs from matched receipts; variance review required'; END IF;
        ELSE
          SELECT * INTO c FROM workflow_commands WHERE request_id=e.source_return_id;
          IF c.kind IS DISTINCT FROM 'supplier_return' OR c.company_id IS DISTINCT FROM e.company_id OR c.record_id IS DISTINCT FROM e.po_id OR c.result->'financial_claim' IS NULL THEN RAISE EXCEPTION 'Supplier credit requires an original valued return'; END IF;
          budget=(c.result->'financial_claim'->'allocation'->>'gross_original')::numeric;
          SELECT sum(amount_original),sum(amount_base) INTO native,base FROM supplier_ledger_entries WHERE source_return_id=e.source_return_id AND kind='credit';
          IF native>budget OR base<>round((c.result->'financial_claim'->'allocation'->>'gross_base')::numeric*native/budget,2) THEN RAISE EXCEPTION 'Supplier credit exceeds original return budget'; END IF;
        END IF;
        RETURN NULL;
      END $$""")
    for table in ['supplier_ledger_entries','supplier_invoice_receipts']:
        op.execute(f'CREATE CONSTRAINT TRIGGER {table}_bound AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_entry()')
    op.execute("""CREATE FUNCTION validate_supplier_application() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE c record; i record; w record; native numeric; base numeric;
      BEGIN
        SELECT * INTO c FROM supplier_ledger_entries WHERE id=NEW.credit_id;
        SELECT * INTO i FROM supplier_ledger_entries WHERE id=NEW.invoice_id;
        SELECT * INTO w FROM workflow_records WHERE id=NEW.id;
        IF c.kind IS DISTINCT FROM 'credit' OR i.kind IS DISTINCT FROM 'invoice' OR c.company_id<>NEW.company_id OR i.company_id<>NEW.company_id OR c.branch_id<>NEW.branch_id OR i.branch_id<>NEW.branch_id
          OR c.supplier_id<>NEW.supplier_id OR i.supplier_id<>NEW.supplier_id OR c.currency_code<>i.currency_code OR c.currency_places<>i.currency_places OR c.base_currency_code<>i.base_currency_code
          OR w.kind IS DISTINCT FROM 'supplier_application' OR w.company_id<>NEW.company_id OR w.branch_id<>NEW.branch_id OR NEW.amount_original<>round(NEW.amount_original,c.currency_places)
        THEN RAISE EXCEPTION 'Supplier application source scope differs'; END IF;
        SELECT sum(amount_original),sum(credit_base) INTO native,base FROM supplier_credit_applications WHERE credit_id=c.id;
        IF native>c.amount_original OR base<>round(c.amount_base*native/c.amount_original,2) THEN RAISE EXCEPTION 'Supplier credit application budget differs'; END IF;
        SELECT sum(amount_original),sum(invoice_base) INTO native,base FROM supplier_credit_applications WHERE invoice_id=i.id;
        IF native>i.amount_original OR base<>round(i.amount_base*native/i.amount_original,2) THEN RAISE EXCEPTION 'Supplier payable application budget differs'; END IF;
        RETURN NULL;
      END $$""")
    op.execute('CREATE CONSTRAINT TRIGGER supplier_application_bound AFTER INSERT ON supplier_credit_applications DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_supplier_application()')

def downgrade():raise RuntimeError('Keep supplier source evidence, applications and every revocation/queue guard; use forward recovery')
