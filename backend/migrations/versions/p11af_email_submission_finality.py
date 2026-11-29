"""An acknowledged submission cannot be changed back into an eligible job."""
from alembic import op
revision='p11af_email_submission_finality'
down_revision='p11ae_email_channel_binding'
branch_labels=depends_on=None

def upgrade():
    op.create_check_constraint('ck_business_email_submission_final','business_email_outbox',"submitted_at IS NULL OR status='submitted'")

def downgrade():
    raise RuntimeError('Keep acknowledged submission finality and original reset revocations; use forward recovery')
