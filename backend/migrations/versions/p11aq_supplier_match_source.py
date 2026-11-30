"""Bind new slice stock/name/unit provenance without changing any historical guard."""
from alembic import op
revision='p11aq_supplier_match_source'
down_revision='p11ap_partial_supplier_invoices'
branch_labels=depends_on=None

def upgrade():
    op.execute("""CREATE FUNCTION bind_supplier_match_stock_source() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE e record; q record; movement record; po record; received jsonb; ordered jsonb;p jsonb;
      BEGIN
        p=NEW.payload;SELECT * INTO e FROM supplier_invoices_v2 WHERE id=NEW.invoice_id;
        SELECT * INTO q FROM workflow_commands WHERE request_id=NEW.receipt_id;SELECT * INTO po FROM workflow_records WHERE id=e.po_id;
        SELECT r INTO received FROM jsonb_array_elements(q.result->'lines') r WHERE r->>'line_id'=NEW.line_id::text;
        SELECT r INTO ordered FROM jsonb_array_elements(po.payload->'lines') r WHERE r->>'line_id'=NEW.line_id::text;
        SELECT * INTO movement FROM inventory_movements WHERE id=(received->>'movement_id')::uuid;
        IF movement.id IS NULL OR movement.company_id IS DISTINCT FROM e.company_id OR movement.branch_id IS DISTINCT FROM e.branch_id OR movement.movement_type IS DISTINCT FROM 'grn'
          OR movement.product_id::text IS DISTINCT FROM received->>'product_id' OR movement.variant_id::text IS DISTINCT FROM received->>'variant_id' OR movement.quantity IS DISTINCT FROM (received->>'base_quantity')::numeric
          OR p->>'movement_id' IS DISTINCT FROM movement.id::text OR (p->>'movement_unit_cost')::numeric IS DISTINCT FROM movement.unit_cost OR p->>'source_receipt_name' IS DISTINCT FROM movement.product_name
          OR p->>'source_order_name' IS DISTINCT FROM ordered->>'name' OR p->>'unit' IS DISTINCT FROM ordered->>'unit' OR p->>'base_unit' IS DISTINCT FROM ordered->>'base_unit' OR (p->>'conversion')::numeric IS DISTINCT FROM (ordered->>'conversion')::numeric
          OR p->>'variant_id' IS DISTINCT FROM received->>'variant_id' OR p->>'batch_id' IS DISTINCT FROM received->>'batch_id'
        THEN RAISE EXCEPTION 'Original slice stock/name/unit source evidence differs'; END IF;
        RETURN NEW;
      END $$""")
    op.execute('CREATE TRIGGER supplier_match_stock_source BEFORE INSERT ON supplier_invoice_matches FOR EACH ROW EXECUTE FUNCTION bind_supplier_match_stock_source()')

def downgrade():raise RuntimeError('Preserve original stock/name/unit matching evidence and every revocation; recover forward')
