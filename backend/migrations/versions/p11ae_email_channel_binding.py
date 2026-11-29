"""Never promote old sink jobs into live SMTP when configuration changes."""
from alembic import op
import sqlalchemy as s
revision='p11ae_email_channel_binding'
down_revision='p11ad_recovery_submission'
branch_labels=depends_on=None

def upgrade():
    op.add_column('business_email_outbox',s.Column('delivery_channel',s.String(20),nullable=False,server_default='test_sink'))
    op.create_check_constraint('ck_business_email_channel','business_email_outbox',"delivery_channel IN ('test_sink','smtp')")
    op.execute("""CREATE FUNCTION preserve_business_email_channel() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.delivery_channel IS DISTINCT FROM OLD.delivery_channel
      THEN RAISE EXCEPTION 'Original email delivery channel is immutable'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_business_email_channel BEFORE UPDATE ON business_email_outbox FOR EACH ROW EXECUTE FUNCTION preserve_business_email_channel()')

def downgrade():
    raise RuntimeError('Preserve original sink/SMTP channel evidence; use forward recovery')
