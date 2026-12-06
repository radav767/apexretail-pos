"""Original approved-PO issued copies and truthful original-outbox projection."""
import copy,re
from decimal import Decimal
from typing import Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from sqlalchemy import select,text,func
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord,WorkflowCommand
from .schema import Command
from .core import WorkflowService,atomic
from .documents import canonical,digest,render

class POIssueInput(Command):
    contract_version:Literal['approved-po-issue-v1']
    po_id:UUID
    approval_request_id:UUID
    template_id:UUID

def approved_snapshot(approval):
    result=approval.result
    if not isinstance(result,dict) or result.get('kind')!='po' or result.get('state')!='approved' or result.get('id')!=str(approval.record_id) or result.get('company_id')!=str(approval.company_id) or result.get('request_id')!=str(approval.request_id) or not re.fullmatch('[0-9a-f]{64}',approval.payload_hash or ''):raise HTTPException(409,'Original approved purchase-order proof requires review')
    payload=result.get('payload',{});lines=payload.get('lines',[])
    if not result.get('branch_id') or not isinstance(result.get('version'),int) or result['version']<2 or not payload.get('supplier_name') or not payload.get('supplier_id') or not 1<=len(lines)<=100:raise HTTPException(409,'Original approved purchase-order scope requires review')
    seen=set();ids=set()
    try:
        for line in lines:
            position=(line['product_id'],line.get('variant_id'))
            if line['line_id'] in ids or position in seen or not line['name'] or not line['unit'] or not line['base_unit']:raise ValueError()
            for key in ['quantity','conversion','unit_cost']:
                value=Decimal(line[key])
                if not value.is_finite() or value<0 or key!='unit_cost' and value==0:raise ValueError()
            seen.add(position);ids.add(line['line_id'])
    except (ValueError,KeyError,TypeError):raise HTTPException(409,'Original approved line/unit evidence requires review') from None
    terms=payload.get('financial_terms');totals={'Issue reference':'PI-'+str(approval.request_id),'Original purchase order':str(approval.record_id),'Approval request':str(approval.request_id),'Approval command hash':approval.payload_hash,'Approved version':str(result['version']),'Frozen supplier':payload['supplier_name'],'Supplier ID':payload['supplier_id'],'Scope':'Approved commitment estimate only; not invoice/payable/payment','Communication':'Issue alone does not record supplier receipt or acceptance'}
    if terms:
        if terms.get('version')!='purchase-terms-v2' or terms.get('payment_moved') is not False:raise HTTPException(409,'Original approved financial evidence requires review')
        totals.update({'Order currency':terms['currency_code'],'Original precision':str(terms['currency_places']),'Base currency':terms['base_currency_code'],'Frozen rate':terms['exchange_rate_snapshot'],'ETA':terms['expected_delivery_on'] or 'Not supplied','Inventory cost basis':terms['inventory_cost_basis'],**{'Estimated '+k:v for k,v in terms['totals'].items()}})
    else:totals.update({'Recorded legacy currency':payload.get('currency') or 'Not retained','Tax/ETA/original supplier currency terms':'Not separately retained; not inferred'})
    original_prices={}
    if terms:
        prices=terms.get('rows',[])
        original_prices={r.get('line_id'):r for r in prices}
        if len(original_prices)!=len(prices) or set(original_prices)!=ids:raise HTTPException(409,'Original approved supplier price positions require review')
    def amount(line):
        base='Frozen inventory base-unit cost '+line['unit_cost']
        if not terms:return base
        price=original_prices[line['line_id']]
        try:return 'Original supplier unit price '+price['unit_price_original']+' '+terms['currency_code']+'; line net '+price['net_original']+'; tax '+price['tax_original']+'; gross '+price['gross_original']+'; '+base+' '+terms['base_currency_code']
        except (KeyError,TypeError):raise HTTPException(409,'Original approved supplier price evidence requires review') from None
    return {'title':'Issued purchase order — original approved copy','identity':'PI-'+str(approval.request_id),'source_id':str(approval.record_id),'notice':'ORIGINAL APPROVED ORDER COPY. Issue/preview/download does not prove supplier receipt, acceptance, delivery, stock movement, payable or payment. Approval/status may subsequently change; consult current order before acting.','rows':[{'name':r['name']+' [line '+r['line_id']+']','quantity':r['quantity']+' '+r['unit']+' ('+r['conversion']+' '+r['base_unit']+' per ordered unit)','amount':amount(r)} for r in lines],'totals':totals,'approval_snapshot':copy.deepcopy(result),'approval_result_sha256':digest(canonical(result))}

async def require_current_po_mail(db,company,output):
    """Only new/unsent original PO mail; exact already-committed recovery is prior."""
    document=(await db.execute(select(WorkflowRecord).where(WorkflowRecord.id==UUID(output.payload['document_id']),WorkflowRecord.company_id==company,WorkflowRecord.kind=='document'))).scalar_one_or_none()
    if not document:raise HTTPException(409,'Original document source is unavailable')
    if document.payload.get('source_kind')!='purchase_order':return
    row=(await db.execute(select(WorkflowRecord).where(WorkflowRecord.id==UUID(document.payload['source_id']),WorkflowRecord.company_id==company,WorkflowRecord.kind=='po').with_for_update(key_share=True).execution_options(populate_existing=True))).scalar_one_or_none()
    if not row or row.branch_id!=document.branch_id or row.state=='cancelled':raise HTTPException(409,'Cancelled purchase order cannot release a new or unsent supplier-copy message')

class POIssueService(WorkflowService):
    async def authority(self,company,po_id):
        await self.current_context(company);self.authorize(company,owner=True);self.costs(company)
        row=await self.record(company,po_id,'po');proof=await self.current_context(company,row.branch_id);self.authorize(company,owner=True);self.costs(company)
        return row,proof
    async def approval(self,company,po_id,approval_id=None):
        row,proof=await self.authority(company,po_id)
        query=select(WorkflowCommand).where(WorkflowCommand.company_id==company,WorkflowCommand.record_id==po_id,WorkflowCommand.kind=='po_approve')
        if approval_id:query=query.where(WorkflowCommand.request_id==approval_id)
        values=(await self.db.execute(query.limit(2))).scalars().all()
        if len(values)!=1:raise HTTPException(409,'Exactly one original approved purchase-order proof is required')
        snapshot=approved_snapshot(values[0])
        if UUID(values[0].result['branch_id'])!=row.branch_id:raise HTTPException(409,'Original approval branch differs')
        return row,values[0],snapshot,proof
    async def source(self,company,po_id):
        row,approval,snapshot,proof=await self.approval(company,po_id)
        issued=(await self.db.execute(select(WorkflowRecord.id).where(WorkflowRecord.company_id==company,WorkflowRecord.kind=='document',WorkflowRecord.payload['po_issue_approval_id'].as_string()==str(approval.request_id)).limit(1))).scalar_one_or_none()
        return {'issued_document_id':str(issued) if issued else None,'po_id':str(row.id),'approval_request_id':str(approval.request_id),'approved_version':approval.result['version'],'current_state':row.state,'current_version':row.version,'first_issue_currently_allowed':row.state=='approved' and row.version==approval.result['version'],'stock_or_payment_effect':False}
    @atomic
    async def issue(self,data):
        source,approval,snapshot,initial=await self.approval(data.company_id,data.po_id,data.approval_request_id)
        old,proof=await self.begin(data,'po_issue',source.branch_id)
        source,current=await self.authority(data.company_id,data.po_id)
        if old:return old
        if current!=proof:raise HTTPException(409,'Original issue actor/register changed')
        source=await self.record(data.company_id,data.po_id,'po',True)
        source,current=await self.authority(data.company_id,data.po_id)
        if current!=proof:raise HTTPException(409,'Original issue actor/register changed')
        existing=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='document',WorkflowRecord.payload['po_issue_approval_id'].as_string()==str(approval.request_id)).limit(1))).scalar_one_or_none()
        if existing:return await self.finish(data,'po_issue',existing,proof)
        if source.state!='approved' or source.version!=approval.result['version'] or source.payload!=approval.result['payload']:raise HTTPException(409,'Order changed after approval; do not issue a new supplier instruction')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(self.db,data.company_id)
        template=await self.record(data.company_id,data.template_id,'template')
        if template.branch_id and template.branch_id!=source.branch_id:raise HTTPException(403,'Template is assigned to another branch')
        html=render(template.payload,snapshot)
        if len(html.encode('utf8'))>2_000_000:raise HTTPException(413,'Document exceeds safe rendering size')
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=source.branch_id,kind='document',state='rendered',payload={'po_issue_contract':'approved-po-issue-v1','po_issue_approval_id':str(approval.request_id),'business_reference':snapshot['identity'],'renderer_version':8,'template_snapshot':template.payload,'template_id':str(template.id),'template_digest':template.payload['template_digest'],'template_version':template.payload['document_version'],'source_kind':'purchase_order','source_id':str(source.id),'source_snapshot':snapshot,'source_digest':digest(canonical(snapshot)),'html':html,'content_digest':digest(html)})
        self.db.add(row);return await self.finish(data,'po_issue',row,proof)
    async def communication(self,company,document_id,limit,offset):
        document=await self.record(company,document_id,'document')
        if document.payload.get('po_issue_contract')!='approved-po-issue-v1':raise HTTPException(404,'Original issued copy not found')
        row,proof=await self.authority(company,UUID(document.payload['source_id']))
        outputs=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==company,WorkflowRecord.kind=='document_output',WorkflowRecord.payload['document_id'].as_string()==str(document.id)).order_by(WorkflowRecord.created_at,WorkflowRecord.id).limit(3))).scalars().all()
        if len(outputs)>2:raise HTTPException(409,'Original output ownership requires review')
        from app.models.document_mail import DocumentMailJob as Job
        from app.communications.document_outbox import public
        ids=[r.id for r in outputs];query=select(WorkflowRecord,Job).join(Job,Job.id==WorkflowRecord.id).where(WorkflowRecord.company_id==company,Job.company_id==company,Job.output_id.in_(ids))
        jobs=(await self.db.execute(query.order_by(Job.created_at,Job.id).limit(limit).offset(offset))).all()
        count=(await self.db.execute(select(func.count()).select_from(Job).where(Job.company_id==company,Job.output_id.in_(ids)))).scalar_one()
        return {'issued_document_id':str(document.id),'issue_reference':document.payload['business_reference'],'original_approval_request_id':document.payload['po_issue_approval_id'],'current_order_state':row.state,'issue_proves_supplier_receipt':False,'stock_or_payment_effect':False,'outputs':[{'id':str(r.id),'format':r.payload['format'],'content_digest':r.payload['content_digest']} for r in outputs],'mail_jobs':[public(r,j) for r,j in jobs],'mail_job_count':count,'limit':limit,'offset':offset,'provider_delivery_confirmed':False,'manual_share_delivery_observable':False,'manual_share_notice':'Use explicit permission and original-PDF sharing controls. Browser/OS handoff is intent, not delivery evidence.'}

router=APIRouter(prefix='/inventory/workflows/purchase-issues',tags=['Original approved PO issue and communication'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return POIssueService(db,actor)
@router.post('')
async def issue(data:POIssueInput,svc=Depends(service)):return Response(canonical(await svc.issue(data)),media_type='application/json',headers={'Cache-Control':'private, no-store'})
@router.get('/source/{company_id}/{po_id}')
async def source(company_id:UUID,po_id:UUID,svc=Depends(service)):return Response(canonical(await svc.source(company_id,po_id)),media_type='application/json',headers={'Cache-Control':'private, no-store'})
@router.get('/communication/{company_id}/{document_id}')
async def communication(company_id:UUID,document_id:UUID,limit:int=Query(default=50,ge=1,le=100),offset:int=Query(default=0,ge=0),svc=Depends(service)):return Response(canonical(await svc.communication(company_id,document_id,limit,offset)),media_type='application/json',headers={'Cache-Control':'private, no-store'})
