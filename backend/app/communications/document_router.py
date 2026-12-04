"""Original-document mail commands; no HTTP endpoint invokes a provider."""
from uuid import UUID
from fastapi import APIRouter,Depends,Query,HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models.document_mail import DocumentMailJob as Job,DocumentMailEvent as Event
from app.workflows.supplier_ledger import BoundedEvidenceRoute
from app.workflows.documents import canonical
from .document_schema import MailConsentInput,MailEnqueueInput,MailVersionInput,MailCancelInput
from .document_outbox import DocumentMailService
router=APIRouter(prefix='/inventory/workflows/document-mail',route_class=BoundedEvidenceRoute,tags=['Original document mail'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return DocumentMailService(db,actor)
async def guarded(awaitable):
    try:return Response(content=canonical(await awaitable),media_type='application/json',headers={'Cache-Control':'no-store'})
    except DBAPIError:raise HTTPException(409,'Original document mail command conflicted; retain the request and review its source evidence') from None
@router.get('/capabilities/{company}')
async def capabilities(company:UUID,svc=Depends(service)):
    await svc.authority(company)
    try:svc.configuration();available=True
    except HTTPException:available=False
    value={'contract_version':'document-email-v1','smtp_configured':available,'provider_delivery_accepted':False,'real_delivery_requires_commissioning':True,'current_actor':'backoffice_user','sink_promoted':False}
    return Response(content=canonical(value),media_type='application/json',headers={'Cache-Control':'no-store'})
@router.get('/consents/{company}')
async def consents(company:UUID,branch_id:UUID|None=None,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0,le=100000),svc=Depends(service)):
    values=await svc.consents(company,branch_id,limit,offset)
    return Response(content=canonical(values),media_type='application/json',headers={'Cache-Control':'no-store'})
@router.post('/consents')
async def consent(data:MailConsentInput,svc=Depends(service)):return await guarded(svc.consent(data))
@router.post('/consents/{consent_id}/revoke')
async def revoke(consent_id:UUID,data:MailVersionInput,svc=Depends(service)):return await guarded(svc.revoke(consent_id,data))
@router.post('/outbox')
async def enqueue(data:MailEnqueueInput,svc=Depends(service)):return await guarded(svc.enqueue(data))
@router.post('/outbox/{job_id}/cancel')
async def cancel(job_id:UUID,data:MailCancelInput,svc=Depends(service)):return await guarded(svc.cancel(job_id,data))
@router.get('/outbox/{company}')
async def jobs(company:UUID,branch_id:UUID|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=100000),svc=Depends(service)):
    return Response(content=canonical(await svc.jobs(company,branch_id,limit,offset)),media_type='application/json',headers={'Cache-Control':'no-store'})
@router.get('/outbox/{company}/{job_id}/events')
async def events(company:UUID,job_id:UUID,svc=Depends(service)):
    record=await svc.record(company,job_id,'delivery_mail_job');await svc.authority(company,record.branch_id);job=await svc.db.get(Job,job_id);output=await svc.record(company,job.output_id,'document_output');svc.authorize_record(output)
    rows=(await svc.db.execute(select(Event).where(Event.company_id==company,Event.job_id==job_id).order_by(Event.created_at,Event.id).limit(100))).scalars().all()
    values=[{'id':str(r.id),'job_id':str(r.job_id),'attempt_id':str(r.attempt_token) if r.attempt_token else None,'attempt':r.attempt_index,'state':r.state,'reason':r.reason,'created_at':r.created_at.isoformat()} for r in rows]
    return Response(content=canonical(values),media_type='application/json',headers={'Cache-Control':'no-store'})
