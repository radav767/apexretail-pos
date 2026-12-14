"""Nonpersisting scoped policy read; never enables test posting in production."""
from types import SimpleNamespace
from datetime import datetime,timezone
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import select,text,or_,and_,exists
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import CompanySetting,CompanyCurrency,CashierShift,CurrencyExchangeRate
from app.employees.permissions import has_permission
from app.currencies.financial_precision import financial_precision_profile
from app.subscriptions.write_policy import require_new_write
from app.core.config import get_settings
from .split_capture_receipt import CONTRACT

SCHEMA=text("""SELECT EXISTS(SELECT FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE t.tgrelid=to_regclass('public.split_capture_origins') AND t.tgname='split_capture_receipt_bound_v1'
 AND NOT t.tgisinternal AND t.tgenabled IN ('O','A') AND t.tgdeferrable AND t.tginitdeferred
 AND t.tgtype=5 AND p.proname='validate_split_capture_receipt_v1' AND n.nspname='public')""")
async def receipt_supported(db):return bool((await db.execute(SCHEMA)).scalar_one())

async def policy(db,actor,data,*,require=False):
    from .split_capture import current
    before=await current(db,actor,data)
    supported=await receipt_supported(db);precision=await financial_precision_profile(db,data.company_id)
    settings=(await db.execute(select(CompanySetting).where(CompanySetting.company_id==data.company_id,CompanySetting.deleted.is_(False)).execution_options(populate_existing=True))).scalar_one_or_none()
    methods={str(value).strip().lower() for value in settings.payment_methods or []} if settings else set()
    credit='credit' in methods and has_permission(actor.permissions or {},'credit_sales')
    config=get_settings();reason=None
    if not supported:reason='Original split receipt support is unavailable; retain existing requests'
    elif not precision['supported']:reason='Split checkout requires the configured two-decimal base currency; retain original sales and requests for recovery'
    elif config.app_env!='test' or config.split_checkout_mode!='test':reason='Split checkout is not release-enabled; original recovery remains available'
    elif not {'split','cash'}<=methods:reason='Split and cash payment methods must be configured in Backoffice'
    if reason is None:
        try:await require_new_write(db,data.company_id)
        except HTTPException as error:
            if error.status_code!=402:raise
            reason='The current subscription does not allow a new checkout; original recovery remains available'
    if reason is None:
        shift=(await db.execute(select(CashierShift.id).where(CashierShift.company_id==data.company_id,CashierShift.branch_id==data.branch_id,CashierShift.device_id==data.device_id,CashierShift.employee_id==actor.employee.id,CashierShift.status=='open'))).scalar_one_or_none()
        if shift is None:reason='Start the current cashier shift before a new split checkout'
    if reason is None:
        cash=(await db.execute(select(CompanyCurrency.id).where(CompanyCurrency.company_id==data.company_id,CompanyCurrency.active.is_(True),CompanyCurrency.cash_accepted.is_(True),CompanyCurrency.decimal_places.between(0,4),or_(CompanyCurrency.is_base.is_(True),and_(CompanyCurrency.is_base.is_(False),bool(settings and settings.multi_currency_enabled),exists(select(CurrencyExchangeRate.id).where(CurrencyExchangeRate.company_id==data.company_id,CurrencyExchangeRate.currency_id==CompanyCurrency.id,CurrencyExchangeRate.effective_at<=datetime.now(timezone.utc),CurrencyExchangeRate.foreign_units_per_base>0))))))).first()
        if cash is None:reason='No configured cash currency is accepted for this checkout'
    after=await current(db,actor,data)
    if after!=before:raise HTTPException(403,'Current checkout actor/register changed during availability check')
    credit='credit' in methods and has_permission(actor.permissions or {},'credit_sales')
    if require and reason is not None:raise HTTPException(503,reason)
    if require and any(leg.method=='credit' for leg in getattr(data,'tenders',[])) and not credit:raise HTTPException(403,'Credit allocation is not permitted for this actor and business')
    return {'contract_version':'split-capture-availability-v1','company_id':str(data.company_id),'branch_id':str(data.branch_id),'device_id':str(data.device_id),'assignment_revision':data.assignment_revision,'posting_available':reason is None,'release_enabled':False,'receipt_contract':CONTRACT if supported else None,'credit_available':credit and reason is None,'reason':reason,'financial_precision':precision}

router=APIRouter(tags=['Scoped original split capture availability'])
@router.get('/availability/{company_id}')
async def availability(company_id:UUID,branch_id:UUID,device_id:UUID,assignment_revision:int=Query(ge=1),db=Depends(get_db),actor=Depends(get_auth_actor)):
    try:
        result=await policy(db,actor,SimpleNamespace(company_id=company_id,branch_id=branch_id,device_id=device_id,assignment_revision=assignment_revision));await db.rollback();return result
    except Exception:await db.rollback();raise
