"""Freeze new collection precisions without inventing historical snapshots."""
from alembic import op
import sqlalchemy as s
revision='p11ag_collection_precision'
down_revision='p11af_email_submission_finality'
branch_labels=depends_on=None

def upgrade():
    for name in ['base_places_snapshot','payment_places_snapshot']:
        op.add_column('credit_settlements',s.Column(name,s.Integer(),nullable=True))
    op.create_check_constraint('ck_credit_settlement_precision_snapshot','credit_settlements',
        '(base_places_snapshot IS NULL AND payment_places_snapshot IS NULL) OR '
        '(base_places_snapshot IS NOT NULL AND payment_places_snapshot IS NOT NULL '
        'AND base_places_snapshot=2 AND payment_places_snapshot BETWEEN 0 AND 4)')
    op.execute('''CREATE FUNCTION freeze_collection_precision() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP='INSERT' THEN
        IF NEW.command_hash IS NOT NULL AND (NEW.base_places_snapshot IS NULL OR NEW.payment_places_snapshot IS NULL) THEN
          RAISE EXCEPTION 'New identified collection requires saved currency precision';
        END IF;
      ELSIF OLD.command_hash IS NULL AND NEW.command_hash IS NOT NULL THEN
        RAISE EXCEPTION 'Legacy collection cannot acquire invented original precision/command proof';
      ELSIF NEW.base_places_snapshot IS DISTINCT FROM OLD.base_places_snapshot
          OR NEW.payment_places_snapshot IS DISTINCT FROM OLD.payment_places_snapshot THEN
        RAISE EXCEPTION 'Original collection precision is immutable; legacy evidence requires review';
      END IF;
      RETURN NEW;
    END $$''')
    op.execute('CREATE TRIGGER collection_precision_frozen BEFORE INSERT OR UPDATE ON credit_settlements FOR EACH ROW EXECUTE FUNCTION freeze_collection_precision()')

def downgrade():
    raise RuntimeError('Retain original collection precision, transaction evidence and all revocations; use forward recovery')
