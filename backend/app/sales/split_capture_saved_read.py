"""Original captured response lookup. Canonical authentication, readonly business service."""
import json
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from pydantic import BaseModel,ConfigDict,Field,ValidationError
from sqlalchemy import select,text
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import Sale,SaleCommandReceipt
from app.models.split_capture import SplitCaptureOrigin
from .split_capture import current
from .split_capture_proof import canonical,digest,original_matches
from .split_capture_schema import SplitCapture
from .commands import fingerprint

class SavedCaptureQuery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    company_id:UUID
    branch_id:UUID
    device_id:UUID
    assignment_revision:int=Field(ge=1)
    wrapper_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')

QUERY_KEYS=frozenset(SavedCaptureQuery.model_fields)
def parse_query(request):
    pairs=list(request.query_params.multi_items())
    if len(pairs)!=len(QUERY_KEYS) or {name for name,_ in pairs}!=QUERY_KEYS:raise HTTPException(422,'Exact original scope/hash query fields are required once each')
    try:return SavedCaptureQuery.model_validate(dict(pairs))
    except ValidationError:raise HTTPException(422,'Original scope/hash query fields are invalid') from None

def require_proof(row,query,context,native_receipt,sale):
    """Pure immutable linkage checks; never enter native begin/reservation paths."""
    if row.wrapper_sha256!=query.wrapper_sha256 or row.wrapper_sha256!=digest(row.wrapper_json):raise HTTPException(409,'Original complete wrapper proof differs')
    try:wrapper=SplitCapture.model_validate_json(row.wrapper_json)
    except (ValidationError,ValueError,TypeError):raise HTTPException(409,'Original complete wrapper requires review') from None
    original_matches(row,wrapper,context)
    native=wrapper.original_v2
    if (native.client_sale_id,native.company_id,native.branch_id,native.device_id,native.assignment_revision)!=(row.client_sale_id,row.company_id,row.branch_id,row.device_id,row.assignment_revision) or canonical(native)!=row.native_json or fingerprint(native)!=row.native_fingerprint:raise HTTPException(409,'Original native proof requires review')
    if not native_receipt or not sale or (native_receipt.company_id,native_receipt.sale_id,native_receipt.actor_type,native_receipt.actor_id,native_receipt.branch_id,native_receipt.device_id,native_receipt.assignment_revision,native_receipt.payload_hash)!=(row.company_id,row.sale_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision,row.native_fingerprint) or (sale.id,sale.client_sale_id,sale.company_id,sale.branch_id,sale.device_id,sale.employee_id)!=(row.sale_id,row.client_sale_id,row.company_id,row.branch_id,row.device_id,row.actor_id):raise HTTPException(409,'Original captured native receipt requires review')
    if not row.result_json or not row.result_sha256 or not 2<=len(row.result_json.encode())<=2097152 or digest(row.result_json)!=row.result_sha256:raise HTTPException(409,'Original captured response requires review')
    try:
        result=json.loads(row.result_json);saved_sale=result['sale']
        if result['contract_version']!='split-v2' or result['release_enabled'] is not False or (saved_sale['id'],saved_sale['client_sale_id'],saved_sale['company_id'],saved_sale['branch_id'],saved_sale['device_id'],saved_sale['payment_method'])!=(str(row.sale_id),str(row.client_sale_id),str(row.company_id),str(row.branch_id),str(row.device_id),'split'):raise ValueError()
        if {leg['id'] for leg in result['tenders']}!={str(leg.id) for leg in native.tenders}:raise ValueError()
    except (ValueError,TypeError,KeyError):raise HTTPException(409,'Original captured response identities require review') from None

async def read_saved(db,actor,client_sale_id,query):
    """Post-auth only: no metadata touch, business writes, locks or new-write gate."""
    try:
        if not actor.pos_session or actor.actor_type!='employee' or not actor.employee:raise HTTPException(403,'Current opaque POS actor is required')
        # Canonical auth already committed its touch/retirement policy. GET feature
        # terms_for() may leave a read transaction open. End only that transaction
        # before SET TRANSACTION, preserving the original authenticated token hash.
        if db.new or db.dirty or db.deleted:raise HTTPException(409,'Unexpected pending changes prevent readonly receipt lookup')
        original_token_hash=actor.pos_session.token_hash
        await db.rollback()
        await db.execute(text('SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ ONLY'))
        await db.refresh(actor.employee);await db.refresh(actor.pos_session)
        if actor.pos_session.token_hash!=original_token_hash:raise HTTPException(401,'POS credential changed; sign in again')
        before=await current(db,actor,query)
        row=(await db.execute(select(SplitCaptureOrigin).where(SplitCaptureOrigin.client_sale_id==client_sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
        if not row or (row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision)!=(query.company_id,before['actor_type'],before['actor_id'],query.branch_id,query.device_id,query.assignment_revision):raise HTTPException(404,'Original captured receipt was not found')
        if row.outcome!='captured':raise HTTPException(409,'Original capture was permanently cancelled')
        native_receipt=(await db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.client_sale_id==client_sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
        sale=(await db.execute(select(Sale).where(Sale.id==row.sale_id).execution_options(populate_existing=True))).scalar_one_or_none()
        require_proof(row,query,before,native_receipt,sale)
        result=row.result_json
        if await current(db,actor,query)!=before:raise HTTPException(403,'Current actor/register changed during receipt lookup')
        return Response(result,media_type='application/json',headers={'Cache-Control':'no-store','Pragma':'no-cache'})
    finally:await db.rollback()

router=APIRouter(prefix='/sales/v2/split/capture',tags=['Original saved capture receipt'])
@router.get('/saved/{client_sale_id}')
async def saved_capture_route(client_sale_id:UUID,request:Request,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await read_saved(db,actor,client_sale_id,parse_query(request))
