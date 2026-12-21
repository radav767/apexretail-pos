"""First-party cash/base-credit capture around the existing sole sale writer."""
from datetime import datetime,timezone,timedelta
import json
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select,text
from sqlalchemy.exc import IntegrityError
from app.auth.dependencies import get_auth_actor
from app.auth.current_session import require_current_session
from app.db.session import get_db
from app.models import Sale,SaleCommandReceipt
from app.models.split_capture import SplitCaptureOrigin
from app.workflows.core import WorkflowService
from app.employees.permissions import has_permission
from .commands import fingerprint
from .service import SalesService
from .split import SplitRepository,response,require_test_mode
from .split_capture_schema import SplitCaptureReview,SplitCapture,SplitCaptureCancel
from .split_capture_review import project
from .split_capture_proof import canonical,digest,original_matches

async def current(db,actor,data):
    proof=await WorkflowService(db,actor).current_context(data.company_id,data.branch_id)
    if not actor.pos_session or actor.actor_type!='employee' or proof['device_id']!=data.device_id or proof['assignment_revision']!=data.assignment_revision:raise HTTPException(403,'Current opaque POS actor/register assignment is required')
    # Shared context refreshes preset fields. Resolve current custom-role policy
    # again, including role-id changes and a role edited while another row waited.
    # No grant/client flag or legacy WorkflowService behavior is changed here.
    from app.models import EmployeeRole
    from app.employees.service import EmployeeService
    if actor.employee.role_id:
        await db.execute(select(EmployeeRole).where(EmployeeRole.id==actor.employee.role_id,EmployeeRole.company_id==data.company_id).execution_options(populate_existing=True))
    actor.permissions=await EmployeeService.effective_permissions(actor.employee,db)
    if not has_permission(actor.permissions,'sales_process'):raise HTTPException(403,'Current sales permission is required')
    return proof

async def lock(db,actor,data):
    before=await current(db,actor,data)
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'),{'key':'phase11-sale:'+str(data.client_sale_id)})
    after=await current(db,actor,data)
    if before!=after:raise HTTPException(403,'Original actor/register changed while waiting; request retained')
    return after

async def saved(db,actor,data,context):
    row=await db.get(SplitCaptureOrigin,data.original_v2.client_sale_id)
    if row is None:return None
    original_matches(row,data,context)
    if row.outcome=='cancelled':raise HTTPException(409,'Original split capture was permanently cancelled; retained evidence cannot be reposted')
    sale,_=await SplitRepository(db).begin_command(data.original_v2,actor)
    if sale is None or sale.id!=row.sale_id or row.result_sha256!=digest(row.result_json):raise HTTPException(409,'Original captured result requires review')
    await current(db,actor,data.original_v2)
    return Response(row.result_json,media_type='application/json')

async def review(db,actor,data):
    try:
        await current(db,actor,data)
        from .split_capture_availability import policy
        await policy(db,actor,data,require=True)
        result=await project(db,actor,data)
        await db.rollback() # release all read/review locks, never a reservation
        return result
    except Exception:await db.rollback();raise

async def capture(db,actor,data):
    try:
        context=await lock(db,actor,data.original_v2)
        old=await saved(db,actor,data,context)
        if old is not None:
            await db.rollback();return old
        from .checkout_abandonment_fence import require_not_abandoned
        await require_not_abandoned(db,data.original_v2.client_sale_id)
        # An unrelated native sale/proof is never retroactively adopted.
        if await db.get(SaleCommandReceipt,data.original_v2.client_sale_id) or (await db.execute(select(Sale.id).where(Sale.client_sale_id==data.original_v2.client_sale_id))).first():raise HTTPException(409,'Native evidence already exists without this complete capture wrapper; retrieve its original receipt')
        from .split_capture_availability import policy
        await policy(db,actor,data.original_v2,require=True)
        now=datetime.now(timezone.utc)
        if not now<data.review_expires_at<=now+timedelta(seconds=120):raise HTTPException(409,'Original review expired or exceeds its lifetime; retain unresolved request before replacement')
        projection=await project(db,actor,data.review_input)
        if projection['review_sha256']!=data.expected_review_sha256 or canonical(projection['original_v2'])!=canonical(data.original_v2):raise HTTPException(409,'Original reviewed source changed; no sale posted. Retain the original request for explicit cancellation/review')
        if datetime.now(timezone.utc)>=data.review_expires_at:raise HTTPException(409,'Original review expired while waiting; no sale was posted')
        # Existing writer owns sale/credit/stock/tenders/command exactly once. Do
        # not call split.create, whose outer commit would break wrapper atomicity.
        sale=await SalesService(SplitRepository(db)).create_sale(data.original_v2,actor=actor)
        from .split_capture_receipt import freeze
        result=canonical({**await response(db,sale),'capture_receipt':await freeze(db,sale)})
        await policy(db,actor,data.original_v2,require=True)
        final=await current(db,actor,data.original_v2)
        if final!=context:raise HTTPException(403,'Original actor/register changed before finalization')
        db.add(make_origin(actor,data,context,'captured',sale_id=sale.id,result_json=result,result_sha256=digest(result)))
        await db.commit()
        return Response(result,media_type='application/json')
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Original capture identities/evidence conflict; no new effects committed') from None
    except Exception:await db.rollback();raise

def make_origin(actor,data,context,outcome,**kwargs):
    wrapper=canonical(data);native=canonical(data.original_v2)
    return SplitCaptureOrigin(client_sale_id=data.original_v2.client_sale_id,company_id=data.original_v2.company_id,branch_id=data.original_v2.branch_id,device_id=context['device_id'],assignment_revision=context['assignment_revision'],actor_type=context['actor_type'],actor_id=context['actor_id'],pos_session_id=actor.pos_session.id,session_version=actor.pos_session.session_version,outcome=outcome,wrapper_json=wrapper,wrapper_sha256=digest(wrapper),native_json=native,native_fingerprint=fingerprint(data.original_v2),**kwargs)

async def cancel(db,actor,data):
    try:
        context=await lock(db,actor,data.original.original_v2)
        row=await db.get(SplitCaptureOrigin,data.original.original_v2.client_sale_id)
        if row:
            original_matches(row,data.original,context)
            if row.outcome=='captured':
                result=await saved(db,actor,data.original,context);await db.rollback()
                return {'status':'committed','result':json.loads(result.body)}
            if row.cancellation_json!=canonical(data) or row.cancellation_sha256!=digest(row.cancellation_json):raise HTTPException(409,'Original cancellation reason/proof differs')
        else:
            native=data.original.original_v2
            from .checkout_abandonment_fence import require_not_abandoned
            await require_not_abandoned(db,native.client_sale_id)
            if await db.get(SaleCommandReceipt,native.client_sale_id) or (await db.execute(select(Sale.id).where(Sale.client_sale_id==native.client_sale_id))).first():raise HTTPException(409,'Existing native evidence requires its original receipt; it cannot be cancelled or adopted')
            text_value=canonical(data)
            row=make_origin(actor,data.original,context,'cancelled',reason=data.reason,cancellation_json=text_value,cancellation_sha256=digest(text_value))
            db.add(row)
        final=await current(db,actor,data.original.original_v2)
        if final!=context:raise HTTPException(403,'Original actor/register changed before cancellation')
        await db.commit()
        return {'status':'cancelled','client_sale_id':str(row.client_sale_id),'original_body_sha256':row.wrapper_sha256,'permanent_fence':True}
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Original cancellation conflicts with native evidence; retain request') from None
    except Exception:await db.rollback();raise

router=APIRouter(prefix='/sales/v2/split/capture',tags=['Bounded first-party split capture'])
@router.post('/review')
async def review_route(data:SplitCaptureReview,db=Depends(get_db),actor=Depends(get_auth_actor)):return await review(db,actor,data)
@router.post('')
async def capture_route(data:SplitCapture,db=Depends(get_db),actor=Depends(get_auth_actor)):return await capture(db,actor,data)
@router.post('/cancel')
async def cancel_route(data:SplitCaptureCancel,db=Depends(get_db),actor=Depends(get_auth_actor)):return await cancel(db,actor,data)

from .split_capture_availability import router as capture_availability_router
router.include_router(capture_availability_router)
