"""Opaque short-lived bridge grants. No cloud credential goes to loopback."""
import base64,hashlib,hmac,json
from datetime import datetime,timedelta,timezone
from functools import lru_cache
from typing import Literal
from uuid import UUID,uuid4
from pydantic import Field,model_validator,field_validator
from pydantic_settings import BaseSettings,SettingsConfigDict
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from fastapi.routing import APIRoute
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select,text
from sqlalchemy.exc import DBAPIError
from app.auth.dependencies import AuthActor,get_auth_actor,bearer_scheme
from app.auth.security import decode_access_token
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User,Employee,PosSession,BusinessSession,EmployeeDeviceAccess,Device,PrintJob,PrinterStation
from app.models.desktop_print_grant import DesktopPrintGrant as Grant
from app.employees.service import EmployeeService
from app.printing.service import PrintingService,permit,digest as claim_digest
from app.printing.schema import ClaimInput
from app.workflows.core import WorkflowService,atomic
from app.workflows.schema import Strict
from app.workflows.documents import canonical,digest

UTC=timezone.utc
class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_prefix='DESKTOP_PRINT_',extra='ignore')
    mode:Literal['disabled','grant']='disabled'
    pos_origin:str='https://pos.apexpos.cloud'
    @field_validator('pos_origin')
    @classmethod
    def valid_origin(cls,value):
        from urllib.parse import urlsplit
        u=urlsplit(value)
        if u.scheme!='https' or not u.netloc or u.username or u.password or u.path or u.query or u.fragment:raise ValueError('Use an exact HTTPS POS origin')
        return value
@lru_cache
def settings():return Settings()
def enabled():
    if settings().mode!='grant':raise HTTPException(503,'Desktop print bridge is not commissioned')
def secret_for(row):
    raw=hmac.new(get_settings().jwt_secret.encode(),('apexpos:desktop-print-grant:v1:'+str(row.request_id)+':'+str(row.id)).encode(),hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')
def token_hash(value):return hashlib.sha256(value.encode()).hexdigest()
def invalid():raise HTTPException(401,'Desktop print grant is invalid, expired or no longer authorized')

class IssueInput(Strict):
    contract_version:Literal['desktop-print-grant-v1']
    request_id:UUID
    company_id:UUID
    branch_id:UUID
    device_id:UUID
    assignment_revision:int=Field(gt=0,strict=True)
    pairing_id:UUID
    purpose:Literal['enumerate','select','print','status']
    job_id:UUID|None=None
    claim_token:str|None=Field(default=None,min_length=32,max_length=120)
    payload_hash:str|None=Field(default=None,pattern=r'^[a-f0-9]{64}$')
    output_sha256:str|None=Field(default=None,pattern=r'^[a-f0-9]{64}$')
    output_bytes:int|None=Field(default=None,strict=True,ge=1,le=2*1024*1024)
    printer_id:str|None=Field(default=None,pattern=r'^[a-f0-9]{64}$')
    @model_validator(mode='after')
    def bound_print(self):
        fields=[self.claim_token,self.payload_hash,self.output_sha256,self.output_bytes,self.printer_id]
        if self.purpose=='print' and (self.job_id is None or any(value is None for value in fields)):raise ValueError('Print grant requires its exact original job/claim/output/queue')
        if self.purpose!='print' and any(value is not None for value in fields):raise ValueError('Nonprint grant cannot carry print authority')
        if (self.purpose=='status')!=(self.job_id is not None) and self.purpose!='print':raise ValueError('Only status/print grants refer to a job')
        return self
class RedeemInput(Strict):
    contract_version:Literal['desktop-print-redeem-v1']
    grant_id:UUID
    token:str=Field(pattern=r'^[A-Za-z0-9_-]{43}$')
    pairing_id:UUID
    origin:str=Field(max_length=200)
    attempt_id:UUID


def credential_expiry(actor,credential):
    if actor.pos_session:return actor.pos_session.expires_at
    try:
        payload=decode_access_token(credential);return datetime.fromtimestamp(payload['exp'],UTC)
    except Exception:invalid()

async def actor_snapshot(db,actor,company,branch):
    proof=await WorkflowService(db,actor).current_context(company,branch)
    if type(actor.authenticated_session_version) is not int:invalid()
    return {'actor_type':actor.actor_type,'actor_id':str(proof['actor_id']),'role':actor.role,'session_version':actor.authenticated_session_version,'actor_device_id':str(proof['device_id']) if proof['device_id'] else None,'actor_assignment_revision':proof['assignment_revision'],'pos_session_id':str(actor.pos_session.id) if actor.pos_session else None,'pos_token_hash':actor.pos_session.token_hash if actor.pos_session else None,'business_session_id':str(actor.business_session_id) if actor.business_session_id else None}

async def restore_actor(db,row):
    """Revalidate recorded original authority; never synthesize a reusable JWT."""
    p=row.actor_snapshot;now=datetime.now(UTC)
    keys={'actor_type','actor_id','role','session_version','actor_device_id','actor_assignment_revision','pos_session_id','pos_token_hash','business_session_id'}
    if not isinstance(p,dict) or set(p)!=keys or type(p.get('session_version')) is not int or not isinstance(p.get('role'),str):invalid()
    try:
        UUID(p['actor_id'])
        for key in ['actor_device_id','pos_session_id','business_session_id']:
            if p[key] is not None:UUID(p[key])
    except (ValueError,TypeError,AttributeError):invalid()
    if p['actor_assignment_revision'] is not None and type(p['actor_assignment_revision']) is not int:invalid()
    if p['pos_token_hash'] is not None and (not isinstance(p['pos_token_hash'],str) or len(p['pos_token_hash'])!=64):invalid()
    if p['actor_type']=='user':
        user=(await db.execute(select(User).where(User.id==UUID(p['actor_id'])).execution_options(populate_existing=True))).scalar_one_or_none()
        if not user or not user.active or user.deleted or user.company_id!=row.company_id or user.role not in {'owner','administrator'} or user.role!=p['role'] or user.session_version!=p['session_version']:invalid()
        sid=UUID(p['business_session_id']) if p['business_session_id'] else None
        if sid:
            managed=(await db.execute(select(BusinessSession).where(BusinessSession.id==sid).execution_options(populate_existing=True))).scalar_one_or_none()
            if not managed or managed.user_id!=user.id or managed.company_id!=row.company_id or managed.audience!='backoffice' or managed.session_version!=p['session_version'] or managed.revoked_at or managed.expires_at<=now:invalid()
        actor=AuthActor('user',row.company_id,user.role,user=user,business_session_id=sid,authenticated_session_version=p['session_version'])
    elif p['actor_type']=='employee':
        employee=(await db.execute(select(Employee).where(Employee.id==UUID(p['actor_id'])).execution_options(populate_existing=True))).scalar_one_or_none()
        if not employee or not employee.active or employee.deleted or employee.company_id!=row.company_id or employee.role!=p['role'] or employee.session_version!=p['session_version']:invalid()
        session=None
        if p['pos_session_id']:
            session=(await db.execute(select(PosSession).where(PosSession.id==UUID(p['pos_session_id'])).execution_options(populate_existing=True))).scalar_one_or_none()
            if not session or session.employee_id!=employee.id or session.company_id!=row.company_id or session.session_version!=p['session_version'] or session.token_hash!=p['pos_token_hash'] or session.revoked_at or session.expires_at<=now:invalid()
        if employee.device_restricted:
            if not session or not (await db.execute(select(EmployeeDeviceAccess.id).where(EmployeeDeviceAccess.employee_id==employee.id,EmployeeDeviceAccess.device_id==session.device_id))).first():invalid()
        actor=AuthActor('employee',row.company_id,employee.role,employee=employee,permissions=await EmployeeService.effective_permissions(employee,db),pos_session=session,authenticated_session_version=p['session_version'])
    else:invalid()
    if await actor_snapshot(db,actor,row.company_id,row.branch_id)!=p:invalid()
    return actor

class Authority:
    def __init__(self,db,actor=None):self.db,self.actor=db,actor
    async def target(self,data):
        await WorkflowService(self.db,self.actor).current_context(data.company_id,data.branch_id)
        device=(await self.db.execute(select(Device).where(Device.id==data.device_id).execution_options(populate_existing=True))).scalar_one_or_none()
        if not device or device.company_id!=data.company_id or device.branch_id!=data.branch_id or not device.active or device.deleted or device.removed_at or device.deactivated_at or device.assignment_revision!=data.assignment_revision:raise HTTPException(403,'Original bridge register assignment is no longer authorized')
        await WorkflowService(self.db,self.actor).branch(data.company_id,data.branch_id)
        return device
    async def printing(self,data,claim_hash=None):
        svc=PrintingService(self.db,self.actor)
        if data.purpose in {'enumerate','select'}:permit(self.actor,'printers_manage');return None
        # Refresh before original service permission/integrity checks: a caller may
        # have loaded these objects before another transaction changed authority.
        await self.db.execute(select(PrintJob).where(PrintJob.id==data.job_id).execution_options(populate_existing=True).with_for_update())
        job=await svc.job(data.job_id)
        await self.db.execute(select(PrinterStation).where(PrinterStation.id==job.station_id).execution_options(populate_existing=True))
        station=await svc.station(job.station_id)
        if (data.purpose=='print' and not station.active) or (station.company_id,station.branch_id,station.device_id)!=(data.company_id,data.branch_id,data.device_id):raise HTTPException(403,'Original bridge job belongs to another station/register')
        if data.purpose=='status' and data.payload_hash is not None and data.payload_hash!=job.payload_hash:raise HTTPException(409,'Original print source changed')
        if data.purpose=='print':
            if job.status!='sending' or job.claim_hash!=(claim_hash if claim_hash is not None else data.claim_hash):raise HTTPException(409,'Original print claim is no longer current; retain it for review')
            printer=job.payload['printer']
            if job.payload_hash!=data.payload_hash or printer['transport']!='system' or printer['address']!='desktop:'+data.printer_id:raise HTTPException(409,'Original immutable print source/output queue differs')
        return job
    def output(self,row):return {'contract_version':'desktop-print-grant-v1','grant_id':str(row.id),'token':secret_for(row),'expires_at':row.expires_at.isoformat(),'purpose':row.purpose,'pairing_id':str(row.pairing_id)}
    @atomic
    async def issue(self,data,origin,credential_ends):
        enabled()
        if origin not in {settings().pos_origin,get_settings().backoffice_origin}:raise HTTPException(403,'An approved first-party origin is required')
        initial=await actor_snapshot(self.db,self.actor,data.company_id,data.branch_id);await self.target(data)
        body_sha=digest(canonical(data.model_dump(mode='json')))
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'desktop-print-issue:'+str(data.request_id)})
        old=(await self.db.execute(select(Grant).where(Grant.request_id==data.request_id).with_for_update())).scalar_one_or_none()
        if old:
            if old.request_sha256!=body_sha or old.origin!=origin or old.actor_snapshot!=await actor_snapshot(self.db,self.actor,data.company_id,data.branch_id):raise HTTPException(403,'Original desktop print grant belongs to different authority/input')
            if old.expires_at<=datetime.now(UTC):invalid()
            await self.target(old);await self.printing(old);await self.target(old)
            await restore_actor(self.db,old)
            if old.expires_at<=datetime.now(UTC) or old.credential_expires_at<=datetime.now(UTC):invalid()
            return self.output(old)
        # All revocations/context changes while the issue lock waited are checked.
        if await actor_snapshot(self.db,self.actor,data.company_id,data.branch_id)!=initial:raise HTTPException(403,'Desktop print authority changed while waiting')
        bound_claim=claim_digest(data.claim_token) if data.claim_token else None
        job=await self.printing(data,bound_claim)
        if data.purpose=='print' and (await self.db.execute(select(Grant.id).where(Grant.job_id==data.job_id,Grant.claim_hash==bound_claim,Grant.purpose=='print'))).first():raise HTTPException(409,'Original print attempt already has a bridge grant; recover its original request')
        now=datetime.now(UTC);ends=min(now+timedelta(seconds=30),credential_ends)
        if ends<=now:invalid()
        row=Grant(id=uuid4(),request_id=data.request_id,request_sha256=body_sha,company_id=data.company_id,branch_id=data.branch_id,device_id=data.device_id,assignment_revision=data.assignment_revision,pairing_id=data.pairing_id,origin=origin,purpose=data.purpose,actor_snapshot=initial,credential_expires_at=credential_ends,job_id=data.job_id,station_id=job.station_id if job else None,claim_hash=bound_claim,payload_hash=job.payload_hash if job else None,output_sha256=data.output_sha256,output_bytes=data.output_bytes,printer_id=data.printer_id,expires_at=ends,created_at=now,token_hash='')
        row.token_hash=token_hash(secret_for(row));self.db.add(row)
        if await actor_snapshot(self.db,self.actor,data.company_id,data.branch_id)!=initial:raise HTTPException(403,'Desktop print authority changed before issue')
        await restore_actor(self.db,row);await self.target(row)
        if row.expires_at<=datetime.now(UTC):invalid()
        await self.db.commit();return self.output(row)
    @atomic
    async def redeem(self,data):
        enabled();row=(await self.db.execute(select(Grant).where(Grant.id==data.grant_id).with_for_update())).scalar_one_or_none();now=datetime.now(UTC)
        if not row or not hmac.compare_digest(row.token_hash,token_hash(data.token)) or row.expires_at<=now or row.credential_expires_at<=now or row.pairing_id!=data.pairing_id or row.origin!=data.origin:invalid()
        self.actor=await restore_actor(self.db,row);await self.target(row);await self.printing(row)
        sha=digest(canonical(data.model_dump(mode='json',exclude={'token'})))
        if row.redeemed_at:
            if row.redemption_sha256!=sha or row.attempt_id!=data.attempt_id:raise HTTPException(409,'Original grant was redeemed for another attempt; do not resubmit')
        else:row.redeemed_at=now;row.redemption_sha256=sha;row.attempt_id=data.attempt_id
        await restore_actor(self.db,row);await self.target(row)
        if row.expires_at<=datetime.now(UTC) or row.credential_expires_at<=datetime.now(UTC):invalid()
        await self.db.commit()
        return {'contract_version':'desktop-print-authority-v1','grant_id':str(row.id),'attempt_id':str(row.attempt_id),'purpose':row.purpose,'company_id':str(row.company_id),'branch_id':str(row.branch_id),'device_id':str(row.device_id),'assignment_revision':row.assignment_revision,'pairing_id':str(row.pairing_id),'origin':row.origin,'job_id':str(row.job_id) if row.job_id else None,'claim_hash':row.claim_hash,'payload_hash':row.payload_hash,'output_sha256':row.output_sha256,'output_bytes':row.output_bytes,'printer_id':row.printer_id,'expires_at':row.expires_at.isoformat(),'physical_output_confirmed':False}

class BoundedAuthorityRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def bounded(request):
            chunks=[];total=0
            async for chunk in request.stream():
                total+=len(chunk)
                if total>16384:raise HTTPException(413,'Desktop authority envelope exceeds its resource bound')
                chunks.append(chunk)
            request._body=b''.join(chunks);return await handler(request)
        return bounded
router=APIRouter(prefix='/printing/desktop',route_class=BoundedAuthorityRoute,tags=['One-attempt desktop bridge authority'])
async def run(call):
    try:return Response(json.dumps(await call,sort_keys=True,separators=(',',':')),media_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    except DBAPIError as error:
        if getattr(error.orig,'sqlstate',None) in ['P0001','23505','23514']:raise HTTPException(409,'Original desktop print grant/source conflicts; retain the original attempt') from None
        raise
@router.post('/grants')
async def issue(data:IssueInput,request:Request,db=Depends(get_db),actor=Depends(get_auth_actor),credentials=Depends(bearer_scheme)):
    return await run(Authority(db,actor).issue(data,request.headers.get('origin',''),credential_expiry(actor,credentials.credentials)))
@router.post('/redeem')
async def redeem(data:RedeemInput,db=Depends(get_db)):return await run(Authority(db).redeem(data))

@router.get('/jobs/{job_id}')
async def original_job(job_id:UUID,db=Depends(get_db),actor=Depends(get_auth_actor)):
    # Exact original source discovery has no 100-row history truncation and no
    # authority to claim, rerender, redirect or submit an output.
    from types import SimpleNamespace
    enabled();svc=PrintingService(db,actor);job=await svc.job(job_id)
    station=await svc.station(job.station_id)
    proof=await actor_snapshot(db,actor,job.company_id,station.branch_id)
    await restore_actor(db,SimpleNamespace(actor_snapshot=proof,company_id=job.company_id,branch_id=station.branch_id))
    return Response(json.dumps(jsonable_encoder(svc.job_out(job)),sort_keys=True,separators=(',',':')),media_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
