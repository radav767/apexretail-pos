"""Original collection refund journal; no endpoint/posting enablement."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11ah_collection_refund_journal'
down_revision='p11ag_collection_precision'
branch_labels=depends_on=None

def upgrade():
    op.create_table('credit_collection_refunds',
        s.Column('id',UUID(as_uuid=True),primary_key=True),
        s.Column('company_id',UUID(as_uuid=True),s.ForeignKey('companies.id'),nullable=False),
        s.Column('refund_sale_id',UUID(as_uuid=True),s.ForeignKey('sales.id',ondelete='RESTRICT'),nullable=False),
        s.Column('receivable_id',UUID(as_uuid=True),s.ForeignKey('credit_receivables.id',ondelete='RESTRICT'),nullable=False),
        s.Column('collection_id',UUID(as_uuid=True),s.ForeignKey('credit_settlements.id',ondelete='RESTRICT'),nullable=False),
        s.Column('collection_command_hash',s.String(64),nullable=False),
        s.Column('base_currency_code',s.String(8),nullable=False),s.Column('payment_currency_code',s.String(8),nullable=False),
        s.Column('base_places_snapshot',s.Integer(),nullable=False),s.Column('payment_places_snapshot',s.Integer(),nullable=False),
        s.Column('exchange_rate_id',UUID(as_uuid=True),s.ForeignKey('currency_exchange_rates.id',ondelete='RESTRICT')),
        s.Column('exchange_rate_snapshot',s.Numeric(20,10),nullable=False),
        s.Column('amount_base',s.Numeric(12,2),nullable=False),s.Column('amount_original',s.Numeric(18,4),nullable=False),
        s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),
        s.UniqueConstraint('refund_sale_id','collection_id',name='uq_credit_refund_original_collection'),
        s.CheckConstraint("amount_base>0 AND amount_original>0 AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND base_places_snapshot=2 AND payment_places_snapshot BETWEEN 0 AND 4 AND amount_original=round(amount_original,payment_places_snapshot)",name='ck_credit_refund_original_units'))
    op.create_index('ix_credit_collection_refunds_collection_id','credit_collection_refunds',['collection_id'])
    op.execute('CREATE TRIGGER credit_collection_refund_immutable BEFORE UPDATE OR DELETE ON credit_collection_refunds FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
    # Every insertion acquires original sale -> receivable -> collection locks.
    # Compatible with the future atomic refund adapter and existing collection
    # receivable lock, without holding any lock through provider/network I/O.
    op.execute('''CREATE FUNCTION lock_collection_refund_source() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE c record; r record; original uuid;
    BEGIN
      SELECT * INTO c FROM credit_settlements WHERE id=NEW.collection_id;
      SELECT sale_id INTO original FROM credit_receivables WHERE id=c.receivable_id;
      PERFORM 1 FROM sales WHERE id=original FOR UPDATE;
      SELECT * INTO r FROM credit_receivables WHERE id=c.receivable_id FOR UPDATE;
      SELECT * INTO c FROM credit_settlements WHERE id=NEW.collection_id FOR UPDATE;
      IF c.id IS NULL OR r.id IS NULL OR c.company_id<>NEW.company_id OR r.company_id<>NEW.company_id
        OR c.receivable_id<>NEW.receivable_id OR c.customer_id<>r.customer_id OR c.payment_method<>'cash'
        OR c.command_hash IS NULL OR c.command_hash !~ '^[a-f0-9]{64}$'
        OR c.amount<=0 OR c.amount::text IN ('NaN','Infinity','-Infinity')
        OR c.original_amount IS NULL OR c.original_amount<=0 OR c.original_amount::text IN ('NaN','Infinity','-Infinity')
        OR c.tendered_amount_original IS NULL OR c.change_amount_original IS NULL
        OR c.tendered_amount_original-c.change_amount_original<>c.original_amount
        OR c.exchange_rate_snapshot IS NULL OR c.exchange_rate_snapshot<=0
        OR c.exchange_rate_snapshot::text IN ('NaN','Infinity','-Infinity')
        OR c.base_places_snapshot IS DISTINCT FROM 2 OR c.payment_places_snapshot IS NULL
        OR c.base_currency_code IS NULL OR c.payment_currency_code IS NULL
        OR ROW(NEW.collection_command_hash,NEW.base_currency_code,NEW.payment_currency_code,NEW.base_places_snapshot,
          NEW.payment_places_snapshot,NEW.exchange_rate_id,NEW.exchange_rate_snapshot)
          IS DISTINCT FROM ROW(c.command_hash,c.base_currency_code,c.payment_currency_code,c.base_places_snapshot,
          c.payment_places_snapshot,c.exchange_rate_id,c.exchange_rate_snapshot)
      THEN RAISE EXCEPTION 'Original collection refund provenance requires review'; END IF;
      IF c.original_amount<>round(c.original_amount,c.payment_places_snapshot)
        OR (c.amount<>round(c.original_amount/c.exchange_rate_snapshot,2)
            AND c.original_amount<>round(c.amount*c.exchange_rate_snapshot,c.payment_places_snapshot))
      THEN RAISE EXCEPTION 'Original collection rounding provenance differs'; END IF;
      RETURN NEW;
    END $$''')
    op.execute('CREATE TRIGGER collection_refund_source BEFORE INSERT ON credit_collection_refunds FOR EACH ROW EXECUTE FUNCTION lock_collection_refund_source()')
    op.execute('''CREATE FUNCTION validate_collection_refund_budget() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE target uuid; refund record; original record; recv record; notes numeric; paid numeric;
    BEGIN
      IF TG_TABLE_NAME='sales' THEN target=NEW.id; ELSE target=NEW.refund_sale_id; END IF;
      SELECT * INTO refund FROM sales WHERE id=target;
      IF TG_TABLE_NAME='credit_refund_adjustments' AND refund.payment_method IS DISTINCT FROM 'collection_refund' THEN RETURN NULL; END IF;
      SELECT * INTO original FROM sales WHERE id=refund.original_sale_id FOR UPDATE;
      SELECT * INTO recv FROM credit_receivables WHERE sale_id=original.id AND company_id=original.company_id FOR UPDATE;
      IF refund.id IS NULL OR refund.payment_method IS DISTINCT FROM 'collection_refund'
        OR original.payment_method IS DISTINCT FROM 'credit' OR recv.id IS NULL
        OR refund.company_id<>original.company_id OR refund.customer_id IS DISTINCT FROM original.customer_id
        OR original.total_amount<=0 OR refund.total_amount>=0
        OR recv.original_amount<>original.total_amount OR recv.currency_code IS DISTINCT FROM original.base_currency_code
        OR refund.base_currency_code IS DISTINCT FROM original.base_currency_code
        OR refund.payment_currency_code IS NOT NULL OR refund.payment_amount_original IS NOT NULL
        OR refund.exchange_rate_snapshot IS NOT NULL OR refund.exchange_rate_id IS NOT NULL
      THEN RAISE EXCEPTION 'Original collected-credit refund ownership differs'; END IF;
      SELECT COALESCE(sum(amount),0) INTO notes FROM credit_refund_adjustments WHERE refund_sale_id=target;
      SELECT COALESCE(sum(amount_base),0) INTO paid FROM credit_collection_refunds WHERE refund_sale_id=target;
      IF notes+paid<>-refund.total_amount
        OR EXISTS(SELECT FROM credit_refund_adjustments WHERE refund_sale_id=target AND (company_id<>refund.company_id OR receivable_id<>recv.id))
        OR EXISTS(SELECT FROM credit_collection_refunds WHERE refund_sale_id=target AND (company_id<>refund.company_id OR receivable_id<>recv.id))
      THEN RAISE EXCEPTION 'Collection refund debt/payout totals differ'; END IF;
      IF EXISTS(SELECT FROM sales WHERE original_sale_id=original.id AND total_amount>=0)
        OR (SELECT COALESCE(sum(-total_amount),0) FROM sales WHERE original_sale_id=original.id)>original.total_amount
        OR recv.amount_settled<>(SELECT COALESCE(sum(amount),0) FROM credit_settlements WHERE receivable_id=recv.id AND company_id=recv.company_id)
        OR recv.amount_credited<>(SELECT COALESCE(sum(amount),0) FROM credit_refund_adjustments WHERE receivable_id=recv.id AND company_id=recv.company_id)
      THEN RAISE EXCEPTION 'Original credit/refund projections require review'; END IF;
      IF EXISTS(SELECT FROM credit_collection_refunds a JOIN credit_settlements c ON c.id=a.collection_id
        WHERE a.receivable_id=recv.id GROUP BY c.id
        HAVING sum(a.amount_base)>c.amount OR sum(a.amount_original)>c.original_amount
          OR sum(a.amount_original)<>round(c.original_amount*sum(a.amount_base)/c.amount,c.payment_places_snapshot))
      THEN RAISE EXCEPTION 'Original collection cumulative refund budget differs'; END IF;
      IF paid>0 AND NOT (TG_TABLE_NAME='sales' AND TG_OP='UPDATE') AND NOT EXISTS(SELECT FROM cashier_shifts WHERE id=refund.shift_id AND company_id=refund.company_id
        AND branch_id=refund.branch_id AND device_id=refund.device_id AND status='open')
      THEN RAISE EXCEPTION 'Cash collection refund requires its current open shift'; END IF;
      IF EXISTS(SELECT FROM credit_collection_refunds a WHERE a.refund_sale_id=target AND NOT EXISTS(
        SELECT FROM cashier_shift_currency_snapshots q WHERE q.shift_id=refund.shift_id AND q.company_id=refund.company_id
          AND q.currency_code=a.payment_currency_code AND q.decimal_places_snapshot=a.payment_places_snapshot AND q.cash_accepted_snapshot))
      THEN RAISE EXCEPTION 'Original collection refund currency differs from target shift'; END IF;
      RETURN NULL;
    END $$''')
    op.execute('CREATE CONSTRAINT TRIGGER credit_collection_refund_budget AFTER INSERT ON credit_collection_refunds DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_collection_refund_budget()')
    op.execute("CREATE CONSTRAINT TRIGGER credit_collection_refund_sale AFTER INSERT OR UPDATE ON sales DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.payment_method='collection_refund') EXECUTE FUNCTION validate_collection_refund_budget()")
    op.execute('CREATE CONSTRAINT TRIGGER credit_collection_refund_note AFTER INSERT ON credit_refund_adjustments DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_collection_refund_budget()')
    op.execute('''CREATE FUNCTION freeze_collection_refund_evidence() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_TABLE_NAME='credit_settlements' AND EXISTS(SELECT FROM credit_collection_refunds WHERE collection_id=OLD.id)
          AND to_jsonb(NEW) IS DISTINCT FROM to_jsonb(OLD) THEN RAISE EXCEPTION 'Refunded collection source is immutable'; END IF;
      IF TG_TABLE_NAME='sales' AND OLD.payment_method='credit'
        AND EXISTS(SELECT FROM credit_collection_refunds a JOIN credit_receivables r ON r.id=a.receivable_id WHERE r.sale_id=OLD.id)
        AND (to_jsonb(NEW)-'reprint_count'-'last_reprinted_at'-'status') IS DISTINCT FROM (to_jsonb(OLD)-'reprint_count'-'last_reprinted_at'-'status')
      THEN RAISE EXCEPTION 'Refunded original credit sale is immutable'; END IF;
      IF TG_TABLE_NAME='sales' AND OLD.payment_method='collection_refund'
          AND (to_jsonb(NEW)-'reprint_count'-'last_reprinted_at') IS DISTINCT FROM (to_jsonb(OLD)-'reprint_count'-'last_reprinted_at')
      THEN RAISE EXCEPTION 'Original collection refund is immutable'; END IF;
      RETURN NEW;
    END $$''')
    op.execute('CREATE TRIGGER refunded_collection_frozen BEFORE UPDATE ON credit_settlements FOR EACH ROW EXECUTE FUNCTION freeze_collection_refund_evidence()')
    op.execute('CREATE TRIGGER collection_refund_frozen BEFORE UPDATE ON sales FOR EACH ROW EXECUTE FUNCTION freeze_collection_refund_evidence()')
    # New table follows the existing reviewed append-only application grant;
    # no ownership/role/old-table grants are changed.
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON credit_collection_refunds TO apex_user; END IF; END $$")

def downgrade():
    raise RuntimeError('Retain original collection budgets, transaction evidence and all revocations; use forward recovery')
