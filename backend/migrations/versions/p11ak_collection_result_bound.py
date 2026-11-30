"""Bind new response disclosure to immutable original sale and collection journals."""
from alembic import op
revision='p11ak_collection_result_bound'
down_revision='p11aj_collection_result'
branch_labels=depends_on=None

def upgrade():
    op.execute("""CREATE FUNCTION bind_collection_result_finance() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE s record; body jsonb; a jsonb; debt numeric; cash numeric; entries jsonb;
      BEGIN
        SELECT * INTO s FROM sales WHERE id=NEW.sale_id AND company_id=NEW.company_id;
        body=NEW.result_json::jsonb; a=body->'sale'->'collection_accounting'; entries=a->'legs';
        SELECT COALESCE(sum(amount),0) INTO debt FROM credit_refund_adjustments WHERE refund_sale_id=s.id AND company_id=s.company_id;
        SELECT COALESCE(sum(amount_base),0) INTO cash FROM credit_collection_refunds WHERE refund_sale_id=s.id AND company_id=s.company_id;
        IF (body->'sale'->>'total_amount')::numeric IS DISTINCT FROM s.total_amount
          OR (body->'sale'->>'subtotal_amount')::numeric IS DISTINCT FROM s.subtotal_amount
          OR (body->'sale'->>'tax_amount')::numeric IS DISTINCT FROM s.tax_amount
          OR body->'sale'->>'base_currency_code' IS DISTINCT FROM s.base_currency_code
          OR body->'sale'->>'original_sale_id' IS DISTINCT FROM s.original_sale_id::text
          OR body->'sale'->>'client_sale_id' IS DISTINCT FROM NEW.request_id::text
          OR body->'sale'->>'payment_method' IS DISTINCT FROM 'collection_refund'
          OR body->'provider_invoked' IS DISTINCT FROM 'false'::jsonb
          OR a->>'version' IS DISTINCT FROM 'collection-receipt-v1'
          OR a->>'scope' IS DISTINCT FROM 'recorded accounting only'
          OR a->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb
          OR a->>'base_code' IS DISTINCT FROM s.base_currency_code
          OR a->>'original_sale_id' IS DISTINCT FROM s.original_sale_id::text
          OR (a->>'debt_reduction_base')::numeric IS DISTINCT FROM debt
          OR (a->>'cash_refund_base')::numeric IS DISTINCT FROM cash
          OR jsonb_typeof(entries) IS DISTINCT FROM 'array'
        THEN RAISE EXCEPTION 'Original response financial disclosure differs'; END IF;
        IF jsonb_array_length(entries)<>(SELECT count(*) FROM credit_collection_refunds WHERE refund_sale_id=s.id AND company_id=s.company_id)
          OR (SELECT count(DISTINCT value->>'collection_id') FROM jsonb_array_elements(entries))<>jsonb_array_length(entries)
          OR EXISTS(SELECT FROM jsonb_array_elements(entries) e WHERE NOT EXISTS(
            SELECT FROM credit_collection_refunds j WHERE j.refund_sale_id=s.id AND j.company_id=s.company_id
              AND j.collection_id::text=e->>'collection_id' AND j.payment_currency_code=e->>'currency_code'
              AND j.payment_places_snapshot=(e->>'currency_places')::int AND j.amount_base=(e->>'amount_base')::numeric
              AND j.amount_original=(e->>'amount_original')::numeric AND j.exchange_rate_snapshot=(e->>'rate')::numeric))
        THEN RAISE EXCEPTION 'Original response collection allocation differs'; END IF;
        RETURN NEW;
      END $$""")
    op.execute('CREATE TRIGGER collection_result_finance_bound BEFORE INSERT ON collection_refund_results FOR EACH ROW EXECUTE FUNCTION bind_collection_result_finance()')

def downgrade():
    raise RuntimeError('Retain response/journal binding and every revocation; use forward recovery')
