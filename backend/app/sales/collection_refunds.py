"""Atomic original-item/debt/cash journal adapter; unfinished release posting stays disabled."""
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
settings=get_settings()
from app.models import (Sale,CreditSettlement,CreditRefundAdjustment,CreditCollectionRefund,CollectionRefundResult,Device)
from app.workflows.core import WorkflowService
from app.printing.service import permit
from app.employees.permissions import normalize_permissions
from app.accounting.collection_refunds import collection_refund_plan
from .repository import SalesRepository
from .schema import SaleReceiptOut
from .collection_schema import CollectionRefundCreate,CollectionRefundReview

router=APIRouter(prefix='/sales/v3/collection-refunds',tags=['Original collected-credit refunds'])

def require_mode():
    if settings.collection_refund_mode!='test' or settings.app_env!='test':
        raise HTTPException(503,'Collection-backed refund posting is unavailable pending release qualification')

async def authority(db,actor,data):
    await WorkflowService(db,actor).current_context(data.company_id,data.branch_id)
    if actor.actor_type!='employee' or not actor.employee or not actor.pos_session:
        raise HTTPException(401,'Use the current opaque cashier session; Backoffice cannot impersonate a payout register')
    employee,session=actor.employee,actor.pos_session
    actor.role=employee.role;actor.permissions=normalize_permissions(employee.role,employee.permissions)
    permit(actor,'sales_refund')
    if session.expires_at<=datetime.now(timezone.utc) or session.revoked_at or session.employee_id!=employee.id or session.session_version!=employee.session_version:
        raise HTTPException(401,'Cashier session is no longer authorized')
    device=await db.get(Device,data.device_id,populate_existing=True)
    if (not device or device.company_id!=data.company_id or device.id!=session.device_id or device.assignment_revision!=data.assignment_revision
        or device.branch_id!=data.branch_id or session.branch_id!=data.branch_id or employee.branch_id!=data.branch_id
        or device.shop_id!=session.shop_id or employee.shop_id!=session.shop_id):
        raise HTTPException(403,'Original cashier/register/branch assignment differs')

async def plan(db,repo,data,original,total,shift):
    if original.payment_method!='credit' or original.original_sale_id or original.branch_id!=data.branch_id or original.base_currency_code is None:
        raise HTTPException(409,'Use the original credit sale and branch')
    if not shift or shift.id!=data.shift_id or shift.device_id!=data.device_id or shift.base_currency_code_snapshot!=original.base_currency_code:
        raise HTTPException(409,'Current matching open cashier shift required')
    recv=await repo.credit_receivable_for_update(data.company_id,original.id)
    if not recv or recv.original_amount!=original.total_amount or recv.currency_code!=original.base_currency_code:
        raise HTTPException(409,'Original credit receivable proof differs')
    rows=(await db.execute(select(CreditSettlement).where(CreditSettlement.company_id==data.company_id,CreditSettlement.receivable_id==recv.id).order_by(CreditSettlement.id).limit(501).with_for_update().execution_options(populate_existing=True))).scalars().all()
    old=(await db.execute(select(CreditCollectionRefund).where(CreditCollectionRefund.company_id==data.company_id,CreditCollectionRefund.receivable_id==recv.id).order_by(CreditCollectionRefund.id).limit(2001))).scalars().all()
    notes=(await db.execute(select(func.coalesce(func.sum(CreditRefundAdjustment.amount),0)).where(CreditRefundAdjustment.company_id==data.company_id,CreditRefundAdjustment.receivable_id==recv.id))).scalar_one()
    refunded=(await db.execute(select(func.coalesce(func.sum(-Sale.total_amount),0)).where(Sale.company_id==data.company_id,Sale.original_sale_id==original.id))).scalar_one()
    if notes!=recv.amount_credited:raise HTTPException(409,'Original debt-note ledger differs')
    result=collection_refund_plan(company_id=data.company_id,receivable_id=recv.id,base_currency_code=original.base_currency_code,
        original=recv.original_amount,collected=recv.amount_settled,credited=recv.amount_credited,outstanding=recv.outstanding_balance,refunded_total=refunded,requested=total,
        collections=[{c.name:getattr(row,c.name) for c in CreditSettlement.__table__.columns} for row in rows],
        payouts=[{c.name:getattr(row,c.name) for c in CreditCollectionRefund.__table__.columns} for row in old])
    from app.shifts.split_accounting import require_cash_snapshots
    codes={}
    for allocation in result['allocations']:
        code,places=allocation['payment_currency_code'],allocation['payment_places_snapshot']
        if code in codes and codes[code]!=places:
            raise HTTPException(409,'Original cash collections have different saved precision for one currency; review the target shift before payout')
        codes[code]=places
    await require_cash_snapshots(db,shift,codes)
    return recv,result,{str(r.id):r for r in rows}

class CollectionRefundRepository(SalesRepository):
    collection_refund_capable=True
    def __init__(self,db):super().__init__(db,commit_on_save=False);self.allocations=[];self.new_command=False
    async def begin_refund_command(self,data,actor):
        if not isinstance(data,CollectionRefundCreate):raise HTTPException(422,'Versioned collection refund contract required')
        result,proof=await super().begin_refund_command(data,actor)
        if result is None:require_mode();self.new_command=True
        return result,proof
    async def prepare_collection_refund(self,data,original,total,*,shift):
        recv,result,rows=await plan(self.db,self,data,original,total,shift)
        actual=[{k:r[k] for k in ['collection_id','payment_currency_code','payment_places_snapshot','exchange_rate_snapshot','amount_base','amount_original']} for r in result['allocations']]
        expected=[r.model_dump(mode='json') for r in data.allocations]
        # Compare numerically without changing the fingerprint/order of the retained command.
        def comparable(values):return {r['collection_id']:(r['payment_currency_code'],r['payment_places_snapshot'],*[Decimal(r[k]) for k in ['exchange_rate_snapshot','amount_base','amount_original']]) for r in values}
        if total!=data.expected_total or Decimal(result['debt_reduction_base'])!=data.expected_debt_reduction or comparable(actual)!=comparable(expected):
            raise HTTPException(409,'Original refund/debt/collection allocation changed; review before a new command')
        self.allocations=[dict(id=uuid5(NAMESPACE_URL,'apex:collection-refund:'+str(data.request_id)+':'+r['collection_id']),company_id=data.company_id,receivable_id=recv.id,
            collection_id=UUID(r['collection_id']),collection_command_hash=rows[r['collection_id']].command_hash,base_currency_code=original.base_currency_code,
            payment_currency_code=r['payment_currency_code'],base_places_snapshot=2,payment_places_snapshot=r['payment_places_snapshot'],
            exchange_rate_id=rows[r['collection_id']].exchange_rate_id,exchange_rate_snapshot=Decimal(r['exchange_rate_snapshot']),amount_base=Decimal(r['amount_base']),amount_original=Decimal(r['amount_original'])) for r in result['allocations']]
        return recv,Decimal(result['debt_reduction_base'])
    async def save_sale(self,*args,**kwargs):
        sale=await super().save_sale(*args,**kwargs)
        self.db.add_all([CreditCollectionRefund(refund_sale_id=sale.id,**r) for r in self.allocations]);await self.db.flush()
        return sale

async def create(db,actor,data):
    from .service import SalesService
    try:
        await authority(db,actor,data)
        repo=CollectionRefundRepository(db)
        sale=await SalesService(repo).create_refund(data,actor=actor)
        saved=await db.get(CollectionRefundResult,data.request_id)
        if saved:
            if saved.company_id!=data.company_id or saved.sale_id!=sale.id or hashlib.sha256(saved.result_json.encode()).hexdigest()!=saved.result_sha256:
                raise HTTPException(409,'Original refund response proof requires review')
            encoded=saved.result_json
        else:
            # Never manufacture missing historical evidence on a replay.
            if not repo.new_command:
                raise HTTPException(409,'Original refund result evidence missing')
            receipt=await SalesService(repo).get_sale_receipt(data.company_id,sale.id,actor=actor,mark_reprint=False)
            value={'contract_version':'collection-refund-v1','request_id':str(data.request_id),'release_enabled':False,'provider_invoked':False,
                'sale':SaleReceiptOut.model_validate(receipt).model_dump(mode='json')}
            encoded=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
            db.add(CollectionRefundResult(request_id=data.request_id,company_id=data.company_id,sale_id=sale.id,result_json=encoded,result_sha256=hashlib.sha256(encoded.encode()).hexdigest()))
        await db.commit()
        return Response(content=encoded,media_type='application/json')
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Original refund proof or allocation conflicts; nothing new committed') from None
    except DBAPIError as error:
        await db.rollback()
        if getattr(error.orig,'sqlstate',None)=='P0001':raise HTTPException(409,'Original refund evidence differs; nothing new committed') from None
        raise
    except Exception:
        await db.rollback();raise

@router.post('')
async def post(data:CollectionRefundCreate,db=Depends(get_db),actor=Depends(get_auth_actor)):return await create(db,actor,data)

@router.post('/review')
async def review(data:CollectionRefundReview,db=Depends(get_db),actor=Depends(get_auth_actor)):
    from app.financial_context import resolve_shift_for_write
    from .refund_accounting import refund_plan
    from app.subscriptions.write_policy import require_new_write
    try:
        await authority(db,actor,data);require_mode();await require_new_write(db,data.company_id)
        repo=SalesRepository(db);original=await repo.get_sale_for_update(data.company_id,data.original_sale_id)
        if not original:raise HTTPException(404,'Original sale not found')
        if original.original_sale_id or original.status not in {'completed','partially_refunded'}:raise HTTPException(409,'Original sale is not refundable')
        shift=await resolve_shift_for_write(db,actor,data.company_id,data.branch_id,data.shift_id,attach_active=True)
        items={r.id:r for r in await repo.get_sale_items(original.id)}
        prior={key:await repo.list_refund_items_for_original_item(key) for key in items}
        amounts=refund_plan(original,items,prior,data.items)
        total=sum((line if original.tax_inclusive else line+tax for line,tax,cost in amounts.values()),Decimal(0))
        _,result,_=await plan(db,repo,data,original,total,shift)
        return {**result,'base_currency_code':original.base_currency_code}
    finally:
        # Review never consumes manager approval or reserves stock/debt/request identity.
        await db.rollback()

@router.get('/availability/{company_id}')
async def availability(company_id:UUID,db=Depends(get_db),actor=Depends(get_auth_actor)):
    await WorkflowService(db,actor).current_context(company_id)
    allowed=False
    if actor.employee and actor.pos_session:
        actor.role=actor.employee.role;actor.permissions=normalize_permissions(actor.role,actor.employee.permissions)
        try:permit(actor,'sales_refund');allowed=True
        except HTTPException:pass
    from app.currencies.financial_precision import financial_precision_profile
    precision=await financial_precision_profile(db,company_id)
    return {'financial_precision':precision,'posting_available':precision['supported'] and allowed and settings.app_env=='test' and settings.collection_refund_mode=='test','release_enabled':False,'recorded_cash_only':True}
