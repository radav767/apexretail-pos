"""Atomic adapter for the separately approved C10/C11 contract; test-only/closed."""
import hashlib,json
from datetime import datetime,timezone
from decimal import Decimal
from uuid import UUID,uuid5,NAMESPACE_URL
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select,func
from sqlalchemy.exc import IntegrityError,DBAPIError
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.core.config import get_settings
from app.models import Sale,SaleTender,SaleTenderRefund,SaleCommandReceipt,CreditSettlement,CreditRefundAdjustment,CreditCollectionRefund
from app.models.split_collection_refund import SplitCollectionRefund,SplitCollectionAllocation
from app.accounting.split_collection_refunds import split_collection_refund_plan
from app.workflows.core import WorkflowService
from app.printing.service import permit
from app.financial_access import enforce_actor_branch
from app.subscriptions.write_policy import require_new_write
from app.shifts.split_accounting import require_cash_snapshots
from .repository import SalesRepository
from .collection_refunds import authority
from .schema import SaleReceiptOut
from .split_collection_schema import SplitCollectionCreate,SplitCollectionReview

router=APIRouter(prefix='/sales/v4/split-credit-refunds',tags=['Original split collected-credit cash refunds'])

def require_mode():
    s=get_settings()
    if s.app_env!='test' or getattr(s,'split_collection_refund_mode','disabled')!='test':raise HTTPException(503,'Combined split-credit refund posting is unavailable pending release qualification')

async def adopted(db,company,sale):
    return (await db.execute(select(SplitCollectionRefund.request_id).where(SplitCollectionRefund.company_id==company,SplitCollectionRefund.original_sale_id==sale).limit(1))).first() is not None

async def reject_new_legacy(db,company,sale):
    """Call only under original Sale mutex AFTER exact original replay lookup."""
    if await adopted(db,company,sale):raise HTTPException(409,'Original split source adopted combined refund accounting; recover retained original commands before reviewed new input')

def shift_sources(plan):
    result={}
    for row in plan['allocations']:
        code,places=row['payment_currency_code'],row['payment_places_snapshot']
        if code in result and result[code]!=places:raise HTTPException(409,'Original sources use conflicting saved precisions for the same currency; retain for authorized review')
        result[code]=places
    return result

def comparable(values):
    return {(r['source_kind'],str(r['source_id'])):(r['source_command_hash'],r['payment_currency_code'],r['payment_places_snapshot'],str(r['exchange_rate_id']) if r['exchange_rate_id'] else None,*[Decimal(r[k]) for k in ['exchange_rate_snapshot','amount_base','amount_original']]) for r in values}

async def plan(db,repo,data,original,total,shift):
    if original.payment_method!='split' or original.original_sale_id or original.branch_id!=data.branch_id or not original.base_currency_code:raise HTTPException(409,'Use the original cash/credit split sale and branch')
    if not shift or shift.id!=data.shift_id or shift.device_id!=data.device_id or shift.base_currency_code_snapshot!=original.base_currency_code:raise HTTPException(409,'Current matching open cashier shift required')
    proof=(await db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.company_id==data.company_id,SaleCommandReceipt.sale_id==original.id))).scalar_one_or_none()
    if not proof or proof.branch_id!=data.branch_id or proof.client_sale_id!=original.client_sale_id:raise HTTPException(409,'Original split transaction proof requires review')
    recv=await repo.credit_receivable_for_update(data.company_id,original.id)
    if not recv:raise HTTPException(409,'Original split credit receivable is missing')
    tenders=(await db.execute(select(SaleTender).where(SaleTender.company_id==data.company_id,SaleTender.sale_id==original.id).order_by(SaleTender.id).limit(21))).scalars().all()
    collections=(await db.execute(select(CreditSettlement).where(CreditSettlement.company_id==data.company_id,CreditSettlement.receivable_id==recv.id).order_by(CreditSettlement.id).limit(501).with_for_update().execution_options(populate_existing=True))).scalars().all()
    if (await db.execute(select(CreditCollectionRefund.id).where(CreditCollectionRefund.receivable_id==recv.id).limit(1))).first():raise HTTPException(409,'Original split source cannot inherit a pure-credit payout journal')
    old=(await db.execute(select(SaleTenderRefund,Sale.original_sale_id).join(Sale,Sale.id==SaleTenderRefund.refund_sale_id).join(SaleTender,SaleTender.id==SaleTenderRefund.tender_id).where(SaleTender.sale_id==original.id).order_by(SaleTenderRefund.id).limit(2001))).all()
    header_fields=[getattr(SplitCollectionRefund,n) for n in ['refund_sale_id','company_id','original_sale_id','receivable_id','credit_tender_id','base_currency_code','base_places_snapshot','total_base','debt_reduction_base','cash_tender_base','cash_collection_base']]
    headers=(await db.execute(select(*header_fields).where(SplitCollectionRefund.original_sale_id==original.id).order_by(SplitCollectionRefund.request_id).limit(2001))).mappings().all()
    allocations=(await db.execute(select(SplitCollectionAllocation).join(SplitCollectionRefund,SplitCollectionRefund.refund_sale_id==SplitCollectionAllocation.refund_sale_id).where(SplitCollectionRefund.original_sale_id==original.id).order_by(SplitCollectionAllocation.id).limit(4001))).scalars().all()
    notes=(await db.execute(select(func.coalesce(func.sum(CreditRefundAdjustment.amount),0)).where(CreditRefundAdjustment.receivable_id==recv.id))).scalar_one()
    previous=(await db.execute(select(func.coalesce(func.sum(-Sale.total_amount),0)).where(Sale.original_sale_id==original.id))).scalar_one()
    def values(row):return {c.name:getattr(row,c.name) for c in row.__table__.columns}
    result=split_collection_refund_plan(company_id=data.company_id,original_sale_id=original.id,original_command_hash=proof.payload_hash,base_currency_code=original.base_currency_code,original_total=original.total_amount,requested_total=total,receivable=values(recv),tenders=[values(r) for r in tenders],collections=[values(r) for r in collections],legacy_allocations=[{**values(row),'refund_original_sale_id':source} for row,source in old],combined_headers=[dict(r) for r in headers],combined_allocations=[{**values(r),'source_id':r.tender_id if r.source_kind=='tender' else r.collection_id} for r in allocations],debt_note_total=notes,refunded_total=previous)
    await require_cash_snapshots(db,shift,shift_sources(result))
    return recv,result,proof


class SplitCollectionRepository(SalesRepository):
    split_collection_refund_capable=True
    def __init__(self,db,actor):super().__init__(db,commit_on_save=False);self.actor=actor;self.new_command=False;self.plan=None;self.source_proof=None;self.recv=None
    async def begin_refund_command(self,data,actor):
        if not isinstance(data,SplitCollectionCreate):raise HTTPException(422,'Separate original split-credit refund input is required')
        result,proof=await super().begin_refund_command(data,actor)
        if result is None:require_mode();self.new_command=True
        return result,proof
    async def prepare_split_collection_refund(self,data,original,total,*,shift):
        self.recv,result,self.source_proof=await plan(self.db,self,data,original,total,shift)
        actual=comparable(result['allocations']);expected=comparable([r.model_dump(mode='json') for r in data.allocations])
        if (total,Decimal(result['debt_reduction_base']),Decimal(result['original_cash_base']),Decimal(result['collected_cash_base']))!=(data.expected_total,data.expected_debt_reduction,data.expected_original_cash_base,data.expected_collected_cash_base) or actual!=expected:raise HTTPException(409,'Original split/debt/collection allocations changed; review before a new command')
        await authority(self.db,self.actor,data);await require_new_write(self.db,data.company_id);require_mode();self.plan=result
        return self.recv,Decimal(result['debt_reduction_base'])

async def response_bytes(db,actor,data,repo,sale):
    from .service import SalesService
    from app.models import RefundCommandReceipt
    saved=await db.get(SplitCollectionRefund,data.request_id)
    if saved:
        if saved.company_id!=data.company_id or saved.refund_sale_id!=sale.id or hashlib.sha256(saved.result_json.encode()).hexdigest()!=saved.result_sha256:raise HTTPException(409,'Original combined refund result proof requires review')
        return saved.result_json
    if not repo.new_command or not repo.plan or not repo.source_proof or not repo.recv:raise HTTPException(409,'Original combined refund evidence missing; no historical result will be manufactured')
    receipt=await SalesService(repo).get_sale_receipt(data.company_id,sale.id,actor=actor,mark_reprint=False,_preparing_split_collection_refund=True)
    from .split_collection_receipts import disclosure
    receipt['split_collection_accounting']=disclosure(repo.plan,data.original_sale_id,sale.total_amount)
    body={'contract_version':'split-collection-refund-v1','request_id':str(data.request_id),'release_enabled':False,'provider_invoked':False,'sale':SaleReceiptOut.model_validate(receipt).model_dump(mode='json'),'accounting':{**repo.plan,'review_only':False,'recorded_cash_accounting':True}}
    encoded=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
    if len(encoded.encode())>2097152:raise HTTPException(413,'Original refund result exceeds bounded proof size')
    await db.flush();command=await db.get(RefundCommandReceipt,data.request_id)
    if not command or command.sale_id!=sale.id:raise HTTPException(409,'Original refund command proof is missing')
    credit=(await db.execute(select(SaleTender.id).where(SaleTender.sale_id==data.original_sale_id,SaleTender.method=='credit'))).scalar_one()
    db.add(SplitCollectionRefund(request_id=data.request_id,company_id=data.company_id,branch_id=data.branch_id,original_sale_id=data.original_sale_id,refund_sale_id=sale.id,receivable_id=repo.recv.id,credit_tender_id=credit,pos_session_id=actor.pos_session.id,employee_session_version=actor.employee.session_version,source_command_hash=repo.source_proof.payload_hash,request_hash=command.payload_hash,base_currency_code=sale.base_currency_code,base_places_snapshot=2,total_base=data.expected_total,debt_reduction_base=Decimal(repo.plan['debt_reduction_base']),cash_tender_base=Decimal(repo.plan['original_cash_base']),cash_collection_base=Decimal(repo.plan['collected_cash_base']),result_json=encoded,result_sha256=hashlib.sha256(encoded.encode()).hexdigest()))
    await db.flush()
    for r in repo.plan['allocations']:
        db.add(SplitCollectionAllocation(id=uuid5(NAMESPACE_URL,f'apex:split-collection-refund:{data.request_id}:{r["source_kind"]}:{r["source_id"]}'),company_id=data.company_id,refund_sale_id=sale.id,receivable_id=repo.recv.id,source_kind=r['source_kind'],tender_id=UUID(r['source_id']) if r['source_kind']=='tender' else None,collection_id=UUID(r['source_id']) if r['source_kind']=='collection' else None,source_command_hash=r['source_command_hash'],payment_currency_code=r['payment_currency_code'],payment_places_snapshot=r['payment_places_snapshot'],exchange_rate_id=UUID(r['exchange_rate_id']) if r['exchange_rate_id'] else None,exchange_rate_snapshot=Decimal(r['exchange_rate_snapshot']),amount_base=Decimal(r['amount_base']),amount_original=Decimal(r['amount_original']),allocation_variance_base=Decimal(r['allocation_variance_base'])))
    await db.flush();return encoded

async def create(db,actor,data):
    from .service import SalesService
    try:
        await authority(db,actor,data);repo=SplitCollectionRepository(db,actor)
        sale=await SalesService(repo).create_refund(data,actor=actor)
        encoded=await response_bytes(db,actor,data,repo,sale)
        await authority(db,actor,data)
        if repo.new_command:require_mode();await require_new_write(db,data.company_id)
        await db.commit();return Response(content=encoded,media_type='application/json')
    except (IntegrityError,DBAPIError) as error:
        await db.rollback()
        if isinstance(error,IntegrityError) or getattr(error.orig,'sqlstate',None) in {'P0001','23505','23514','23503'}:raise HTTPException(409,'Original combined refund source/proof/budget conflicts; no new outcome confirmed') from None
        raise
    except Exception:await db.rollback();raise

@router.post('')
async def post(data:SplitCollectionCreate,db=Depends(get_db),actor=Depends(get_auth_actor)):return await create(db,actor,data)

@router.post('/review')
async def review(data:SplitCollectionReview,db=Depends(get_db),actor=Depends(get_auth_actor)):
    from app.financial_context import resolve_shift_for_write
    from .refund_accounting import refund_plan
    try:
        await authority(db,actor,data);require_mode();await require_new_write(db,data.company_id)
        repo=SalesRepository(db);original=await repo.get_sale_for_update(data.company_id,data.original_sale_id)
        if not original:raise HTTPException(404,'Original sale not found')
        enforce_actor_branch(actor,original.branch_id)
        if original.branch_id!=data.branch_id:raise HTTPException(403,'Original split refund branch differs')
        if original.original_sale_id or original.status not in {'completed','partially_refunded'}:raise HTTPException(409,'Original sale is not refundable')
        from app.dispatch.sources import assert_source_refundable
        await assert_source_refundable(db,data.company_id,original.id)
        shift=await resolve_shift_for_write(db,actor,data.company_id,data.branch_id,data.shift_id,attach_active=True)
        items={r.id:r for r in await repo.get_sale_items(original.id)};prior={key:await repo.list_refund_items_for_original_item(key) for key in items}
        amounts=refund_plan(original,items,prior,data.items);total=sum((line if original.tax_inclusive else line+tax for line,tax,cost in amounts.values()),Decimal(0))
        _,result,_=await plan(db,repo,data,original,total,shift)
        await authority(db,actor,data);require_mode();await require_new_write(db,data.company_id)
        return result
    finally:await db.rollback()

@router.get('/availability/{company_id}')
async def availability(company_id:UUID,db=Depends(get_db),actor=Depends(get_auth_actor)):
    await WorkflowService(db,actor).current_context(company_id);allowed=False
    if actor.employee and actor.pos_session:
        try:permit(actor,'sales_refund');allowed=True
        except HTTPException:pass
    from app.currencies.financial_precision import financial_precision_profile
    precision=await financial_precision_profile(db,company_id)
    settings=get_settings();return {'financial_precision':precision,'posting_available':precision['supported'] and allowed and settings.app_env=='test' and getattr(settings,'split_collection_refund_mode','disabled')=='test','release_enabled':False,'recorded_cash_only':True}

@router.get('/receipt/{company_id}/{refund_sale_id}')
async def receipt(company_id:UUID,refund_sale_id:UUID,db=Depends(get_db),actor=Depends(get_auth_actor)):
    await WorkflowService(db,actor).current_context(company_id);permit(actor,'sales_history_view')
    row=(await db.execute(select(SplitCollectionRefund).where(SplitCollectionRefund.company_id==company_id,SplitCollectionRefund.refund_sale_id==refund_sale_id))).scalar_one_or_none()
    if not row:raise HTTPException(404,'Original combined refund proof not found')
    enforce_actor_branch(actor,row.branch_id)
    if hashlib.sha256(row.result_json.encode()).hexdigest()!=row.result_sha256:raise HTTPException(409,'Original combined refund proof requires review')
    return Response(content=row.result_json,media_type='application/json')

from .split_collection_history import router as history_router
router.include_router(history_router)
