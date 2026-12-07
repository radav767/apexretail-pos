"""Separately versioned adopted-source ledger; base measures never sum native codes."""
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import select,text
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.workflows.core import WorkflowService
from app.employees.permissions import has_permission
from app.financial_access import enforce_actor_branch
from app.models import Sale

router=APIRouter(tags=['Original split-credit history'])
SQL=text('''WITH original AS(SELECT * FROM sales WHERE id=:original AND company_id=:company),
tenders AS(SELECT t.* FROM sale_tenders t JOIN original o ON o.id=t.sale_id AND o.company_id=t.company_id),
legacy AS(SELECT a.* FROM sale_tender_refunds a JOIN tenders t ON t.id=a.tender_id AND t.company_id=a.company_id),
headers AS(SELECT h.* FROM split_collection_refunds h JOIN original o ON o.id=h.original_sale_id AND o.company_id=h.company_id),
allocations AS(SELECT a.* FROM split_collection_allocations a JOIN headers h ON h.refund_sale_id=a.refund_sale_id AND h.company_id=a.company_id),
receivable AS(SELECT r.* FROM credit_receivables r JOIN original o ON o.id=r.sale_id AND o.company_id=r.company_id),
collections AS(SELECT c.* FROM credit_settlements c JOIN receivable r ON r.id=c.receivable_id AND r.company_id=c.company_id),
notes AS(SELECT n.* FROM credit_refund_adjustments n JOIN receivable r ON r.id=n.receivable_id AND r.company_id=n.company_id),
refunds AS(SELECT s.* FROM sales s JOIN original o ON o.id=s.original_sale_id AND o.company_id=s.company_id),
visible AS(SELECT * FROM refunds WHERE CAST(:branch AS uuid) IS NULL OR branch_id=CAST(:branch AS uuid)),
page AS(SELECT * FROM visible ORDER BY created_at,id LIMIT :limit OFFSET :offset),
tender_use AS(SELECT t.id,COALESCE((SELECT sum(amount_base) FROM legacy WHERE tender_id=t.id AND kind='paid_refund'),0)+COALESCE((SELECT sum(amount_base) FROM allocations WHERE tender_id=t.id),0) base,
 COALESCE((SELECT sum(amount_original) FROM legacy WHERE tender_id=t.id AND kind='paid_refund'),0)+COALESCE((SELECT sum(amount_original) FROM allocations WHERE tender_id=t.id),0) native FROM tenders t WHERE t.method='cash'),
collection_use AS(SELECT c.id,COALESCE((SELECT sum(amount_base) FROM allocations WHERE collection_id=c.id),0) base,COALESCE((SELECT sum(amount_original) FROM allocations WHERE collection_id=c.id),0) native FROM collections c),
totals AS(SELECT o.total_amount,o.tax_amount,o.base_currency_code,o.receipt_number,
 COALESCE((SELECT sum(applied_base) FROM tenders WHERE method='cash'),0) original_cash_base,
 COALESCE((SELECT sum(applied_base) FROM tenders WHERE method='credit'),0) original_credit_base,
 COALESCE((SELECT sum(amount) FROM collections),0) collected_base,
 COALESCE((SELECT sum(amount) FROM collections WHERE payment_method='cash'),0) cash_collected_base,
 COALESCE((SELECT sum(amount) FROM collections WHERE payment_method<>'cash'),0) noncash_collected_base,
 COALESCE((SELECT sum(amount) FROM notes),0) debt_reduced_base,
 COALESCE((SELECT sum(base) FROM tender_use),0) original_cash_refunded_base,
 COALESCE((SELECT sum(base) FROM collection_use),0) collected_cash_refunded_base,
 COALESCE((SELECT sum(-total_amount) FROM refunds),0) refunded_base,
 COALESCE((SELECT sum(tax_amount) FROM refunds),0) refunded_tax,
 COALESCE((SELECT sum(amount_settled) FROM receivable),0) projected_collected,
 COALESCE((SELECT sum(amount_credited) FROM receivable),0) projected_credited,
 COALESCE((SELECT sum(outstanding_balance) FROM receivable),0) outstanding_base,
 COALESCE((SELECT sum(amount_base) FROM legacy),0)+COALESCE((SELECT sum(total_base) FROM headers),0) allocated_base,
 COALESCE((SELECT sum(amount_base) FROM legacy WHERE kind='debt_reduction'),0)+COALESCE((SELECT sum(debt_reduction_base) FROM headers),0) allocated_debt
 FROM original o)
SELECT totals.*,(SELECT count(*) FROM tenders) tender_count,(SELECT count(*) FROM visible) refund_count,(SELECT count(*) FROM collections) collection_count,
 (SELECT COALESCE(jsonb_agg(jsonb_build_object('source_id',t.id,'currency_code',t.currency_code,'precision',t.currency_places,'original_base',t.applied_base::text,'original_native',t.applied_original::text,'rate',t.exchange_rate_snapshot::text,'refunded_base',u.base::text,'refunded_native',u.native::text,'remaining_base',(t.applied_base-u.base)::text,'remaining_native',(t.applied_original-u.native)::text) ORDER BY t.id),'[]'::jsonb) FROM (SELECT * FROM tenders ORDER BY id LIMIT 20) t JOIN tender_use u ON u.id=t.id) original_cash_sources,
 (SELECT COALESCE(jsonb_agg(jsonb_build_object('source_id',c.id,'receipt_number',c.receipt_number,'method',c.payment_method,'currency_code',c.payment_currency_code,'precision',c.payment_places_snapshot,'original_base',c.amount::text,'original_native',c.original_amount::text,'rate',c.exchange_rate_snapshot::text,'refunded_base',u.base::text,'refunded_native',u.native::text,'remaining_base',(c.amount-u.base)::text,'remaining_native',(c.original_amount-u.native)::text) ORDER BY c.received_at,c.id),'[]'::jsonb) FROM (SELECT * FROM collections ORDER BY received_at,id LIMIT 500) c JOIN collection_use u ON u.id=c.id) collection_sources,
 (SELECT COALESCE(jsonb_agg(jsonb_build_object('id',p.id,'receipt_number',p.receipt_number,'created_at',p.created_at,'branch_id',p.branch_id,'method',p.payment_method,'total_amount',p.total_amount::text,'tax_amount',p.tax_amount::text,'request_id',h.request_id,'result_sha256',h.result_sha256,'debt_reduction_base',h.debt_reduction_base::text,'original_cash_base',h.cash_tender_base::text,'collected_cash_base',h.cash_collection_base::text) ORDER BY p.created_at,p.id),'[]'::jsonb) FROM page p LEFT JOIN headers h ON h.refund_sale_id=p.id) refunds,
 NOT EXISTS(SELECT FROM tenders t JOIN tender_use u ON u.id=t.id WHERE t.applied_base<=0 OR t.applied_original<=0 OR u.base>t.applied_base OR u.native>t.applied_original OR t.currency_places IS NULL OR t.currency_places NOT BETWEEN 0 AND 4 OR u.native<>round(t.applied_original*u.base/NULLIF(t.applied_base,0),t.currency_places))
 AND NOT EXISTS(SELECT FROM collections c JOIN collection_use u ON u.id=c.id WHERE u.base>c.amount OR u.native>c.original_amount OR u.base>0 AND (c.payment_method<>'cash' OR c.original_amount IS NULL OR c.payment_places_snapshot IS NULL OR c.payment_places_snapshot NOT BETWEEN 0 AND 4 OR u.native<>round(c.original_amount*u.base/NULLIF(c.amount,0),c.payment_places_snapshot))) source_budgets_match,
 NOT EXISTS(SELECT FROM headers h JOIN refunds r ON r.id=h.refund_sale_id WHERE encode(sha256(convert_to(h.result_json,'UTF8')),'hex')<>h.result_sha256 OR (h.result_json::jsonb->'sale'->>'total_amount')::numeric IS DISTINCT FROM r.total_amount OR h.result_json::jsonb->'sale'->'split_collection_accounting'->>'version' IS DISTINCT FROM 'split-collection-receipt-v1') header_proofs_match
FROM totals''')

async def history(db,actor,company,sale_id,limit=100,offset=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Use bounded original-source history')
    await WorkflowService(db,actor).current_context(company)
    if actor.actor_type=='employee' and not any(has_permission(actor.permissions or {},key) for key in ['sales_history_view','sales_refund']):raise HTTPException(403,'Permission denied')
    selected=(await db.execute(select(Sale.id,Sale.original_sale_id,Sale.branch_id,Sale.payment_method).where(Sale.company_id==company,Sale.id==sale_id))).mappings().one_or_none()
    if not selected:raise HTTPException(404,'Sale not found')
    enforce_actor_branch(actor,selected['branch_id'])
    if selected['payment_method'] not in {'split','split_refund','split_collection_refund'}:raise HTTPException(409,'Use an original versioned split source')
    original=selected['original_sale_id'] or selected['id']
    source=(await db.execute(select(Sale.branch_id).where(Sale.company_id==company,Sale.id==original,Sale.payment_method=='split'))).scalar_one_or_none()
    if not source:raise HTTPException(409,'Original split source evidence missing')
    enforce_actor_branch(actor,source)
    branch=actor.employee.branch_id if actor.employee and actor.role not in {'owner','administrator'} else None
    row=(await db.execute(SQL,{'company':company,'original':original,'branch':branch,'limit':limit,'offset':offset})).mappings().one_or_none()
    if not row:raise HTTPException(409,'Original split ledger unavailable')
    matches=(row['source_budgets_match'] and row['header_proofs_match'] and row['collection_count']<=500 and 2<=row['tender_count']<=20 and row['original_cash_base']+row['original_credit_base']==row['total_amount'] and row['refunded_base']==row['allocated_base'] and row['debt_reduced_base']==row['allocated_debt']==row['projected_credited'] and row['collected_base']==row['projected_collected'] and row['original_credit_base']-row['collected_base']-row['debt_reduced_base']==row['outstanding_base'])
    names=['total_amount','tax_amount','original_cash_base','original_credit_base','collected_base','cash_collected_base','noncash_collected_base','debt_reduced_base','original_cash_refunded_base','collected_cash_refunded_base','refunded_base','refunded_tax','outstanding_base']
    return {'contract_version':'split-collection-history-v1','original_sale_id':str(original),'base_currency_code':row['base_currency_code'],'receipt_number':row['receipt_number'],'original_tender_count':row['tender_count'],'original_cash_sources_complete':row['tender_count']<=20,'selected_sale_id':str(sale_id),'read_consistency':'single_statement','scope':'Original base accounting and per-source native budgets; no provider confirmation or settlement claim','provider_confirmed':False,'posting_enabled':False,'limit':limit,'offset':offset,'refund_count':row['refund_count'],'refunds':row['refunds'],'collection_count':row['collection_count'],'collection_limit':500,'collection_sources_complete':row['collection_count']<=500,'original_cash_sources':row['original_cash_sources'],'collection_sources':row['collection_sources'],'totals':{n:str(row[n]) for n in names},'net_billed_base':str(row['total_amount']-row['refunded_base']),'net_tax_base':str(row['tax_amount']+row['refunded_tax']),'net_recorded_cash_base':str(row['original_cash_base']+row['cash_collected_base']-row['original_cash_refunded_base']-row['collected_cash_refunded_base']),'ledger_matches':bool(matches),'status':'reconciled' if matches else 'provenance_review_required'}

@router.get('/history/{company_id}/{sale_id}')
async def read(company_id:UUID,sale_id:UUID,limit:int=Query(default=100,ge=1,le=100),offset:int=Query(default=0,ge=0),db=Depends(get_db),actor=Depends(get_auth_actor)):return await history(db,actor,company_id,sale_id,limit,offset)
