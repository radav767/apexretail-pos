"""Separately versioned designer publication; no legacy body coercion."""
from uuid import uuid4,UUID
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord
from .documents import DocumentService,canonical,digest
from .core import atomic
from .design_schema import DesignInput
from .design import style_snapshot,LAYOUT_VERSION

class DesignService(DocumentService):
    @atomic
    async def publish_design(self,data):
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        if data.branch_id:await self.branch(data.company_id,data.branch_id)
        old,proof=await self.begin(data,'template_design_publish',data.branch_id)
        current=await self.current_context(data.company_id,data.branch_id)
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        if old:return old
        if current!=proof:raise HTTPException(409,'Document designer register or identity changed')
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        if data.branch_id:await self.branch(data.company_id,data.branch_id)
        previous=await self.record(data.company_id,data.previous_id,'template',True) if data.previous_id else None
        if previous and previous.branch_id!=data.branch_id:raise HTTPException(409,'Template version branch cannot change')
        if previous:
            newer=(await self.db.execute(select(WorkflowRecord.id).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='template',WorkflowRecord.payload['previous_id'].as_string()==str(previous.id)).limit(1))).first()
            if newer:raise HTTPException(409,'Template version changed; use the latest version')
        current=await self.current_context(data.company_id,data.branch_id)
        self.authorize(data.company_id,'business_settings_manage',owner=True)
        if current!=proof:raise HTTPException(409,'Document designer register or identity changed')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(self.db,data.company_id)
        record_id=uuid4()
        payload={'family_id':previous.payload['family_id'] if previous else str(record_id),'document_version':previous.payload['document_version']+1 if previous else 1,'previous_id':str(previous.id) if previous else None,'paper':data.paper,'blocks':[b.model_dump() for b in data.blocks],'layout_version':LAYOUT_VERSION,'style':style_snapshot(data.style)}
        kinds=[block['kind'] for block in payload['blocks']]
        if kinds.count('logo')>1 or any(kinds.count(kind)>1 for kind in ('items','totals','tax')):raise HTTPException(422,'Only one logo/items/totals/tax block is allowed')
        for block in payload['blocks']:
            if block['kind']=='logo':
                from .media import MediaService
                if block['width_mm']>min({'58mm':50,'80mm':72,'A4':80}[data.paper],{'58mm':58,'80mm':80,'A4':210}[data.paper]-2*data.style.margin_mm):raise HTTPException(422,'Logo width exceeds safe paper width')
                block['media_id']=str(block['media_id'])
                payload.setdefault('media',{})[block['media_id']]=await MediaService(self.db,self.actor).asset(data.company_id,UUID(block['media_id']),data.branch_id)
        payload['template_digest']=digest(canonical(payload))
        row=WorkflowRecord(id=record_id,company_id=data.company_id,branch_id=data.branch_id,kind='template',state='published',payload=payload)
        self.db.add(row);return await self.finish(data,'template_design_publish',row,proof)

router=APIRouter(prefix='/inventory/workflows/designs',tags=['Bounded document designer'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return DesignService(db,actor)
@router.post('')
async def publish(data:DesignInput,svc=Depends(service)):
    return Response(canonical(await svc.publish_design(data)),media_type='application/json',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
