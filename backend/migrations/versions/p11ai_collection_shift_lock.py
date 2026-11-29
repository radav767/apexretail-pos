"""Serialize journal insertion with target-shift closing; no route enablement."""
from alembic import op
revision='p11ai_collection_shift_lock'
down_revision='p11ah_collection_refund_journal'
branch_labels=depends_on=None

def upgrade():
    op.execute("""CREATE OR REPLACE FUNCTION lock_collection_refund_source() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE c record; r record; original uuid;
    BEGIN
      SELECT * INTO c FROM credit_settlements WHERE id=NEW.collection_id;
      SELECT sale_id INTO original FROM credit_receivables WHERE id=c.receivable_id;
      PERFORM 1 FROM sales WHERE id=original FOR UPDATE;
      PERFORM 1 FROM cashier_shifts WHERE id=(SELECT shift_id FROM sales WHERE id=NEW.refund_sale_id) FOR UPDATE;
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
    END $$""")

def downgrade():
    raise RuntimeError('Retain original refund/shift serialization and all revocations; use forward recovery')
