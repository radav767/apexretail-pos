from datetime import datetime,timezone
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL
from fastapi import HTTPException
from sqlalchemy import select,text
from app.models import WorkflowRecord,WorkflowCommand,CompanySubscription
from app.workflows.core import WorkflowService,atomic
from app.subscriptions.write_policy import require_new_write
from .domain import advance,allocation
from .sources import source
from .mode import require_posting

KIND='dispatch'
POLICY='dispatch_policy'

def policy_id(company):return uuid5(NAMESPACE_URL,'apexpos:dispatch-policy-v1:'+str(company))

class DispatchService(WorkflowService):
    def allowed(self,company):self.authorize(company,'dispatch_manage')
    async def grant(self,company):
        terms=(await self.db.execute(select(CompanySubscription.commercial_terms).where(CompanySubscription.company_id==company))).scalar_one_or_none()
        if not isinstance(terms,dict) or terms.get('features',{}).get('dispatch') is not True:raise HTTPException(403,'Explicit dispatch subscription grant is required')
    async def enabled(self,company):
        await self.grant(company)
        policy=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.id==policy_id(company)).execution_options(populate_existing=True))).scalar_one_or_none()
        if not policy or policy.kind!=POLICY or policy.company_id!=company or policy.payload.get('enabled') is not True:raise HTTPException(403,'Dispatch is not enabled for this business')
    async def availability(self,company):
        await self.current_context(company);self.allowed(company)
        granted=True
        try:await self.grant(company)
        except HTTPException:granted=False
        row=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.id==policy_id(company)).execution_options(populate_existing=True))).scalar_one_or_none()
        business=bool(row and row.kind==POLICY and row.company_id==company and row.payload.get('enabled') is True)
        query=select(WorkflowRecord.id).where(WorkflowRecord.company_id==company,WorkflowRecord.kind==KIND)
        if self.actor.employee:query=query.where(WorkflowRecord.branch_id==self.actor.employee.branch_id)
        historical=(await self.db.execute(query.limit(1))).first() is not None
        qualified=True
        try:require_posting();await require_new_write(self.db,company)
        except HTTPException:qualified=False
        return {'contract_version':'dispatch-v1','business_enabled':business,'explicit_entitlement':granted,'posting_available':qualified and business and granted,'historical_evidence':historical,'provider_tracking_configured':False}
    async def policy(self,company):
        await self.current_context(company);self.authorize(company,'business_settings_manage',owner=True)
        row=await self.db.get(WorkflowRecord,policy_id(company))
        return self.view(row) if row else {'contract_version':'dispatch-v1','enabled':False,'version':0}
    @atomic
    async def configure(self,data):
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        id=policy_id(data.company_id);old,proof=await self.begin(data,POLICY,record_id=id)
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        if old:return old
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'dispatch-policy:'+str(id)})
        fresh=await self.current_context(data.company_id);self.authorize(data.company_id,'business_settings_manage',owner=True)
        if proof!=fresh:raise HTTPException(403,'Dispatch configuration actor/register changed')
        await require_new_write(self.db,data.company_id)
        if data.enabled:await self.grant(data.company_id)
        row=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.id==id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if (row.version if row else 0)!=data.version:raise HTTPException(409,'Dispatch configuration changed')
        if row:row.version+=1;row.payload={'contract_version':'dispatch-v1','enabled':data.enabled}
        else:row=WorkflowRecord(id=id,company_id=data.company_id,kind=POLICY,state='configured',version=1,payload={'contract_version':'dispatch-v1','enabled':data.enabled});self.db.add(row)
        return await self.finish(data,POLICY,row,proof)
    async def source_lock(self,company,kind,id):
        # Transfer proofs have no mutable parent; this key serializes its capacity.
        # Sales additionally use the existing Sale FOR UPDATE refund mutex.
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'dispatch-source:{company}:{kind}:{id}'})
    async def inspect_source(self,company,branch,kind,id):
        await self.current_context(company,branch);self.allowed(company);await self.enabled(company)
        if kind not in {'sale','transfer'}:raise HTTPException(422,'Unknown source kind')
        return await source(self.db,company,branch,kind,id)
    @atomic
    async def create(self,data):
        self.allowed(data.company_id)
        old,proof=await self.begin(data,'dispatch_create',data.branch_id)
        self.allowed(data.company_id)
        if old:return old
        require_posting()
        await self.source_lock(data.company_id,data.source_kind,data.source_id)
        original=await source(self.db,data.company_id,data.branch_id,data.source_kind,data.source_id)
        await self.branch(data.company_id,data.branch_id)
        fresh=await self.current_context(data.company_id,data.branch_id);self.allowed(data.company_id)
        if fresh!=proof:raise HTTPException(403,'Original dispatch actor/register changed while waiting')
        require_posting()
        await require_new_write(self.db,data.company_id);await self.enabled(data.company_id)
        others=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind==KIND,WorkflowRecord.payload['source']['source_kind'].as_string()==data.source_kind,WorkflowRecord.payload['source']['source_id'].as_string()==str(data.source_id)))).scalars().all()
        lines=allocation(original,data.lines,others)
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind=KIND,state='draft',version=1,payload={'contract_version':'dispatch-v1','source':original,'lines':lines,'notes':data.notes,'stock_owner':'original_'+data.source_kind,'moves_stock':False})
        self.db.add(row);return await self.finish(data,'dispatch_create',row,proof)
    @atomic
    async def transition(self,id,data):
        self.allowed(data.company_id)
        initial=await self.record(data.company_id,id,KIND)
        old,proof=await self.begin(data,'dispatch_'+data.action,initial.branch_id,id)
        self.allowed(data.company_id)
        if old:return old
        if data.action!='cancel':require_posting()
        original=initial.payload['source']
        await self.source_lock(data.company_id,original['source_kind'],original['source_id'])
        current=await source(self.db,data.company_id,initial.branch_id,original['source_kind'],UUID(original['source_id']))
        row=await self.record(data.company_id,id,KIND,lock=True)
        fresh=await self.current_context(data.company_id,row.branch_id);self.allowed(data.company_id)
        if fresh!=proof:raise HTTPException(403,'Original dispatch actor/register changed while waiting')
        await require_new_write(self.db,data.company_id)
        # Recovery and cancellation remain possible after module disablement;
        # cancellation still requires an active canonical subscription.
        if data.action!='cancel':require_posting();await self.enabled(data.company_id)
        self.version(row,data,{'draft','picked','packed','assigned','dispatched','delivered','cancelled'})
        if current['ownership_digest']!=original['ownership_digest']:raise HTTPException(409,'Original source changed; fulfillment review is required')
        state,payload=advance(row.state,row.payload,data,datetime.now(timezone.utc).isoformat())
        row.state=state;row.payload=payload;row.version+=1
        return await self.finish(data,'dispatch_'+data.action,row,proof)
    async def get(self,company,id):
        await self.current_context(company);self.allowed(company)
        return self.view(await self.record(company,id,KIND))
    async def history(self,company,id,limit=50,offset=0):
        if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Dispatch page limit must be 1–100 with nonnegative offset')
        await self.get(company,id)
        rows=(await self.db.execute(select(WorkflowCommand).where(WorkflowCommand.company_id==company,WorkflowCommand.record_id==id).order_by(WorkflowCommand.result['version'].as_integer(),WorkflowCommand.request_id).limit(limit).offset(offset))).scalars()
        return [{'request_id':str(r.request_id),'kind':r.kind,'actor_type':r.actor_type,'actor_id':str(r.actor_id),'device_id':str(r.device_id) if r.device_id else None,'assignment_revision':r.assignment_revision,'recorded_at':r.created_at.isoformat(),'original_result':r.result} for r in rows]
    async def records(self,company,branch,limit=50,offset=0,state=None):
        if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Dispatch page limit must be 1–100 with nonnegative offset')
        await self.current_context(company,branch);self.allowed(company);await self.branch(company,branch)
        query=select(WorkflowRecord).where(WorkflowRecord.company_id==company,WorkflowRecord.branch_id==branch,WorkflowRecord.kind==KIND)
        if state:
            if state not in {'draft','picked','packed','assigned','dispatched','delivered','cancelled'}:raise HTTPException(422,'Unknown dispatch state')
            query=query.where(WorkflowRecord.state==state)
        return [self.view(r) for r in (await self.db.execute(query.order_by(WorkflowRecord.created_at.desc(),WorkflowRecord.id).limit(limit).offset(offset))).scalars()]
