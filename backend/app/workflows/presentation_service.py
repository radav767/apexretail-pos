"""Numbered immutable business copies; does not issue accounting/stock commands."""
from uuid import uuid4
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select,text
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord,Sale
from .core import WorkflowService,atomic
from .documents import canonical,digest,render
from .presentation_schema import PresentationInput
from .presentation_sources import sale_presentation

class PresentationService(WorkflowService):
    async def authority(self,data):
        await self.current_context(data.company_id)
        if data.source_kind=='dispatch_transition':
            raise HTTPException(503,'Delivery-note source qualification is pending; no document or delivery is recorded')
        source=(await self.db.execute(select(Sale).where(Sale.id==data.source_id,Sale.company_id==data.company_id))).scalar_one_or_none()
        if not source or bool(source.original_sale_id)!=(data.source_kind=='refund'):raise HTTPException(404,'Matching original business-document source not found')
        self.document_authority(data.company_id,'sale');proof=await self.current_context(data.company_id,source.branch_id)
        return source.branch_id,proof
    @atomic
    async def create(self,data):
        branch,initial=await self.authority(data)
        old,proof=await self.begin(data,'document_presentation',branch,license_required=False)
        current_branch,current=await self.authority(data)
        if old:return old
        if current_branch!=branch or current!=proof:raise HTTPException(409,'Original business-document identity or register changed')
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'business-document-source:{data.company_id}:{data.purpose}:{data.source_id}'})
        current_branch,current=await self.authority(data)
        if current_branch!=branch or current!=proof:raise HTTPException(409,'Original business-document identity or register changed')
        existing=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='document',WorkflowRecord.payload['presentation_purpose'].as_string()==data.purpose,WorkflowRecord.payload['source_id'].as_string()==str(data.source_id)).limit(1))).scalar_one_or_none()
        if existing:return await self.finish(data,'document_presentation',existing,proof)
        template=await self.record(data.company_id,data.template_id,'template')
        if template.branch_id and template.branch_id!=branch:raise HTTPException(403,'Template is assigned to another branch')
        branch,snapshot=await sale_presentation(self.db,data.company_id,data.source_id,data.purpose)
        html=render(template.payload,snapshot)
        if len(html.encode('utf8'))>2_000_000:raise HTTPException(413,'Document exceeds safe rendering size')
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=branch,kind='document',state='rendered',payload={'presentation_contract':'business-document-copy-v1','presentation_purpose':data.purpose,'business_reference':snapshot['identity'],'renderer_version':7,'template_snapshot':template.payload,'template_id':str(template.id),'template_digest':template.payload['template_digest'],'template_version':template.payload['document_version'],'source_kind':'sale','source_id':str(data.source_id),'source_snapshot':snapshot,'source_digest':digest(canonical(snapshot)),'html':html,'content_digest':digest(html)})
        self.db.add(row);return await self.finish(data,'document_presentation',row,proof)

router=APIRouter(prefix='/inventory/workflows/business-documents',tags=['Immutable original business copies'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return PresentationService(db,actor)
@router.post('')
async def create(data:PresentationInput,svc=Depends(service)):
    return Response(canonical(await svc.create(data)),media_type='application/json',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
