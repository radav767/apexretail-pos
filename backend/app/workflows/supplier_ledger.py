"""Supplied-document acknowledgement and noncash credit application; never settlement."""
import base64,binascii,hashlib,json
from datetime import date
from decimal import Decimal
from fractions import Fraction
from app.accounting.planning import half_up,money
from typing import Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from fastapi.routing import APIRoute
from sqlalchemy import select,func,text,or_,union_all,literal
from sqlalchemy.exc import DBAPIError
from pydantic import Field,StrictBool,field_validator
from app.models import WorkflowRecord,WorkflowCommand,SupplierLedgerEntry as Entry,SupplierInvoiceReceipt as Link,SupplierCreditApplication as Applied
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from .core import WorkflowService,atomic
from .schema import Command

class EvidenceInput(Command):
    branch_id:UUID
    supplier_id:UUID
    purpose:Literal['invoice','credit']
    content_type:Literal['application/pdf','image/png','image/jpeg','image/webp','text/plain']
    data_base64:str=Field(min_length=4,max_length=699052)
class SuppliedDocument(Command):
    branch_id:UUID
    po_id:UUID
    reference:str=Field(min_length=1,max_length=120)
    issued_on:date
    evidence_id:UUID
    evidence_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    document_reviewed:StrictBool
    amount_original:Decimal=Field(gt=0,max_digits=18,decimal_places=4)
    expected_amount_base:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    @field_validator('document_reviewed')
    @classmethod
    def reviewed(cls,value):
        if value is not True:raise ValueError('Explicit review of the supplied supplier document is required')
        return value
    @field_validator('reference')
    @classmethod
    def ref(cls,value):
        if value!=value.strip() or not value.strip():raise ValueError('Use the exact nonblank supplier document reference')
        return value
class InvoiceInput(SuppliedDocument):
    receipt_ids:list[UUID]=Field(min_length=1,max_length=100)
class CreditInput(SuppliedDocument):source_return_id:UUID
class ApplicationInput(Command):
    branch_id:UUID
    supplier_id:UUID
    credit_id:UUID
    invoice_id:UUID
    amount_original:Decimal=Field(gt=0,max_digits=18,decimal_places=4)
    expected_credit_base:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    expected_invoice_base:Decimal=Field(ge=0,max_digits=12,decimal_places=2)

async def lock(db,company,supplier):
    await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'phase11-supplier-ledger:{company}:{supplier}'})
def fraction(budget,native,total):
    return Decimal(money(half_up(Fraction(budget)*Fraction(native)*100/Fraction(total)),2))
def response(value):return Response(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True),media_type='application/json')

class SupplierService(WorkflowService):
    def permission(self,company):self.authorize(company,owner=True);self.costs(company)
    async def source(self,data):
        po=await self.record(data.company_id,data.po_id,'po')
        if po.branch_id!=data.branch_id or not po.payload.get('financial_terms'):raise HTTPException(409,'Use a financially qualified original PO in this branch')
        supplier=UUID(po.payload['supplier_id']);await lock(self.db,data.company_id,supplier)
        po=await self.record(data.company_id,po.id,'po',True)
        evidence=await self.record(data.company_id,data.evidence_id,'supplier_evidence')
        if evidence.branch_id!=data.branch_id or evidence.payload['supplier_id']!=str(supplier) or evidence.payload['sha256']!=data.evidence_sha256:raise HTTPException(403,'Supplied document evidence scope or digest differs')
        return po,supplier,evidence
    @atomic
    async def evidence(self,data):
        self.permission(data.company_id)
        old,proof=await self.begin(data,'supplier_evidence',data.branch_id);self.permission(data.company_id)
        if old:return old
        from .purchase_terms import require_posting
        require_posting()
        await self.branch(data.company_id,data.branch_id);await self.record(data.company_id,data.supplier_id,'supplier')
        try:raw=base64.b64decode(data.data_base64,validate=True)
        except (ValueError,binascii.Error):raise HTTPException(422,'Invalid evidence encoding') from None
        if not 1<=len(raw)<=524288:raise HTTPException(413,'Supplier evidence must contain at most512KiB')
        # Opaque attachment: never parse/render/execute supplier bytes or fetch any resource.
        await lock(self.db,data.company_id,data.supplier_id)
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'supplier-evidence-quota:'+str(data.company_id)})
        total=(await self.db.execute(select(func.coalesce(func.sum(func.length(WorkflowRecord.payload['data_base64'].as_string())),0)).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='supplier_evidence'))).scalar_one()
        if total+len(data.data_base64)>32*1024*1024:raise HTTPException(413,'Supplier evidence archive requires reviewed retention before more uploads')
        digest=hashlib.sha256(raw).hexdigest()
        duplicate=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.branch_id==data.branch_id,WorkflowRecord.kind=='supplier_evidence',WorkflowRecord.payload['supplier_id'].as_string()==str(data.supplier_id),WorkflowRecord.payload['purpose'].as_string()==data.purpose,WorkflowRecord.payload['sha256'].as_string()==digest))).scalars().first()
        if duplicate:return await self.finish(data,'supplier_evidence',duplicate,proof)
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='supplier_evidence',state='retained',payload={'supplier_id':str(data.supplier_id),'purpose':data.purpose,'declared_content_type':data.content_type,'data_base64':data.data_base64,'sha256':hashlib.sha256(raw).hexdigest(),'size_bytes':len(raw),'scope':'private opaque supplied attachment; not rendered or provider-verified'})
        self.db.add(row);return await self.finish(data,'supplier_evidence',row,proof)
    async def prepare_review(self,data):
        await self.current_context(data.company_id,data.branch_id);self.permission(data.company_id)
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(self.db,data.company_id)
    async def review(self,data,kind):
        try:
            return await (self.apply(data,review=True) if kind=='application' else self.acknowledge(data,kind,review=True))
        finally:await self.db.rollback()
    @atomic
    async def acknowledge(self,data,kind,review=False):
        self.permission(data.company_id)
        if review:await self.prepare_review(data)
        else:
            old,proof=await self.begin(data,'supplier_'+kind,data.branch_id);self.permission(data.company_id)
            if old:return old
        from .purchase_terms import require_posting
        require_posting()
        await self.branch(data.company_id,data.branch_id)
        po,supplier,evidence=await self.source(data)
        if evidence.payload['purpose']!=kind:raise HTTPException(409,'Supplier evidence purpose differs')
        terms=po.payload['financial_terms'];p=terms['currency_places']
        if data.amount_original!=data.amount_original.quantize(Decimal(1).scaleb(-p)):raise HTTPException(422,'Use original saved supplier currency precision')
        source_return=None;receipts=[]
        if kind=='invoice':
            if len(set(data.receipt_ids))!=len(data.receipt_ids):raise HTTPException(422,'Receipt identities must be distinct')
            native=Decimal(0);base=Decimal(0)
            for key in sorted(data.receipt_ids,key=str):
                receipt=await self.db.get(WorkflowCommand,key)
                if not receipt or receipt.company_id!=data.company_id or receipt.record_id!=po.id or receipt.kind!='po_receive' or not receipt.result.get('financial_allocations'):raise HTTPException(404,'Matched original receipt not found')
                if (await self.db.execute(select(Link.receipt_id).where(Link.receipt_id==key))).first():raise HTTPException(409,'Original receipt is already matched to a supplier invoice')
                from app.models import SupplierInvoiceMatch
                if (await self.db.execute(select(SupplierInvoiceMatch.invoice_id).where(SupplierInvoiceMatch.receipt_id==key))).first():raise HTTPException(409,'Original receipt has versioned partial matches; use the versioned matching contract')
                rows=receipt.result['financial_allocations']['rows'];native+=sum((Decimal(r['gross_original']) for r in rows),Decimal(0));base+=sum((Decimal(r['gross_base']) for r in rows),Decimal(0));receipts.append(key)
            if native!=data.amount_original or base<=0:raise HTTPException(409,'Supplied invoice differs from matched receipt terms; explicit variance review required')
        else:
            source_return=data.source_return_id;returned=await self.db.get(WorkflowCommand,source_return)
            if not returned or returned.company_id!=data.company_id or returned.record_id!=po.id or returned.kind!='supplier_return' or not returned.result.get('financial_claim'):raise HTTPException(404,'Original valued supplier return not found')
            claim=returned.result['financial_claim']['allocation'];total=Decimal(claim['gross_original'])
            used,base_used=(await self.db.execute(select(func.coalesce(func.sum(Entry.amount_original),0),func.coalesce(func.sum(Entry.amount_base),0)).where(Entry.company_id==data.company_id,Entry.source_return_id==source_return,Entry.kind=='credit'))).one()
            if used+data.amount_original>total:raise HTTPException(409,'Supplier credit exceeds the original unacknowledged return claim')
            native=data.amount_original;base=fraction(claim['gross_base'],used+native,total)-base_used
        if review:return {'review_only':True,'reserves_nothing':True,'amount_original':str(native),'expected_amount_base':str(base),'currency_code':terms['currency_code'],'base_currency_code':terms['base_currency_code'],'payment_moved':False}
        if base!=data.expected_amount_base:raise HTTPException(409,'Original supplier base allocation changed; review before a new request')
        values={'supplier_id':str(supplier),'po_id':str(po.id),'reference':data.reference,'issued_on':data.issued_on.isoformat(),'evidence_id':str(evidence.id),'evidence_sha256':data.evidence_sha256,'source_return_id':str(source_return) if source_return else None,'receipt_ids':[str(r) for r in receipts],
            'currency_code':terms['currency_code'],'currency_places':p,'base_currency_code':terms['base_currency_code'],'exchange_rate_snapshot':terms['exchange_rate_snapshot'],'amount_original':str(native),'amount_base':str(base),'scope':'authorized operator supplied-document acknowledgement','provider_confirmed':False,'payment_moved':False}
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='supplier_'+kind,state='acknowledged',payload=values);self.db.add(row);await self.db.flush([row])
        entry=Entry(id=row.id,company_id=data.company_id,branch_id=data.branch_id,supplier_id=supplier,po_id=po.id,kind=kind,source_return_id=source_return,reference=data.reference,evidence_id=evidence.id,currency_code=terms['currency_code'],currency_places=p,base_currency_code=terms['base_currency_code'],exchange_rate=Decimal(terms['exchange_rate_snapshot']),amount_original=native,amount_base=base)
        self.db.add(entry);await self.db.flush([entry]);self.db.add_all([Link(invoice_id=row.id,receipt_id=key) for key in receipts])
        return await self.finish(data,'supplier_'+kind,row,proof)
    @atomic
    async def apply(self,data,review=False):
        self.permission(data.company_id)
        if review:await self.prepare_review(data)
        else:
            old,proof=await self.begin(data,'supplier_application',data.branch_id);self.permission(data.company_id)
            if old:return old
        from .purchase_terms import require_posting
        require_posting()
        await self.branch(data.company_id,data.branch_id);await lock(self.db,data.company_id,data.supplier_id)
        from app.models import SupplierApplicationV2
        if (await self.db.execute(select(SupplierApplicationV2.id).where(or_(SupplierApplicationV2.credit_id==data.credit_id,SupplierApplicationV2.legacy_invoice_id==data.invoice_id)).limit(1))).first():raise HTTPException(409,'This source uses combined versioned allocation; review a v2 application without replacing the original pending request')
        credit=await self.db.get(Entry,data.credit_id);invoice=await self.db.get(Entry,data.invoice_id)
        if not credit or not invoice or credit.kind!='credit' or invoice.kind!='invoice' or any(r.company_id!=data.company_id or r.branch_id!=data.branch_id or r.supplier_id!=data.supplier_id for r in [credit,invoice]):raise HTTPException(403,'Supplier credit/payable scope differs')
        if (credit.currency_code,credit.currency_places,credit.base_currency_code)!=(invoice.currency_code,invoice.currency_places,invoice.base_currency_code):raise HTTPException(409,'Cross-currency supplier applications require a separate qualified conversion contract')
        if data.amount_original!=data.amount_original.quantize(Decimal(1).scaleb(-credit.currency_places)):raise HTTPException(422,'Supplier application exceeds saved native precision')
        used_credit,credit_base=(await self.db.execute(select(func.coalesce(func.sum(Applied.amount_original),0),func.coalesce(func.sum(Applied.credit_base),0)).where(Applied.credit_id==credit.id))).one()
        used_invoice,invoice_base=(await self.db.execute(select(func.coalesce(func.sum(Applied.amount_original),0),func.coalesce(func.sum(Applied.invoice_base),0)).where(Applied.invoice_id==invoice.id))).one()
        if used_credit+data.amount_original>credit.amount_original or used_invoice+data.amount_original>invoice.amount_original:raise HTTPException(409,'Supplier credit or payable application exceeds remaining original units')
        c=fraction(credit.amount_base,used_credit+data.amount_original,credit.amount_original)-credit_base;i=fraction(invoice.amount_base,used_invoice+data.amount_original,invoice.amount_original)-invoice_base
        if review:return {'review_only':True,'reserves_nothing':True,'amount_original':str(data.amount_original),'expected_credit_base':str(c),'expected_invoice_base':str(i),'variance_base':str(c-i),'currency_code':credit.currency_code,'base_currency_code':credit.base_currency_code,'payment_moved':False}
        if (c,i)!=(data.expected_credit_base,data.expected_invoice_base):raise HTTPException(409,'Original supplier application rounding changed; review the retained request')
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='supplier_application',state='recorded',payload={'supplier_id':str(data.supplier_id),'credit_id':str(credit.id),'invoice_id':str(invoice.id),'currency_code':credit.currency_code,'base_currency_code':credit.base_currency_code,'amount_original':str(data.amount_original),'credit_base':str(c),'invoice_base':str(i),'variance_base':str(c-i),'scope':'noncash supplier credit application, not a payment','payment_moved':False,'provider_confirmed':False})
        self.db.add(row);await self.db.flush([row]);self.db.add(Applied(id=row.id,company_id=data.company_id,branch_id=data.branch_id,supplier_id=data.supplier_id,credit_id=credit.id,invoice_id=invoice.id,amount_original=data.amount_original,credit_base=c,invoice_base=i,variance_base=c-i))
        return await self.finish(data,'supplier_application',row,proof)
    async def balances(self,company,branch,supplier,limit=100,offset=0):
        await self.current_context(company,branch);self.permission(company)
        from app.models import SupplierInvoiceV2,SupplierApplicationV2
        def usage(old_id,old_amount,new_id,new_amount):
            combined=union_all(select(old_id.label('id'),old_amount.label('amount')),select(new_id.label('id'),new_amount.label('amount'))).subquery()
            return select(combined.c.id,func.sum(combined.c.amount).label('used')).group_by(combined.c.id).subquery()
        credit=usage(Applied.credit_id,Applied.amount_original,SupplierApplicationV2.credit_id,SupplierApplicationV2.amount_original)
        invoice=usage(Applied.invoice_id,Applied.amount_original,SupplierApplicationV2.legacy_invoice_id,SupplierApplicationV2.amount_original)
        invoice_v2=select(SupplierApplicationV2.invoice_v2_id.label('id'),func.sum(SupplierApplicationV2.amount_original).label('used')).group_by(SupplierApplicationV2.invoice_v2_id).subquery()
        universe=union_all(select(Entry.id,Entry.company_id,Entry.branch_id,Entry.supplier_id,Entry.amount_original,Entry.created_at),select(SupplierInvoiceV2.id,SupplierInvoiceV2.company_id,SupplierInvoiceV2.branch_id,SupplierInvoiceV2.supplier_id,SupplierInvoiceV2.amount_original,SupplierInvoiceV2.created_at)).subquery()
        query=select(WorkflowRecord,universe.c.amount_original,func.coalesce(credit.c.used,invoice.c.used,invoice_v2.c.used,0)).join(universe,universe.c.id==WorkflowRecord.id).outerjoin(credit,credit.c.id==universe.c.id).outerjoin(invoice,invoice.c.id==universe.c.id).outerjoin(invoice_v2,invoice_v2.c.id==universe.c.id).where(universe.c.company_id==company,universe.c.branch_id==branch)
        if supplier:query=query.where(universe.c.supplier_id==supplier)
        rows=(await self.db.execute(query.order_by(universe.c.created_at,universe.c.id).limit(limit).offset(offset))).all()
        return {'scope':'single-statement original supplier balances; noncash applications are not settlement','payment_moved':False,'limit':limit,'offset':offset,'entries':[{**self.view(record),'invoice_contract':'v2' if record.kind=='supplier_invoice_v2' else 'legacy','applied_original':str(used),'remaining_original':str(amount-used),'accounting_state':'cleared_by_credits' if record.kind in {'supplier_invoice','supplier_invoice_v2'} and used==amount else 'fully_applied' if record.kind=='supplier_credit' and used==amount else 'open'} for record,amount,used in rows]}

class BoundedEvidenceRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def bounded(request):
            chunks=[];total=0
            async for chunk in request.stream():
                total+=len(chunk)
                if total>720000:raise HTTPException(413,'Supplier request exceeds bounded upload envelope')
                chunks.append(chunk)
            request._body=b''.join(chunks);return await handler(request)
        return bounded
router=APIRouter(prefix='/inventory/workflows/supplier-ledger',route_class=BoundedEvidenceRoute,tags=['Supplier supplied-document ledger'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return SupplierService(db,actor)
async def guarded(call):
    try:return response(await call)
    except DBAPIError as error:
        if getattr(error.orig,'sqlstate',None) in ['P0001','23505','23514']:raise HTTPException(409,'Original supplier source or budget conflicts; no new action confirmed') from None
        raise
@router.post('/evidence')
async def evidence(data:EvidenceInput,svc=Depends(service)):return await guarded(svc.evidence(data))
@router.post('/invoices')
async def invoice(data:InvoiceInput,svc=Depends(service)):return await guarded(svc.acknowledge(data,'invoice'))
@router.post('/credits')
async def credit(data:CreditInput,svc=Depends(service)):return await guarded(svc.acknowledge(data,'credit'))
@router.post('/applications')
async def apply(data:ApplicationInput,svc=Depends(service)):return await guarded(svc.apply(data))
@router.get('/{company_id}')
async def balances(company_id:UUID,branch_id:UUID,supplier_id:UUID|None=None,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),svc=Depends(service)):return await svc.balances(company_id,branch_id,supplier_id,limit,offset)
@router.get('/evidence/{company_id}/{evidence_id}')
async def download(company_id:UUID,evidence_id:UUID,svc=Depends(service)):
    await svc.current_context(company_id);svc.permission(company_id);row=await svc.record(company_id,evidence_id,'supplier_evidence');raw=base64.b64decode(row.payload['data_base64'],validate=True)
    if hashlib.sha256(raw).hexdigest()!=row.payload['sha256']:raise HTTPException(409,'Original supplier evidence digest differs')
    return Response(raw,media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="supplier-evidence-{evidence_id}.bin"','X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'",'Cache-Control':'private, no-store'})

@router.post('/invoices/review')
async def review_invoice(data:InvoiceInput,svc=Depends(service)):return await guarded(svc.review(data,'invoice'))
@router.post('/credits/review')
async def review_credit(data:CreditInput,svc=Depends(service)):return await guarded(svc.review(data,'credit'))
@router.post('/applications/review')
async def review_application(data:ApplicationInput,svc=Depends(service)):return await guarded(svc.review(data,'application'))
