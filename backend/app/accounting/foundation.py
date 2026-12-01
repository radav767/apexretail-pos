"""Prepared original receipt evidence only; no vendor protocol/submission claims."""
import json
from datetime import datetime,timezone
from functools import lru_cache
from typing import Literal
from uuid import UUID,uuid4
from pydantic import Field,model_validator
from pydantic_settings import BaseSettings,SettingsConfigDict
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from fastapi.routing import APIRoute
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord,BusinessSession
from app.models.accounting_foundation import AccountingMappingVersion as Mapping,AccountingOutboxIntent as Intent
from app.workflows.core import WorkflowService,atomic
from app.workflows.schema import Strict,Command
from app.workflows.documents import canonical,digest
from app.printing.service import permit
from app.subscriptions.write_policy import require_new_write

class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_prefix='ACCOUNTING_',extra='ignore')
    preparation_mode:Literal['disabled','prepare']='disabled'
@lru_cache
def settings():return Settings()
def enabled():
    if settings().preparation_mode!='prepare':raise HTTPException(503,'Accounting preparation is disabled; vendor posting remains unavailable')
class MappingRow(Strict):
    measure:Literal['billed','subtotal','tax','discount']
    account_id:str=Field(min_length=1,max_length=120)
    tax_code:str|None=Field(default=None,min_length=1,max_length=120)
class MappingInput(Command):
    contract_version:Literal['accounting-mapping-v1']
    branch_id:UUID
    target_key:str=Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
    target_label:str=Field(min_length=1,max_length=160)
    mappings:list[MappingRow]=Field(min_length=1,max_length=4)
    @model_validator(mode='after')
    def unique(self):
        if len({r.measure for r in self.mappings})!=len(self.mappings):raise ValueError('Accounting measures must be distinct')
        return self
class PrepareInput(Command):
    contract_version:Literal['accounting-intent-v1']
    branch_id:UUID
    mapping_id:UUID
    source_sale_id:UUID
    expected_source_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')

SOURCE_SQL=text("""SELECT jsonb_build_object('source_id',s.id::text,'original_sale_id',s.original_sale_id::text,'branch_id',s.branch_id::text,'shift_id',s.shift_id::text,'occurred_at',s.created_at,'receipt_number',s.receipt_number,'kind',CASE WHEN s.original_sale_id IS NULL THEN 'sale' ELSE 'refund' END,'base_code',s.base_currency_code,'subtotal',s.subtotal_amount::text,'tax',s.tax_amount::text,'billed',s.total_amount::text,'discount',s.discount_amount::text) FROM sales s WHERE s.id=:sale AND s.company_id=:company AND s.branch_id=:branch AND s.status IN ('completed','refunded') FOR SHARE OF s""")

class AccountingService(WorkflowService):
    async def current_context(self,company,branch=None):
        proof=await super().current_context(company,branch)
        if self.actor.business_session_id:
            session=(await self.db.execute(select(BusinessSession).where(BusinessSession.id==self.actor.business_session_id).execution_options(populate_existing=True))).scalar_one_or_none()
            if not session or not self.actor.user or session.user_id!=self.actor.user.id or session.company_id!=company or session.session_version!=self.actor.authenticated_session_version or session.audience!='backoffice' or session.revoked_at is not None or session.expires_at<=datetime.now(timezone.utc):raise HTTPException(401,'Business session is no longer valid')
        return proof
    def permission(self,company):self.authorize(company,owner=True);permit(self.actor,'revenue_view')
    async def refresh_authority(self,data,proof=None):
        fresh=await self.current_context(data.company_id,data.branch_id);self.permission(data.company_id);await require_new_write(self.db,data.company_id);enabled()
        if proof is not None and fresh!=proof:raise HTTPException(403,'Accounting authority/register changed; retain the original request')
    async def source(self,data):
        mapping=await self.db.get(Mapping,data.mapping_id)
        if not mapping or mapping.company_id!=data.company_id or mapping.branch_id!=data.branch_id:raise HTTPException(404,'Original scoped mapping not found')
        source=(await self.db.execute(SOURCE_SQL,{'sale':data.source_sale_id,'company':data.company_id,'branch':data.branch_id})).scalar_one_or_none()
        if source is None:raise HTTPException(404,'Original scoped completed sale/refund receipt not found')
        raw=canonical(source);return mapping,source,raw,digest(raw)
    @atomic
    async def publish(self,data):
        self.permission(data.company_id);old,proof=await self.begin(data,'accounting_mapping',data.branch_id);self.permission(data.company_id)
        if old:return old
        enabled();await self.branch(data.company_id,data.branch_id)
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'accounting-map:'+str(data.company_id)+':'+data.target_key})
        version=(await self.db.execute(select(func.coalesce(func.max(Mapping.mapping_version),0)).where(Mapping.company_id==data.company_id,Mapping.target_key==data.target_key))).scalar_one()+1
        await self.refresh_authority(data,proof)
        payload={'contract_version':'accounting-mapping-v1','target_key':data.target_key,'target_label':data.target_label,'mapping_version':version,'mappings':[r.model_dump(mode='json') for r in data.mappings],'vendor_verified':False,'adapter_available':False,'scope':'operator mapping identifiers; not a vendor-verified account/tax mapping'}
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='accounting_mapping',state='published',payload=payload);self.db.add(row);await self.db.flush([row]);self.db.add(Mapping(id=row.id,company_id=data.company_id,branch_id=data.branch_id,target_key=data.target_key,mapping_version=version,payload=payload))
        return await self.finish(data,'accounting_mapping',row,proof)
    async def review(self,data):
        try:
            await self.refresh_authority(data);await self.branch(data.company_id,data.branch_id);mapping,source,raw,sha=await self.source(data);await self.refresh_authority(data)
            return {'review_only':True,'reserves_nothing':True,'expected_source_sha256':sha,'source':source,'mapping_id':str(mapping.id),'target_key':mapping.target_key,'submitted':False,'provider_confirmed':False,'payment_moved':False,'scope':'original receipt evidence; not payment/collection/debt/FX journal or vendor posting'}
        finally:await self.db.rollback()
    @atomic
    async def prepare(self,data):
        self.permission(data.company_id);old,proof=await self.begin(data,'accounting_intent',data.branch_id);self.permission(data.company_id)
        if old:return old
        enabled();await self.branch(data.company_id,data.branch_id)
        mapping=await self.db.get(Mapping,data.mapping_id)
        if not mapping or mapping.company_id!=data.company_id or mapping.branch_id!=data.branch_id:raise HTTPException(404,'Original scoped mapping not found')
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'accounting-source:'+str(data.company_id)+':'+mapping.target_key+':'+str(data.source_sale_id)})
        if (await self.db.execute(select(Intent.id).where(Intent.company_id==data.company_id,Intent.target_key==mapping.target_key,Intent.source_sale_id==data.source_sale_id))).first():raise HTTPException(409,'Original source already has a prepared intent; recover its original request')
        mapping,source,raw,sha=await self.source(data);await self.refresh_authority(data,proof)
        if data.expected_source_sha256!=sha:raise HTTPException(409,'Original source snapshot changed; review the retained request')
        payload={'contract_version':'accounting-intent-v1','mapping_id':str(mapping.id),'target_key':mapping.target_key,'source_kind':'receipt_evidence','source_sha256':sha,'source':source,'submitted':False,'provider_confirmed':False,'payment_moved':False,'scope':'prepared original receipt evidence only; no external accounting, cash or provider action'}
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='accounting_intent',state='prepared',payload=payload);self.db.add(row);await self.db.flush([row]);self.db.add(Intent(id=row.id,company_id=data.company_id,branch_id=data.branch_id,mapping_id=mapping.id,target_key=mapping.target_key,source_sale_id=data.source_sale_id,source_kind='receipt_evidence',source_json=raw,source_sha256=sha,status='prepared'))
        return await self.finish(data,'accounting_intent',row,proof)
    async def records(self,company,branch,kind,limit,offset):
        await self.current_context(company,branch);self.permission(company)
        rows=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==company,WorkflowRecord.branch_id==branch,WorkflowRecord.kind==kind).order_by(WorkflowRecord.created_at.desc(),WorkflowRecord.id).limit(limit).offset(offset))).scalars().all();return [self.view(row) for row in rows]

async def guarded(call):
    try:return Response(json.dumps(await call,sort_keys=True,separators=(',',':'),ensure_ascii=True),media_type='application/json')
    except DBAPIError as error:
        if getattr(error.orig,'sqlstate',None) in ['P0001','23505','23514']:raise HTTPException(409,'Original accounting preparation source or immutable proof conflicts; nothing submitted') from None
        raise
class BoundedPreparationRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def bounded(request):
            chunks=[];total=0
            async for chunk in request.stream():
                total+=len(chunk)
                if total>16384:raise HTTPException(413,'Accounting preparation request exceeds its bounded envelope')
                chunks.append(chunk)
            request._body=b''.join(chunks);return await handler(request)
        return bounded
router=APIRouter(prefix='/accounting/preparation',route_class=BoundedPreparationRoute,tags=['Unsubmitted accounting evidence'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return AccountingService(db,actor)
@router.post('/mappings')
async def mapping(data:MappingInput,svc=Depends(service)):return await guarded(svc.publish(data))
@router.post('/intents/review')
async def review(data:PrepareInput,svc=Depends(service)):return await guarded(svc.review(data))
@router.post('/intents')
async def prepare(data:PrepareInput,svc=Depends(service)):return await guarded(svc.prepare(data))
@router.get('/{company_id}/{kind}')
async def read(company_id:UUID,kind:Literal['accounting_mapping','accounting_intent'],branch_id:UUID,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),svc=Depends(service)):return await svc.records(company_id,branch_id,kind,limit,offset)
