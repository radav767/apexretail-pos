"""UNREGISTERED test foundation. Native writers do not yet enforce these records."""
import json
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select,text
from sqlalchemy.exc import IntegrityError
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import Sale,SaleCommandReceipt,RefundCommandReceipt
from app.models.checkout_admission import CheckoutAdmission
from app.models.split_capture import SplitCaptureOrigin
from .checkout_admission_schema import Admission,Resolve
from .split_capture import current
from .split_capture_proof import canonical,digest
from .commands import fingerprint
from .split import require_test_mode
from app.subscriptions.write_policy import require_new_write
LABELS={'contract_version':'checkout-admission-foundation-v1','writer_enforcement':False,'financial_posting':False,'provider_confirmed':False,'release_enabled':False}
def view(row):
    return {**LABELS,'client_sale_id':str(row.client_sale_id),'company_id':str(row.company_id),'actor_type':row.actor_type,'actor_id':str(row.actor_id),'branch_id':str(row.branch_id),'device_id':str(row.device_id),'assignment_revision':row.assignment_revision,'purpose':row.purpose,'declared_financial_sha256':row.declared_financial_sha256,'native_fingerprint':row.native_fingerprint,'wrapper_sha256':row.wrapper_sha256,'state':row.state,'outcome':json.loads(row.outcome_json) if row.outcome_json else None}
def owned(row,context,data):
    if (row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision)!=(data.company_id,context['actor_type'],context['actor_id'],data.branch_id,data.device_id,data.assignment_revision):raise HTTPException(403,'Original admission belongs to another actor/register')
async def lock(db,actor,data,key):
    before=await current(db,actor,data)
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-sale:'+str(key)})
    if await current(db,actor,data)!=before:raise HTTPException(403,'Current actor/register changed while waiting')
    return before
async def existing_native(db,key):
    return await db.get(SaleCommandReceipt,key),await db.get(RefundCommandReceipt,key),(await db.execute(select(Sale.id).where(Sale.client_sale_id==key))).first(),await db.get(SplitCaptureOrigin,key)
async def admit(db,actor,data):
    try:
        native=data.native_model();key=native.client_sale_id
        context=await lock(db,actor,data,key);native.employee_id=actor.employee.id;native_hash=fingerprint(native)
        row=(await db.execute(select(CheckoutAdmission).where(CheckoutAdmission.client_sale_id==key).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if row:
            owned(row,context,data)
            if (row.purpose,row.declared_financial_sha256,row.native_fingerprint,row.wrapper_sha256)!=(data.purpose,data.declared_financial_sha256,native_hash,data.wrapper_sha256):raise HTTPException(409,'Original admission input differs')
            if await current(db,actor,data)!=context:raise HTTPException(403,'Original authority changed during proof lookup')
            result=view(row);await db.rollback();return result
        if any(await existing_native(db,key)):raise HTTPException(409,'Existing native evidence requires original lookup; never adopt or backfill it')
        from .checkout_abandonment_fence import require_not_abandoned
        await require_not_abandoned(db,key)
        require_test_mode();await require_new_write(db,data.company_id)
        row=CheckoutAdmission(client_sale_id=key,company_id=data.company_id,actor_type=context['actor_type'],actor_id=context['actor_id'],branch_id=data.branch_id,device_id=data.device_id,assignment_revision=data.assignment_revision,purpose=data.purpose,declared_financial_sha256=data.declared_financial_sha256,native_fingerprint=native_hash,wrapper_sha256=data.wrapper_sha256,state='admitted')
        db.add(row);await db.flush()
        if await current(db,actor,data)!=context:raise HTTPException(403,'Admission authority changed')
        result=view(row);await db.commit();return result
    except IntegrityError:
        await db.rollback();raise HTTPException(409,'Another retained admission owns this actor slot; no financial write occurred') from None
    except Exception:await db.rollback();raise
async def resolve(db,actor,data):
    try:
        context=await lock(db,actor,data,data.client_sale_id)
        row=(await db.execute(select(CheckoutAdmission).where(CheckoutAdmission.client_sale_id==data.client_sale_id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if not row:raise HTTPException(404,'Original admitted metadata not found; no cancellation fence installed')
        owned(row,context,data)
        if row.declared_financial_sha256!=data.declared_financial_sha256:raise HTTPException(409,'Original declared financial digest differs')
        proof,refund,sale,origin=await existing_native(db,data.client_sale_id)
        if row.state!='admitted':
            prior=json.loads(row.outcome_json)
            if prior['action']!=data.action or prior['reason']!=data.reason:raise HTTPException(409,'Original metadata resolution differs')
            if await current(db,actor,data)!=context:raise HTTPException(403,'Original authority changed during proof lookup')
            result=view(row);await db.rollback();return result
        if data.action=='acknowledge':
            if not proof or refund or not sale or (proof.company_id,proof.actor_type,proof.actor_id,proof.branch_id,proof.device_id,proof.assignment_revision,proof.payload_hash)!=(row.company_id,row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision,row.native_fingerprint) or proof.sale_id!=sale[0]:raise HTTPException(409,'An exact original native committed proof is required')
            if row.purpose=='split-capture' and (not origin or origin.outcome!='captured' or origin.wrapper_sha256!=row.wrapper_sha256 or origin.native_fingerprint!=row.native_fingerprint or origin.sale_id!=proof.sale_id):raise HTTPException(409,'Original capture proof is required')
            outcome={**LABELS,'action':data.action,'reason':data.reason,'original_sale_id':str(proof.sale_id),'permanent_fence':False};row.state='acknowledged'
        else:
            # This records abandonment of metadata ONLY. Old native writers can
            # still bypass it until the separately reviewed step3 is installed.
            if proof or refund or sale or origin:raise HTTPException(409,'Native evidence exists; metadata abandonment cannot reverse it')
            outcome={**LABELS,'action':data.action,'reason':data.reason,'original_sale_id':None,'permanent_fence':False};row.state='metadata-abandoned'
        row.outcome_json=canonical(outcome);row.outcome_sha256=digest(row.outcome_json)
        if await current(db,actor,data)!=context:raise HTTPException(403,'Resolution authority changed')
        result=view(row);await db.commit();return result
    except Exception:await db.rollback();raise
router=APIRouter(prefix='/sales/checkout-admission-foundation',tags=['Unregistered checkout metadata foundation'])
@router.post('/admit')
async def admit_route(data:Admission,db=Depends(get_db),actor=Depends(get_auth_actor)):return await admit(db,actor,data)
@router.post('/resolve')
async def resolve_route(data:Resolve,db=Depends(get_db),actor=Depends(get_auth_actor)):return await resolve(db,actor,data)
