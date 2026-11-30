"""Stock-neutral review/approval plans around unchanged original return commands."""
from uuid import UUID,uuid4
from decimal import Decimal
from fastapi import HTTPException,APIRouter,Depends
from sqlalchemy import select,text
from app.models import WorkflowRecord,WorkflowCommand,WorkflowCancellation
from app.sales.commands import fingerprint
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from .core import atomic
from .procurement import ProcurementService
from .schema import Command,SupplierReturnInput,ReviewInput,VersionCommand
from .purchase_terms import require_posting
from .documents import digest,canonical
from .supplier_ledger import response,guarded

class ReturnPlanInput(Command):
    branch_id:UUID
    po_id:UUID
    original:SupplierReturnInput

async def original_lock(db,request):
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-workflow:'+str(request)})

class ReturnPlanService(ProcurementService):
    def permission(self,company,owner=False):self.authorize(company,'inventory_adjust',owner=owner);self.costs(company)
    async def source(self,company,po_id,original,branch):
        po=await self.record(company,po_id,'po',True)
        if po.branch_id!=branch:raise HTTPException(403,'Original purchase branch differs')
        await self.branch(company,branch)
        receipt=await self.db.get(WorkflowCommand,original.receipt_id)
        if not receipt or receipt.company_id!=company or receipt.record_id!=po.id or receipt.kind!='po_receive':raise HTTPException(404,'Original received source not found')
        received=next((r for r in receipt.result['lines'] if r['line_id']==str(original.line_id)),None)
        if not received:raise HTTPException(404,'Original received line not found')
        used=sum((Decimal(cmd.result['quantity']) for cmd in await self.receipts(po,'supplier_return') if cmd.result['receipt_id']==str(original.receipt_id) and cmd.result['line_id']==str(original.line_id)),Decimal(0))
        if used+original.quantity>Decimal(received['quantity']):raise HTTPException(409,'Original received return budget changed; cancel and review a replacement')
        if not original.reason.strip():raise HTTPException(422,'Return reason is required')
        return po,receipt
    @atomic
    async def create(self,data):
        self.permission(data.company_id)
        old,proof=await self.begin(data,'return_plan_create',data.branch_id);self.permission(data.company_id)
        if old:return old
        require_posting()
        if data.original.company_id!=data.company_id or data.original.request_id==data.request_id:raise HTTPException(409,'Original return identity differs or reuses the draft identity')
        await original_lock(self.db,data.original.request_id)
        if await self.db.get(WorkflowCommand,data.original.request_id):raise HTTPException(409,'Original request already committed; recover its evidence')
        if await self.db.get(WorkflowCancellation,(data.original.request_id,data.company_id,self.actor.actor_type,proof['actor_id'])):raise HTTPException(409,'Original request is permanently cancelled')
        if (await self.db.execute(select(WorkflowRecord.id).where(WorkflowRecord.kind=='return_plan',WorkflowRecord.payload['original']['request_id'].as_string()==str(data.original.request_id)))).first():raise HTTPException(409,'Original request already has a return plan')
        po,receipt=await self.source(data.company_id,data.po_id,data.original,data.branch_id)
        if await self.current_context(data.company_id,data.branch_id)!=proof:raise HTTPException(403,'Draft authority/register changed while waiting')
        self.permission(data.company_id)
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='return_plan',state='draft',payload={'version':'supplier-return-plan-v1','po_id':str(po.id),'supplier_id':po.payload['supplier_id'],'original':data.original.model_dump(mode='json'),'original_hash':fingerprint(data.original),'receipt_digest':digest(canonical(receipt.result)),'stock_line':next(r for r in po.payload['lines'] if r['line_id']==str(data.original.line_id)),'draft_context':{**proof,'actor_id':str(proof['actor_id']),'device_id':str(proof['device_id']) if proof['device_id'] else None},'scope':'stock-neutral plan; not credit acknowledgement or payment'})
        self.db.add(row);return await self.finish(data,'return_plan_create',row,proof)
    @atomic
    async def transition(self,plan_id,data,action):
        self.permission(data.company_id,owner=action=='approve')
        old,proof=await self.begin(data,'return_plan_'+action,record_id=plan_id,license_required=action!='cancel');self.permission(data.company_id,owner=action=='approve')
        if old:return old
        if action!='cancel':require_posting()
        source=await self.record(data.company_id,plan_id,'return_plan')
        original=SupplierReturnInput(**source.payload['original'])
        if data.request_id==original.request_id:raise HTTPException(409,'Lifecycle transitions cannot consume the original stock-post identity')
        await original_lock(self.db,original.request_id)
        row=await self.record(data.company_id,plan_id,'return_plan',True)
        if await self.current_context(data.company_id,row.branch_id)!=proof:raise HTTPException(403,'Review authority/register changed while waiting')
        self.permission(data.company_id,owner=action=='approve')
        self.version(row,data,{'draft'} if action=='review' else {'reviewed'} if action=='approve' else {'draft','reviewed','approved'})
        if action in {'review','cancel'} and not data.reason.strip():raise HTTPException(422,'Review or cancellation reason is required')
        if action!='cancel':
            _,receipt=await self.source(data.company_id,UUID(row.payload['po_id']),original,row.branch_id)
            if digest(canonical(receipt.result))!=row.payload['receipt_digest']:raise HTTPException(409,'Original receipt evidence differs')
        else:
            context=row.payload['draft_context'];key=(original.request_id,data.company_id,context['actor_type'],UUID(context['actor_id']))
            if await self.db.get(WorkflowCommand,original.request_id):raise HTTPException(409,'Original return already posted; recover it')
            if not await self.db.get(WorkflowCancellation,key):self.db.add(WorkflowCancellation(request_id=original.request_id,company_id=data.company_id,actor_type=context['actor_type'],actor_id=UUID(context['actor_id']),reason=data.reason))
        row.state={'review':'reviewed','approve':'approved','cancel':'cancelled'}[action];row.version+=1
        return await self.finish(data,'return_plan_'+action,row,proof,{**self.view(row),**({'review_reason':data.reason} if action!='approve' else {})})

async def approved_plan(svc,po_id,data,proof):
    """Called only after original begin lock/replay, before existing stock owner."""
    require_posting()
    row=(await svc.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='return_plan',WorkflowRecord.payload['original']['request_id'].as_string()==str(data.request_id)).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if not row or row.state!='approved' or row.payload['po_id']!=str(po_id) or row.payload['original_hash']!=fingerprint(data):raise HTTPException(409,'New supplier returns require the approved plan for this exact original request')
    current={**proof,'actor_id':str(proof['actor_id']),'device_id':str(proof['device_id']) if proof['device_id'] else None}
    if current!=row.payload['draft_context']:raise HTTPException(403,'Post using the original drafting actor/register assignment')
    return row

router=APIRouter(prefix='/inventory/workflows/return-plans',tags=['Supplier return approval'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return ReturnPlanService(db,actor)
@router.post('')
async def create(data:ReturnPlanInput,svc=Depends(service)):return await guarded(svc.create(data))
@router.post('/{plan_id}/review')
async def review(plan_id:UUID,data:ReviewInput,svc=Depends(service)):return await guarded(svc.transition(plan_id,data,'review'))
@router.post('/{plan_id}/approve')
async def approve(plan_id:UUID,data:VersionCommand,svc=Depends(service)):return await guarded(svc.transition(plan_id,data,'approve'))
@router.post('/{plan_id}/cancel')
async def cancel(plan_id:UUID,data:ReviewInput,svc=Depends(service)):return await guarded(svc.transition(plan_id,data,'cancel'))
