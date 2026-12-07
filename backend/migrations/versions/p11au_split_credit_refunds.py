"""Distinct combined split-credit cash refund proof; old AH/X guards unchanged."""
from alembic import op
import sqlalchemy as s
from sqlalchemy.dialects.postgresql import UUID
revision='p11au_split_credit_refunds'
down_revision='p11at_print_bridge_grants'
branch_labels=depends_on=None

def upgrade():
    def u(name,target=None,**kw):return s.Column(name,UUID(as_uuid=True),*([s.ForeignKey(target)] if target else []),**kw)
    op.create_table('split_collection_refunds',
        s.Column('request_id',UUID(as_uuid=True),s.ForeignKey('refund_command_receipts.request_id',deferrable=True,initially='DEFERRED'),primary_key=True),
        u('company_id','companies.id',nullable=False),u('branch_id','branches.id',nullable=False),u('original_sale_id','sales.id',nullable=False),u('refund_sale_id','sales.id',nullable=False),u('receivable_id','credit_receivables.id',nullable=False),u('credit_tender_id','sale_tenders.id',nullable=False),u('pos_session_id','pos_sessions.id',nullable=False),s.Column('employee_session_version',s.Integer,nullable=False),s.Column('source_command_hash',s.String(64),nullable=False),s.Column('request_hash',s.String(64),nullable=False),s.Column('base_currency_code',s.String(8),nullable=False),s.Column('base_places_snapshot',s.Integer,nullable=False),*[s.Column(name,s.Numeric(12,2),nullable=False) for name in ['total_base','debt_reduction_base','cash_tender_base','cash_collection_base']],s.Column('result_json',s.Text,nullable=False),s.Column('result_sha256',s.String(64),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('refund_sale_id',name='uq_split_collection_refund_sale'),
        s.CheckConstraint("source_command_hash ~ '^[a-f0-9]{64}$' AND request_hash ~ '^[a-f0-9]{64}$' AND result_sha256 ~ '^[a-f0-9]{64}$' AND octet_length(result_json) BETWEEN 1 AND 2097152 AND employee_session_version>=0",name='ck_split_collection_proof_bounds'),s.CheckConstraint('total_base>0 AND debt_reduction_base>=0 AND cash_tender_base>=0 AND cash_collection_base>=0 AND total_base=debt_reduction_base+cash_tender_base+cash_collection_base AND base_places_snapshot=2',name='ck_split_collection_base_components'),s.CheckConstraint("total_base::text NOT IN ('NaN','Infinity','-Infinity') AND debt_reduction_base::text NOT IN ('NaN','Infinity','-Infinity') AND cash_tender_base::text NOT IN ('NaN','Infinity','-Infinity') AND cash_collection_base::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_split_collection_finite'))
    for name in ['company_id','original_sale_id','receivable_id']:op.create_index('ix_split_collection_refunds_'+name,'split_collection_refunds',[name])
    op.create_table('split_collection_allocations',u('id',primary_key=True),u('company_id','companies.id',nullable=False),s.Column('refund_sale_id',UUID(as_uuid=True),s.ForeignKey('split_collection_refunds.refund_sale_id',deferrable=True,initially='DEFERRED'),nullable=False),s.Column('source_kind',s.String(12),nullable=False),u('tender_id','sale_tenders.id'),u('collection_id','credit_settlements.id'),u('receivable_id','credit_receivables.id',nullable=False),s.Column('source_command_hash',s.String(64),nullable=False),s.Column('payment_currency_code',s.String(8),nullable=False),s.Column('payment_places_snapshot',s.Integer,nullable=False),u('exchange_rate_id','currency_exchange_rates.id'),s.Column('exchange_rate_snapshot',s.Numeric(20,10),nullable=False),s.Column('amount_base',s.Numeric(12,2),nullable=False),s.Column('amount_original',s.Numeric(18,4),nullable=False),s.Column('allocation_variance_base',s.Numeric(12,2),nullable=False),s.Column('created_at',s.DateTime(timezone=True),nullable=False,server_default=s.func.now()),s.UniqueConstraint('refund_sale_id','tender_id',name='uq_split_collection_original_tender'),s.UniqueConstraint('refund_sale_id','collection_id',name='uq_split_collection_original_collection'),s.CheckConstraint("(source_kind='tender' AND tender_id IS NOT NULL AND collection_id IS NULL) OR (source_kind='collection' AND collection_id IS NOT NULL AND tender_id IS NULL)",name='ck_split_collection_exclusive_source'),s.CheckConstraint("amount_base>0 AND amount_original>0 AND payment_places_snapshot BETWEEN 0 AND 4 AND exchange_rate_snapshot>0 AND amount_original=round(amount_original,payment_places_snapshot) AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND exchange_rate_snapshot::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_split_collection_positive_native'))
    for name in ['company_id','refund_sale_id','tender_id','collection_id']:op.create_index('ix_split_collection_allocations_'+name,'split_collection_allocations',[name])
    for table in ['split_collection_refunds','split_collection_allocations']:op.execute(f'CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_tip_mutation()')
    op.execute(VALIDATE)
    for table in ['split_collection_refunds','split_collection_allocations','credit_refund_adjustments']:
        op.execute(f'CREATE CONSTRAINT TRIGGER split_collection_budget AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_split_collection_refund()')
    op.execute("CREATE CONSTRAINT TRIGGER split_collection_sale_bound AFTER INSERT ON sales DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.payment_method='split_collection_refund') EXECUTE FUNCTION validate_split_collection_refund()")
    op.execute(ADOPTION)
    op.execute('CREATE CONSTRAINT TRIGGER split_collection_adoption AFTER INSERT ON sales DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN(NEW.original_sale_id IS NOT NULL) EXECUTE FUNCTION preserve_split_collection_adoption()')
    op.execute("DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='apex_user') THEN GRANT SELECT,INSERT ON split_collection_refunds,split_collection_allocations TO apex_user; END IF; END $$")

VALIDATE=r'''CREATE FUNCTION validate_split_collection_refund() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE target uuid; h record; refund record; original record; req record; proof record; recv record; credit record; sh record; ps record; employee record; device record; allocation record; src record; used_base numeric; used_native numeric; native_total numeric; debt_total numeric; old_total numeric; new_total numeric; collection_total numeric; body jsonb; piece jsonb; expected_rows jsonb; expected_legs jsonb;
BEGIN
  IF TG_TABLE_NAME='sales' THEN target:=NEW.id; ELSE target:=NEW.refund_sale_id; END IF;
  SELECT * INTO refund FROM sales WHERE id=target;
  IF TG_TABLE_NAME='credit_refund_adjustments' AND refund.payment_method IS DISTINCT FROM 'split_collection_refund' THEN RETURN NULL; END IF;
  SELECT * INTO h FROM split_collection_refunds WHERE refund_sale_id=target;
  IF h.refund_sale_id IS NULL OR refund.id IS NULL THEN RAISE EXCEPTION 'Combined refund requires its own immutable proof'; END IF;
  SELECT * INTO original FROM sales WHERE id=h.original_sale_id FOR UPDATE;
  SELECT * INTO sh FROM cashier_shifts WHERE id=refund.shift_id FOR UPDATE;
  SELECT * INTO recv FROM credit_receivables WHERE id=h.receivable_id FOR UPDATE;
  SELECT * INTO credit FROM sale_tenders WHERE id=h.credit_tender_id;
  SELECT * INTO req FROM refund_command_receipts WHERE request_id=h.request_id;
  SELECT * INTO proof FROM sale_command_receipts WHERE sale_id=original.id;
  SELECT * INTO ps FROM pos_sessions WHERE id=h.pos_session_id;
  SELECT * INTO employee FROM employees WHERE id=req.actor_id;
  SELECT * INTO device FROM devices WHERE id=req.device_id;
  IF original.id IS NULL OR original.original_sale_id IS NOT NULL OR original.payment_method IS DISTINCT FROM 'split'
    OR ROW(original.company_id,original.branch_id,original.base_currency_code) IS DISTINCT FROM ROW(h.company_id,h.branch_id,h.base_currency_code)
    OR ROW(refund.company_id,refund.branch_id,refund.original_sale_id,refund.payment_method,refund.refund_method,refund.total_amount)
       IS DISTINCT FROM ROW(h.company_id,h.branch_id,original.id,'split_collection_refund'::varchar,'split_collection_refund'::varchar,-h.total_base)
    OR original.total_amount<=0 OR h.base_places_snapshot<>2 OR refund.base_currency_code IS DISTINCT FROM h.base_currency_code OR refund.payment_currency_code IS NOT NULL OR refund.payment_amount_original IS NOT NULL OR refund.exchange_rate_id IS NOT NULL OR refund.exchange_rate_snapshot IS NOT NULL OR refund.tendered_amount_original IS NOT NULL OR refund.change_amount_original IS NOT NULL OR refund.amount_received<>0 OR refund.change_due<>0 OR proof.sale_id IS NULL OR proof.branch_id<>h.branch_id
    OR proof.payload_hash IS DISTINCT FROM h.source_command_hash OR original.client_sale_id IS DISTINCT FROM proof.client_sale_id
    OR ROW(req.company_id,req.branch_id,req.sale_id,req.payload_hash,req.actor_type) IS DISTINCT FROM ROW(h.company_id,h.branch_id,refund.id,h.request_hash,'employee'::varchar)
    OR recv.id IS NULL OR ROW(recv.company_id,recv.sale_id,recv.currency_code,recv.original_amount) IS DISTINCT FROM ROW(h.company_id,original.id,h.base_currency_code,credit.applied_base)
    OR credit.id IS NULL OR ROW(credit.company_id,credit.sale_id,credit.method,credit.currency_code,credit.currency_places,credit.exchange_rate_snapshot) IS DISTINCT FROM ROW(h.company_id,original.id,'credit'::varchar,h.base_currency_code,2,1::numeric)
    OR credit.applied_original<>credit.applied_base OR credit.exchange_rate_id IS NOT NULL
    OR (SELECT count(*) FROM sale_tenders WHERE sale_id=original.id) NOT BETWEEN 2 AND 20
    OR (SELECT count(*) FROM sale_tenders WHERE sale_id=original.id AND method='credit')<>1
    OR EXISTS(SELECT FROM sale_tenders WHERE sale_id=original.id AND method NOT IN ('cash','credit'))
    OR (SELECT sum(applied_base) FROM sale_tenders WHERE sale_id=original.id) IS DISTINCT FROM original.total_amount
  THEN RAISE EXCEPTION 'Combined refund original sale/tenders/receivable/request ownership differs'; END IF;
  IF sh.id IS NULL OR sh.base_currency_code_snapshot IS DISTINCT FROM h.base_currency_code OR sh.status<>'open' OR sh.closed_at IS NOT NULL OR sh.company_id<>h.company_id OR sh.branch_id<>h.branch_id
    OR sh.device_id IS DISTINCT FROM req.device_id OR sh.employee_id IS DISTINCT FROM req.actor_id OR refund.employee_id IS DISTINCT FROM req.actor_id OR refund.device_id IS DISTINCT FROM req.device_id
    OR ps.id IS NULL OR ps.revoked_at IS NOT NULL OR ps.expires_at<=clock_timestamp() OR ps.employee_id IS DISTINCT FROM req.actor_id OR ps.device_id IS DISTINCT FROM req.device_id OR ps.company_id<>h.company_id OR ps.branch_id<>h.branch_id
    OR employee.id IS NULL OR NOT employee.active OR employee.deleted OR ps.session_version IS DISTINCT FROM employee.session_version OR h.employee_session_version IS DISTINCT FROM employee.session_version
    OR device.id IS NULL OR NOT device.active OR device.deleted OR device.removed_at IS NOT NULL OR device.deactivated_at IS NOT NULL OR device.assignment_revision IS DISTINCT FROM req.assignment_revision
    OR device.branch_id<>h.branch_id OR employee.branch_id<>h.branch_id OR device.shop_id IS DISTINCT FROM ps.shop_id OR employee.shop_id IS DISTINCT FROM ps.shop_id
  THEN RAISE EXCEPTION 'Combined refund requires its current cashier/register/open-shift proof'; END IF;
  IF EXISTS(SELECT FROM workflow_records WHERE company_id=h.company_id AND kind='dispatch' AND state<>'cancelled' AND payload->'source'->>'source_kind'='sale' AND payload->'source'->>'source_id'=original.id::text) THEN RAISE EXCEPTION 'Original dispatch allocation requires fulfillment review'; END IF;
  IF EXISTS(SELECT FROM credit_collection_refunds WHERE receivable_id=recv.id) THEN RAISE EXCEPTION 'Split source cannot inherit a pure-credit payout journal'; END IF;
  SELECT COALESCE(sum(amount),0) INTO debt_total FROM credit_refund_adjustments WHERE receivable_id=recv.id;
  SELECT COALESCE(sum(amount),0) INTO collection_total FROM credit_settlements WHERE receivable_id=recv.id;
  IF debt_total<>recv.amount_credited OR collection_total<>recv.amount_settled OR recv.original_amount-collection_total-debt_total<>recv.outstanding_balance OR recv.outstanding_balance<0
    OR COALESCE((SELECT sum(amount) FROM credit_refund_adjustments WHERE refund_sale_id=target),0)<>h.debt_reduction_base
    OR EXISTS(SELECT FROM credit_refund_adjustments WHERE refund_sale_id=target AND (company_id<>h.company_id OR receivable_id<>recv.id))
    OR COALESCE((SELECT sum(amount_base) FROM split_collection_allocations WHERE refund_sale_id=target AND source_kind='tender'),0)<>h.cash_tender_base
    OR COALESCE((SELECT sum(amount_base) FROM split_collection_allocations WHERE refund_sale_id=target AND source_kind='collection'),0)<>h.cash_collection_base
    OR debt_total<>COALESCE((SELECT sum(a.amount_base) FROM sale_tender_refunds a JOIN sale_tenders t ON t.id=a.tender_id WHERE t.sale_id=original.id AND a.kind='debt_reduction'),0)+COALESCE((SELECT sum(debt_reduction_base) FROM split_collection_refunds WHERE original_sale_id=original.id),0)
  THEN RAISE EXCEPTION 'Combined refund debt/collection/component ownership differs'; END IF;
  SELECT COALESCE(sum(-total_amount),0) INTO old_total FROM sales WHERE original_sale_id=original.id;
  SELECT COALESCE(sum(a.amount_base),0) INTO used_base FROM sale_tender_refunds a JOIN sale_tenders t ON t.id=a.tender_id WHERE t.sale_id=original.id;
  SELECT COALESCE(sum(total_base),0) INTO new_total FROM split_collection_refunds WHERE original_sale_id=original.id;
  IF old_total<>used_base+new_total OR old_total>original.total_amount OR debt_total+COALESCE((SELECT sum(cash_collection_base) FROM split_collection_refunds WHERE original_sale_id=original.id),0)>credit.applied_base
    OR recv.outstanding_balance>0 AND (EXISTS(SELECT FROM sale_tender_refunds a JOIN sale_tenders t ON t.id=a.tender_id WHERE t.sale_id=original.id AND a.kind='paid_refund') OR EXISTS(SELECT FROM split_collection_refunds WHERE original_sale_id=original.id AND cash_tender_base+cash_collection_base>0))
  THEN RAISE EXCEPTION 'Combined refund original item/base/debt-first budgets differ'; END IF;
  IF NOT EXISTS(SELECT FROM sale_items WHERE sale_id=target)
    OR EXISTS(SELECT FROM sale_items i LEFT JOIN sale_items o ON o.id=i.original_sale_item_id WHERE i.sale_id=target AND (o.id IS NULL OR o.sale_id<>original.id OR i.quantity<=0 OR i.line_total>0 OR i.tax_amount IS NULL OR i.tax_amount>0 OR i.line_cost>0 OR ROW(i.product_id,i.variant_id,i.selling_unit,i.unit_price,i.unit_cost) IS DISTINCT FROM ROW(o.product_id,o.variant_id,o.selling_unit,o.unit_price,o.unit_cost)))
    OR COALESCE((SELECT sum(line_total)+CASE WHEN original.tax_inclusive THEN 0 ELSE sum(tax_amount) END FROM sale_items WHERE sale_id=target),0)<>refund.total_amount
    OR COALESCE((SELECT sum(tax_amount) FROM sale_items WHERE sale_id=target),0)<>refund.tax_amount
    OR EXISTS(SELECT FROM sale_items o JOIN sale_items i ON i.original_sale_item_id=o.id JOIN sales r ON r.id=i.sale_id WHERE o.sale_id=original.id AND r.original_sale_id=original.id GROUP BY o.id HAVING sum(i.quantity)>o.quantity OR sum(-i.line_total)<>round(o.line_total*sum(i.quantity)/o.quantity,2) OR o.tax_amount IS NULL OR sum(-i.tax_amount)<>round(o.tax_amount*sum(i.quantity)/o.quantity,2) OR sum(-i.line_cost)<>round(o.line_cost*sum(i.quantity)/o.quantity,2))
  THEN RAISE EXCEPTION 'Original combined refund item/tax/cost quantity budget differs'; END IF;
  FOR allocation IN SELECT * FROM split_collection_allocations WHERE refund_sale_id=target ORDER BY source_kind,COALESCE(tender_id,collection_id) LOOP
    IF allocation.company_id<>h.company_id OR allocation.receivable_id<>recv.id THEN RAISE EXCEPTION 'Combined payout tenant/receivable differs'; END IF;
    IF allocation.source_kind='tender' THEN
      SELECT t.id,t.applied_base AS base,t.applied_original AS native,t.currency_code AS code,t.currency_places AS places,t.exchange_rate_id AS rate_id,t.exchange_rate_snapshot AS rate,h.source_command_hash AS command_hash INTO src FROM sale_tenders t WHERE t.id=allocation.tender_id AND t.company_id=h.company_id AND t.sale_id=original.id AND t.method='cash';
      SELECT COALESCE(sum(amount_base),0),COALESCE(sum(amount_original),0) INTO used_base,used_native FROM sale_tender_refunds WHERE tender_id=allocation.tender_id AND kind='paid_refund';
      SELECT used_base+COALESCE(sum(amount_base),0),used_native+COALESCE(sum(amount_original),0) INTO used_base,used_native FROM split_collection_allocations WHERE tender_id=allocation.tender_id;
    ELSE
      SELECT c.id,c.amount AS base,c.original_amount AS native,c.payment_currency_code AS code,c.payment_places_snapshot AS places,c.exchange_rate_id AS rate_id,c.exchange_rate_snapshot AS rate,c.command_hash INTO src FROM credit_settlements c WHERE c.id=allocation.collection_id AND c.company_id=h.company_id AND c.receivable_id=recv.id AND c.payment_method='cash' AND c.base_currency_code=h.base_currency_code AND c.base_places_snapshot=2;
      IF src.id IS NOT NULL AND (NOT EXISTS(SELECT FROM credit_settlements WHERE id=src.id AND original_amount=tendered_amount_original-change_amount_original) OR (src.base<>round(src.native/src.rate,2) AND src.native<>round(src.base*src.rate,src.places))) THEN RAISE EXCEPTION 'Original cash collection rounding/change proof differs'; END IF;
      SELECT COALESCE(sum(amount_base),0),COALESCE(sum(amount_original),0) INTO used_base,used_native FROM split_collection_allocations WHERE collection_id=allocation.collection_id;
    END IF;
    IF src.id IS NULL OR src.base<=0 OR src.native IS NULL OR src.native<=0 OR src.places IS NULL OR src.places NOT BETWEEN 0 AND 4 OR src.native<>round(src.native,src.places) OR src.rate IS NULL OR src.rate<=0 OR src.base::text IN ('NaN','Infinity','-Infinity') OR src.native::text IN ('NaN','Infinity','-Infinity') OR src.rate::text IN ('NaN','Infinity','-Infinity') OR src.command_hash IS NULL OR src.command_hash !~ '^[a-f0-9]{64}$'
      OR ROW(allocation.payment_currency_code,allocation.payment_places_snapshot,allocation.exchange_rate_id,allocation.exchange_rate_snapshot,allocation.source_command_hash) IS DISTINCT FROM ROW(src.code,src.places,src.rate_id,src.rate,src.command_hash)
      OR used_base>src.base OR used_native>src.native OR used_native<>round(src.native*used_base/src.base,src.places)
      OR allocation.allocation_variance_base<>allocation.amount_base-round(allocation.amount_original/src.rate,2)
      OR NOT EXISTS(SELECT FROM cashier_shift_currency_snapshots WHERE shift_id=sh.id AND currency_code=allocation.payment_currency_code AND decimal_places_snapshot=allocation.payment_places_snapshot AND cash_accepted_snapshot)
    THEN RAISE EXCEPTION 'Original combined payout source/native/target-shift budget differs'; END IF;
  END LOOP;
  body:=h.result_json::jsonb;
  IF body->'release_enabled' IS DISTINCT FROM 'false'::jsonb OR body->'accounting'->>'contract_version' IS DISTINCT FROM 'split-collection-refund-plan-v1'
    OR body->'accounting'->'review_only' IS DISTINCT FROM 'false'::jsonb OR body->'accounting'->'posting_enabled' IS DISTINCT FROM 'false'::jsonb
    OR body->'accounting'->>'base_currency_code' IS DISTINCT FROM h.base_currency_code OR (body->'accounting'->>'base_places_snapshot')::int IS DISTINCT FROM h.base_places_snapshot
    OR EXISTS(SELECT FROM unnest(ARRAY['id','company_id','original_sale_id','client_sale_id','shop_id','branch_id','employee_id','customer_id','shift_id','device_id','base_currency_code','payment_currency_code','exchange_rate_id','receipt_number','payment_method','refund_method','refund_reason','status','customer_name_snapshot','customer_code_snapshot','price_level_name_snapshot','cashier_name','shop_name_snapshot','branch_name_snapshot','pos_name_snapshot','pos_number_snapshot','receipt_footer_snapshot','tax_name']) AS k(field)
       WHERE body->'sale'->>k.field IS DISTINCT FROM to_jsonb(refund)->>k.field)
    OR EXISTS(SELECT FROM unnest(ARRAY['subtotal_amount','tax_rate','tax_amount','total_amount','discount_amount','sale_discount_amount','amount_received','change_due','payment_amount_original','tendered_amount_original','change_amount_original','exchange_rate_snapshot']) AS k(field)
       WHERE (body->'sale'->>k.field)::numeric IS DISTINCT FROM (to_jsonb(refund)->>k.field)::numeric)
    OR body->'sale'->'tax_inclusive' IS DISTINCT FROM to_jsonb(refund)->'tax_inclusive'
    OR body->'sale'->'shop_address_snapshot' IS DISTINCT FROM to_jsonb(refund)->'shop_address_snapshot'
    OR (body->'sale'->>'created_at')::timestamptz IS DISTINCT FROM refund.created_at
    OR (body->'sale'->>'client_created_at')::timestamptz IS DISTINCT FROM refund.client_created_at
    OR jsonb_array_length(body->'sale'->'items') IS DISTINCT FROM (SELECT count(*)::int FROM sale_items WHERE sale_id=target)
    OR jsonb_array_length(body->'sale'->'items') IS DISTINCT FROM (SELECT count(DISTINCT j->>'id')::int FROM jsonb_array_elements(body->'sale'->'items') j)
    OR EXISTS(SELECT FROM jsonb_array_elements(body->'sale'->'items') j LEFT JOIN sale_items i ON i.sale_id=target AND i.id::text=j->>'id' WHERE i.id IS NULL
       OR EXISTS(SELECT FROM unnest(ARRAY['id','product_id','variant_id','variant_name_snapshot','original_sale_item_id','product_name','selling_unit','price_level_name_snapshot']) AS k(field) WHERE j->>k.field IS DISTINCT FROM to_jsonb(i)->>k.field)
       OR EXISTS(SELECT FROM unnest(ARRAY['quantity','unit_price','line_total','line_discount_amount','tax_rate_snapshot','tax_amount']) AS k(field) WHERE (j->>k.field)::numeric IS DISTINCT FROM (to_jsonb(i)->>k.field)::numeric)
       OR j->'tax_exempt_snapshot' IS DISTINCT FROM to_jsonb(i)->'tax_exempt_snapshot'
       OR (j->>'refunded_quantity')::numeric IS DISTINCT FROM 0::numeric OR (j->>'refundable_quantity')::numeric IS DISTINCT FROM 0::numeric)
  THEN RAISE EXCEPTION 'Combined saved receipt differs from original committed refund evidence'; END IF;
  IF encode(sha256(convert_to(h.result_json,'UTF8')),'hex')<>h.result_sha256 OR body->>'contract_version' IS DISTINCT FROM 'split-collection-refund-v1' OR body->>'request_id' IS DISTINCT FROM h.request_id::text OR body->'sale'->>'id' IS DISTINCT FROM target::text OR body->'provider_invoked' IS DISTINCT FROM 'false'::jsonb OR body->'accounting'->'provider_invoked' IS DISTINCT FROM 'false'::jsonb OR body->'accounting'->'recorded_cash_accounting' IS DISTINCT FROM 'true'::jsonb
    OR (body->'accounting'->>'requested_base')::numeric IS DISTINCT FROM h.total_base OR (body->'accounting'->>'debt_reduction_base')::numeric IS DISTINCT FROM h.debt_reduction_base
    OR (body->'accounting'->>'original_cash_base')::numeric IS DISTINCT FROM h.cash_tender_base OR (body->'accounting'->>'collected_cash_base')::numeric IS DISTINCT FROM h.cash_collection_base
    OR jsonb_array_length(body->'accounting'->'allocations') IS DISTINCT FROM (SELECT count(*)::int FROM split_collection_allocations WHERE refund_sale_id=target)
    OR jsonb_array_length(body->'accounting'->'allocations') IS DISTINCT FROM (SELECT count(DISTINCT ROW(j->>'source_kind',j->>'source_id'))::int FROM jsonb_array_elements(body->'accounting'->'allocations') j)
    OR EXISTS(SELECT FROM jsonb_array_elements(body->'accounting'->'allocations') j LEFT JOIN split_collection_allocations a ON a.refund_sale_id=target AND a.source_kind=j->>'source_kind' AND COALESCE(a.tender_id,a.collection_id)::text=j->>'source_id' WHERE a.id IS NULL OR j->'provider_confirmed' IS DISTINCT FROM 'false'::jsonb OR ROW(j->>'source_command_hash',j->>'payment_currency_code',(j->>'payment_places_snapshot')::int,j->>'exchange_rate_id',(j->>'exchange_rate_snapshot')::numeric,(j->>'amount_base')::numeric,(j->>'amount_original')::numeric,(j->>'allocation_variance_base')::numeric) IS DISTINCT FROM ROW(a.source_command_hash,a.payment_currency_code,a.payment_places_snapshot,a.exchange_rate_id::text,a.exchange_rate_snapshot,a.amount_base,a.amount_original,a.allocation_variance_base))
  THEN RAISE EXCEPTION 'Combined original response proof differs'; END IF;
  expected_rows:=jsonb_build_array(jsonb_build_array('Payment','SPLIT CREDIT REFUND'),jsonb_build_array('Scope','Recorded accounting only'),jsonb_build_array('Debt reduction',h.debt_reduction_base::text||' '||h.base_currency_code),jsonb_build_array('Original cash reversal',h.cash_tender_base::text||' '||h.base_currency_code),jsonb_build_array('Collected-credit cash reversal',h.cash_collection_base::text||' '||h.base_currency_code));
  expected_legs:='[]'::jsonb;
  FOR piece IN SELECT value FROM jsonb_array_elements(body->'accounting'->'allocations') LOOP
    expected_rows:=expected_rows||jsonb_build_array(jsonb_build_array(CASE WHEN piece->>'source_kind'='tender' THEN 'Original cash tender' ELSE 'Original cash collection' END,to_char((piece->>'amount_original')::numeric,'FM999999999999990'||CASE WHEN (piece->>'payment_places_snapshot')::int=0 THEN '' ELSE '.'||repeat('0',(piece->>'payment_places_snapshot')::int) END)||' '||(piece->>'payment_currency_code')),jsonb_build_array('Base reversal',to_char((piece->>'amount_base')::numeric,'FM9999999990.00')||' '||h.base_currency_code),jsonb_build_array('Original source',piece->>'source_id'));
    IF piece->>'payment_currency_code'<>h.base_currency_code THEN expected_rows:=expected_rows||jsonb_build_array(jsonb_build_array('Rate 1 '||h.base_currency_code,(piece->>'exchange_rate_snapshot')||' '||(piece->>'payment_currency_code'))); END IF;
    expected_legs:=expected_legs||jsonb_build_array(jsonb_build_object('source_kind',piece->>'source_kind','source_id',piece->>'source_id','currency_code',piece->>'payment_currency_code','currency_places',(piece->>'payment_places_snapshot')::int,'amount_base',piece->>'amount_base','amount_original',piece->>'amount_original','rate',piece->>'exchange_rate_snapshot'));
  END LOOP;
  IF body->'sale'->'split_collection_accounting' IS DISTINCT FROM jsonb_build_object('version','split-collection-receipt-v1','scope','recorded accounting only','provider_confirmed',false,'original_sale_id',h.original_sale_id::text,'base_code',h.base_currency_code,'debt_reduction_base',h.debt_reduction_base::text,'original_cash_refund_base',h.cash_tender_base::text,'collected_cash_refund_base',h.cash_collection_base::text,'legs',expected_legs,'rows',expected_rows)
  THEN RAISE EXCEPTION 'Combined receipt disclosure differs from immutable original source allocations'; END IF;
  RETURN NULL;
END $$'''

ADOPTION=r'''CREATE FUNCTION preserve_split_collection_adoption() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
  IF NEW.payment_method='split_collection_refund' THEN RETURN NULL; END IF;
  PERFORM 1 FROM sales WHERE id=NEW.original_sale_id FOR UPDATE;
  IF EXISTS(SELECT FROM split_collection_refunds WHERE original_sale_id=NEW.original_sale_id) THEN RAISE EXCEPTION 'Original split source adopted combined refunds; recover old committed commands before reviewed new input'; END IF;
  RETURN NULL;
END $$'''

def downgrade():raise RuntimeError('Original sales, debt/native refunds, immutable proofs and every revocation require compatible forward recovery; destructive downgrade refused')
