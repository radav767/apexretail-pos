"""Stock-neutral approval plans bind new returns to unchanged original command proofs."""
from alembic import op
revision='p11ao_supplier_return_plans'
down_revision='p11an_supplier_command_bound'
branch_labels=depends_on=None

def upgrade():
    op.execute("CREATE UNIQUE INDEX return_plan_original_unique ON workflow_records ((payload->'original'->>'request_id')) WHERE kind='return_plan'")
    op.execute("""CREATE FUNCTION freeze_return_plan() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP='INSERT' THEN
        IF NEW.state<>'draft' OR NEW.version<>1 OR NEW.payload->'original'->>'company_id' IS DISTINCT FROM NEW.company_id::text OR NEW.branch_id IS NULL
          OR NOT EXISTS(SELECT FROM workflow_records WHERE id=(NEW.payload->>'po_id')::uuid AND company_id=NEW.company_id AND branch_id=NEW.branch_id AND kind='po')
        THEN RAISE EXCEPTION 'Invalid original return plan'; END IF;
      ELSE
        IF NEW.payload IS DISTINCT FROM OLD.payload OR NEW.version<>OLD.version+1
          OR NOT ((OLD.state='draft' AND NEW.state IN ('reviewed','cancelled')) OR (OLD.state='reviewed' AND NEW.state IN ('approved','cancelled')) OR (OLD.state='approved' AND NEW.state IN ('posted','cancelled')))
        THEN RAISE EXCEPTION 'Frozen return plan or lifecycle changed'; END IF;
      END IF;
      RETURN NEW; END $$""")
    op.execute("CREATE TRIGGER return_plan_freeze BEFORE INSERT OR UPDATE ON workflow_records FOR EACH ROW WHEN(NEW.kind='return_plan') EXECUTE FUNCTION freeze_return_plan()")
    op.execute("""CREATE FUNCTION bind_return_plan_proof() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE p record; q record; action text;
      BEGIN
        IF TG_TABLE_NAME='workflow_commands' THEN
          SELECT * INTO p FROM workflow_records WHERE kind='return_plan' AND company_id=NEW.company_id AND payload->'original'->>'request_id'=NEW.request_id::text;
        ELSE SELECT * INTO p FROM workflow_records WHERE id=NEW.id; END IF;
        IF p.id IS NULL THEN RAISE EXCEPTION 'New supplier return requires an approved original plan'; END IF;
        IF p.state='posted' THEN
          SELECT * INTO q FROM workflow_commands WHERE request_id=(p.payload->'original'->>'request_id')::uuid;
          IF q.kind IS DISTINCT FROM 'supplier_return' OR q.company_id IS DISTINCT FROM p.company_id OR q.record_id::text IS DISTINCT FROM p.payload->>'po_id'
            OR q.result->'return_plan'->>'id' IS DISTINCT FROM p.id::text OR q.result->'return_plan'->>'state' IS DISTINCT FROM 'posted'
            OR q.result->'return_plan'->'payload' IS DISTINCT FROM p.payload
            OR q.result->>'receipt_id' IS DISTINCT FROM p.payload->'original'->>'receipt_id' OR q.result->>'line_id' IS DISTINCT FROM p.payload->'original'->>'line_id'
            OR (q.result->>'quantity')::numeric IS DISTINCT FROM (p.payload->'original'->>'quantity')::numeric
            OR q.actor_type IS DISTINCT FROM p.payload->'draft_context'->>'actor_type' OR q.actor_id::text IS DISTINCT FROM p.payload->'draft_context'->>'actor_id'
            OR q.device_id::text IS DISTINCT FROM p.payload->'draft_context'->>'device_id' OR q.assignment_revision IS DISTINCT FROM (p.payload->'draft_context'->>'assignment_revision')::int
            OR NOT EXISTS(SELECT FROM inventory_movements m WHERE m.id=(q.result->>'movement_id')::uuid AND m.company_id=p.company_id AND m.branch_id=p.branch_id AND m.movement_type='supplier_return')
          THEN RAISE EXCEPTION 'Original approved return posting proof differs'; END IF;
          IF NOT EXISTS(SELECT FROM workflow_commands WHERE record_id=p.id AND kind='return_plan_approve') THEN RAISE EXCEPTION 'Original return approval proof missing'; END IF;
        ELSE
          action=CASE p.state WHEN 'draft' THEN 'create' WHEN 'reviewed' THEN 'review' WHEN 'approved' THEN 'approve' WHEN 'cancelled' THEN 'cancel' END;
          IF action IS NULL OR NOT EXISTS(SELECT FROM workflow_commands WHERE record_id=p.id AND company_id=p.company_id AND kind='return_plan_'||action AND result->>'state'=p.state AND result->'payload'=p.payload)
          THEN RAISE EXCEPTION 'Return lifecycle command proof missing'; END IF;
          IF p.state='cancelled' AND NOT EXISTS(SELECT FROM workflow_cancellations WHERE request_id=(p.payload->'original'->>'request_id')::uuid AND company_id=p.company_id AND actor_type=p.payload->'draft_context'->>'actor_type' AND actor_id::text=p.payload->'draft_context'->>'actor_id')
          THEN RAISE EXCEPTION 'Cancelled return requires the original delayed-request fence'; END IF;
        END IF;
        RETURN NULL;
      END $$""")
    op.execute("CREATE CONSTRAINT TRIGGER return_plan_proof AFTER INSERT OR UPDATE ON workflow_records DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.kind='return_plan') EXECUTE FUNCTION bind_return_plan_proof()")
    op.execute("CREATE CONSTRAINT TRIGGER supplier_return_approval_proof AFTER INSERT ON workflow_commands DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.kind='supplier_return') EXECUTE FUNCTION bind_return_plan_proof()")

def downgrade():raise RuntimeError('Preserve approvals, original return commands, cancellation fences, revocations and queues; recover forward')
