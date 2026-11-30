"""Immutable command/result bytes; all stock/debt/journal/proof effects commit together."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11aj_collection_result'
down_revision='p11ai_collection_shift_lock'
branch_labels=depends_on=None

def upgrade():
    op.create_table('collection_refund_results',
        s.Column('request_id',UUID(as_uuid=True),s.ForeignKey('refund_command_receipts.request_id',ondelete='RESTRICT'),primary_key=True),
        s.Column('company_id',UUID(as_uuid=True),s.ForeignKey('companies.id'),nullable=False),
        s.Column('sale_id',UUID(as_uuid=True),s.ForeignKey('sales.id',ondelete='RESTRICT'),nullable=False,unique=True),
        s.Column('result_json',s.Text,nullable=False),s.Column('result_sha256',s.String(64),nullable=False),
        s.CheckConstraint("octet_length(result_json) BETWEEN 2 AND 2097152 AND result_sha256=encode(sha256(convert_to(result_json,'UTF8')),'hex')",name='ck_collection_result_digest'))
    op.execute('CREATE TRIGGER collection_refund_result_immutable BEFORE UPDATE OR DELETE ON collection_refund_results FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
    op.execute("""CREATE FUNCTION validate_collection_result() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE proof record; sale record; body jsonb;
      BEGIN
        SELECT * INTO proof FROM refund_command_receipts WHERE request_id=NEW.request_id;
        SELECT * INTO sale FROM sales WHERE id=NEW.sale_id;
        body=NEW.result_json::jsonb;
        IF proof.company_id IS DISTINCT FROM NEW.company_id OR proof.sale_id IS DISTINCT FROM NEW.sale_id
          OR sale.company_id IS DISTINCT FROM NEW.company_id OR sale.payment_method IS DISTINCT FROM 'collection_refund'
          OR body->>'contract_version' IS DISTINCT FROM 'collection-refund-v1'
          OR body->>'request_id' IS DISTINCT FROM NEW.request_id::text
          OR body->'sale'->>'id' IS DISTINCT FROM NEW.sale_id::text
          OR body->'sale'->>'company_id' IS DISTINCT FROM NEW.company_id::text
        THEN RAISE EXCEPTION 'Original collection refund result proof differs'; END IF;
        RETURN NEW;
      END $$""")
    op.execute('CREATE TRIGGER collection_refund_result_bound BEFORE INSERT ON collection_refund_results FOR EACH ROW EXECUTE FUNCTION validate_collection_result()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON collection_refund_results TO apex_user; END IF; END $$")

def downgrade():
    raise RuntimeError('Retain original response bytes, stock/debt/payment proofs and every revocation; use forward recovery')
