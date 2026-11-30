"""Explicit received slices/variances; stock and real settlement are never posted here."""
from decimal import Decimal as D
from typing import Literal
from uuid import UUID,uuid4
from pydantic import Field,StrictBool,model_validator
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import select,func,text,or_
from app.models import WorkflowRecord,WorkflowCommand,InventoryMovement,SupplierLedgerEntry as Entry,SupplierInvoiceReceipt as Link,SupplierCreditApplication as OldApplied,SupplierInvoiceV2 as Invoice,SupplierInvoiceMatch as Match,SupplierApplicationV2 as Applied
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.subscriptions.write_policy import require_new_write
from .schema import Strict,Command
from .supplier_ledger import SupplierService,SuppliedDocument,ApplicationInput,lock,fraction,guarded,BoundedEvidenceRoute
from .purchase_terms import require_posting,allocation,text as money_text
from .documents import canonical,digest
from .core import atomic

class Slice(Strict):
    receipt_id:UUID
    line_id:UUID
    quantity:D=Field(gt=0,max_digits=12,decimal_places=3)
    actual_net_original:D=Field(ge=0,max_digits=18,decimal_places=4)
    actual_tax_original:D=Field(ge=0,max_digits=18,decimal_places=4)
    tax_treatment:Literal['supplier-stated-net-and-tax']
    variance_reason:str=Field(max_length=500)
    variance_reviewed:StrictBool
class InvoiceInputV2(SuppliedDocument):
    contract_version:Literal['supplier-invoice-v2']
    matches:list[Slice]=Field(min_length=1,max_length=100)
    expected_review_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    @model_validator(mode='after')
    def distinct(self):
        if len({(m.receipt_id,m.line_id) for m in self.matches})!=len(self.matches):raise ValueError('Receipt/line slices must be distinct')
        return self
class ApplicationInputV2(ApplicationInput):
    contract_version:Literal['supplier-application-v2']
    invoice_contract:Literal['legacy','v2']

def converted(value,rate):return -fraction(1,-value,rate) if value<0 else fraction(1,value,rate)

async def used(db,credit=None,invoice=None,contract='legacy'):
    if credit:
        old=select(func.coalesce(func.sum(OldApplied.amount_original),0),func.coalesce(func.sum(OldApplied.credit_base),0)).where(OldApplied.credit_id==credit)
        new=select(func.coalesce(func.sum(Applied.amount_original),0),func.coalesce(func.sum(Applied.credit_base),0)).where(Applied.credit_id==credit)
    else:
        old=select(func.coalesce(func.sum(OldApplied.amount_original),0),func.coalesce(func.sum(OldApplied.invoice_base),0)).where(OldApplied.invoice_id==invoice)
        new=select(func.coalesce(func.sum(Applied.amount_original),0),func.coalesce(func.sum(Applied.invoice_base),0)).where((Applied.legacy_invoice_id if contract=='legacy' else Applied.invoice_v2_id)==invoice)
    a=(await db.execute(old)).one() if credit or contract=='legacy' else (D(0),D(0));b=(await db.execute(new)).one()
    return a[0]+b[0],a[1]+b[1]

class InvoiceServiceV2(SupplierService):
    async def quote(self,data):
        po,supplier,evidence=await self.source(data)
        if evidence.payload['purpose']!='invoice':raise HTTPException(409,'Actual invoice source evidence is required')
        if (await self.db.execute(select(Entry.id).where(Entry.company_id==data.company_id,Entry.supplier_id==supplier,Entry.kind=='invoice',or_(Entry.reference==data.reference,Entry.evidence_id==data.evidence_id)))).first() or (await self.db.execute(select(Invoice.id).where(Invoice.company_id==data.company_id,Invoice.supplier_id==supplier,or_(Invoice.reference==data.reference,Invoice.evidence_id==data.evidence_id)))).first():raise HTTPException(409,'Actual supplied document is already acknowledged; recover its original request')
        terms=po.payload['financial_terms'];places=terms['currency_places'];rate=D(terms['exchange_rate_snapshot']);rows=[]
        for item in sorted(data.matches,key=lambda m:(str(m.receipt_id),str(m.line_id))):
            await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'supplier-match:'+str(item.receipt_id)})
            receipt=await self.db.get(WorkflowCommand,item.receipt_id)
            if not receipt or receipt.company_id!=data.company_id or receipt.record_id!=po.id or receipt.kind!='po_receive':raise HTTPException(404,'Original valued receipt not found')
            source=next((r for r in receipt.result.get('financial_allocations',{}).get('rows',[]) if r['line_id']==str(item.line_id)),None)
            if not source:raise HTTPException(409,'Original valued receipt line is unavailable')
            if (await self.db.execute(select(Link.receipt_id).where(Link.receipt_id==item.receipt_id))).first():raise HTTPException(409,'Original receipt is fully matched by a legacy invoice')
            previous=(await self.db.execute(select(Match).where(Match.receipt_id==item.receipt_id,Match.line_id==item.line_id))).scalars().all()
            quantity=sum((m.quantity for m in previous),D(0));matched=allocation(source,quantity,item.quantity,places)
            actual_net=item.actual_net_original;actual_tax=item.actual_tax_original;gross=actual_net+actual_tax
            if any(n!=n.quantize(D(1).scaleb(-places)) for n in [actual_net,actual_tax,gross]):raise HTTPException(422,'Use saved original invoice currency precision')
            actual={'net_original':money_text(actual_net,places),'tax_original':money_text(actual_tax,places),'gross_original':money_text(gross,places)}
            delta={k:money_text(D(actual[k])-D(matched[k]),places) for k in actual}
            if any(D(v)!=0 for v in delta.values()) and (not item.variance_reviewed or not item.variance_reason.strip()):raise HTTPException(409,'Explicit supplier variance reason and owner review required')
            # Original base budgets plus cumulative variance preserve final residuals.
            for component in ['net','gross']:
                old_native=sum((D(m.payload['variance'][component+'_original']) for m in previous),D(0));old_base=sum((D(m.payload['variance'][component+'_base']) for m in previous),D(0))
                changed=converted(old_native+D(delta[component+'_original']),rate)-old_base
                delta[component+'_base']=money_text(changed,2);actual[component+'_base']=money_text(D(matched[component+'_base'])+changed,2)
            actual['tax_base']=money_text(D(actual['gross_base'])-D(actual['net_base']),2);delta['tax_base']=money_text(D(actual['tax_base'])-D(matched['tax_base']),2)
            if any(D(actual[k])<0 or D(actual[k])>D('9999999999.99') for k in ['net_base','tax_base','gross_base']):raise HTTPException(409,'Supplied base components require revised rounding/variance review')
            stock_source=next(r for r in receipt.result['lines'] if r['line_id']==str(item.line_id))
            movement=await self.db.get(InventoryMovement,UUID(stock_source['movement_id']))
            if not movement or movement.company_id!=data.company_id or movement.branch_id!=data.branch_id or movement.movement_type!='grn' or movement.product_id!=UUID(stock_source['product_id']) or movement.variant_id!=(UUID(stock_source['variant_id']) if stock_source['variant_id'] else None) or D(movement.quantity)!=D(stock_source['base_quantity']):raise HTTPException(409,'Original stock movement evidence requires review')
            stock_line=next(r for r in po.payload['lines'] if r['line_id']==str(item.line_id))
            rows.append({'receipt_id':str(item.receipt_id),'line_id':str(item.line_id),'quantity':str(item.quantity),'used_quantity_before':str(quantity),'receipt_digest':digest(canonical(receipt.result)),'source_order_name':stock_line['name'],'source_receipt_name':movement.product_name,'unit':stock_line['unit'],'base_unit':stock_line['base_unit'],'conversion':stock_line['conversion'],'variant_id':stock_source['variant_id'],'batch_id':stock_source['batch_id'],'movement_id':str(movement.id),'movement_unit_cost':str(movement.unit_cost),'matched':matched,'actual':actual,'variance':delta,'tax_treatment':item.tax_treatment,'variance_reason':item.variance_reason,'variance_reviewed':item.variance_reviewed})
        native=sum((D(r['actual']['gross_original']) for r in rows),D(0));base=sum((D(r['actual']['gross_base']) for r in rows),D(0))
        if native!=data.amount_original or native>D('99999999999999.9999') or not 0<base<=D('9999999999.99'):raise HTTPException(409,'Actual supplied total/base differs or exceeds supported bounds')
        snapshot={'contract_version':'supplier-invoice-v2','po_id':str(po.id),'supplier_id':str(supplier),'reference':data.reference,'issued_on':data.issued_on.isoformat(),'evidence_id':str(evidence.id),'evidence_sha256':data.evidence_sha256,'currency_code':terms['currency_code'],'currency_places':places,'base_currency_code':terms['base_currency_code'],'exchange_rate_snapshot':terms['exchange_rate_snapshot'],'amount_original':money_text(native,places),'amount_base':money_text(base,2),'matches':rows,'payment_moved':False,'provider_confirmed':False,'scope':'reviewed supplied invoice/payable; matched stock unchanged; not settlement'}
        return snapshot
    @atomic
    async def acknowledge_v2(self,data,review=False):
        self.permission(data.company_id)
        if review:await self.prepare_review(data)
        else:
            old,proof=await self.begin(data,'supplier_invoice_v2',data.branch_id);self.permission(data.company_id)
            if old:return old
        require_posting();await self.branch(data.company_id,data.branch_id)
        snapshot=await self.quote(data)
        fresh=await self.current_context(data.company_id,data.branch_id);self.permission(data.company_id)
        require_posting();await require_new_write(self.db,data.company_id)
        if not review and fresh!=proof:raise HTTPException(403,'Invoice authority/register changed while waiting')
        review_digest=digest(canonical(snapshot))
        if review:
            direct=converted(D(snapshot['amount_original']),D(snapshot['exchange_rate_snapshot']))
            return {'review_only':True,'reserves_nothing':True,'review_sha256':review_digest,'snapshot':snapshot,'independently_rounded_conversion_base':money_text(direct,2),'source_allocation_rounding_difference_base':money_text(D(snapshot['amount_base'])-direct,2)}
        if review_digest!=data.expected_review_sha256 or D(snapshot['amount_base'])!=data.expected_amount_base:raise HTTPException(409,'Original matching/variance budgets changed; review the retained request')
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='supplier_invoice_v2',state='acknowledged',payload=snapshot);self.db.add(row);await self.db.flush([row])
        invoice=Invoice(id=row.id,company_id=data.company_id,branch_id=data.branch_id,supplier_id=UUID(snapshot['supplier_id']),po_id=data.po_id,evidence_id=data.evidence_id,reference=data.reference,currency_code=snapshot['currency_code'],currency_places=snapshot['currency_places'],base_currency_code=snapshot['base_currency_code'],exchange_rate=D(snapshot['exchange_rate_snapshot']),amount_original=D(snapshot['amount_original']),amount_base=D(snapshot['amount_base']));self.db.add(invoice);await self.db.flush([invoice])
        self.db.add_all([Match(invoice_id=row.id,receipt_id=UUID(r['receipt_id']),line_id=UUID(r['line_id']),quantity=D(r['quantity']),payload=r) for r in snapshot['matches']])
        return await self.finish(data,'supplier_invoice_v2',row,proof)
    @atomic
    async def apply_v2(self,data,review=False):
        self.permission(data.company_id)
        if review:await self.prepare_review(data)
        else:
            old,proof=await self.begin(data,'supplier_application_v2',data.branch_id);self.permission(data.company_id)
            if old:return old
        require_posting();await self.branch(data.company_id,data.branch_id);await lock(self.db,data.company_id,data.supplier_id)
        credit=await self.db.get(Entry,data.credit_id);invoice=await self.db.get(Invoice if data.invoice_contract=='v2' else Entry,data.invoice_id)
        if not credit or credit.kind!='credit' or not invoice or data.invoice_contract=='legacy' and invoice.kind!='invoice' or any(r.company_id!=data.company_id or r.branch_id!=data.branch_id or r.supplier_id!=data.supplier_id for r in [credit,invoice]):raise HTTPException(403,'Original credit/payable scope differs')
        if (credit.currency_code,credit.currency_places,credit.base_currency_code)!=(invoice.currency_code,invoice.currency_places,invoice.base_currency_code):raise HTTPException(409,'Cross-native application remains unavailable')
        if data.amount_original!=data.amount_original.quantize(D(1).scaleb(-credit.currency_places)):raise HTTPException(422,'Use saved original credit precision')
        cu,cb=await used(self.db,credit=credit.id);iu,ib=await used(self.db,invoice=invoice.id,contract=data.invoice_contract)
        if cu+data.amount_original>credit.amount_original or iu+data.amount_original>invoice.amount_original:raise HTTPException(409,'Original credit/payable remaining capacity exceeded')
        c=fraction(credit.amount_base,cu+data.amount_original,credit.amount_original)-cb;i=fraction(invoice.amount_base,iu+data.amount_original,invoice.amount_original)-ib
        fresh=await self.current_context(data.company_id,data.branch_id);self.permission(data.company_id)
        require_posting();await require_new_write(self.db,data.company_id)
        if not review and fresh!=proof:raise HTTPException(403,'Application authority/register changed while waiting')
        if review:return {'review_only':True,'reserves_nothing':True,'expected_credit_base':str(c),'expected_invoice_base':str(i),'variance_base':str(c-i),'payment_moved':False}
        if (c,i)!=(data.expected_credit_base,data.expected_invoice_base):raise HTTPException(409,'Combined original allocation changed; review the retained request')
        payload={'contract_version':'supplier-application-v2','supplier_id':str(data.supplier_id),'credit_id':str(credit.id),'invoice_id':str(invoice.id),'invoice_contract':data.invoice_contract,'currency_code':credit.currency_code,'currency_places':credit.currency_places,'base_currency_code':credit.base_currency_code,'amount_original':str(data.amount_original),'credit_used_before':str(cu),'invoice_used_before':str(iu),'credit_base':str(c),'invoice_base':str(i),'variance_base':str(c-i),'payment_moved':False,'provider_confirmed':False,'scope':'noncash original credit application; not settlement'}
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=data.branch_id,kind='supplier_application_v2',state='recorded',payload=payload);self.db.add(row);await self.db.flush([row])
        self.db.add(Applied(id=row.id,company_id=data.company_id,branch_id=data.branch_id,supplier_id=data.supplier_id,credit_id=credit.id,legacy_invoice_id=invoice.id if data.invoice_contract=='legacy' else None,invoice_v2_id=invoice.id if data.invoice_contract=='v2' else None,amount_original=data.amount_original,credit_base=c,invoice_base=i,variance_base=c-i))
        return await self.finish(data,'supplier_application_v2',row,proof)
    async def preview(self,data,application=False):
        try:return await (self.apply_v2(data,True) if application else self.acknowledge_v2(data,True))
        finally:await self.db.rollback()

router=APIRouter(prefix='/inventory/workflows/supplier-matching',route_class=BoundedEvidenceRoute,tags=['Versioned supplied invoices'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return InvoiceServiceV2(db,actor)
@router.post('/invoices/review')
async def review_invoice(data:InvoiceInputV2,svc=Depends(service)):return await guarded(svc.preview(data))
@router.post('/invoices')
async def invoice(data:InvoiceInputV2,svc=Depends(service)):return await guarded(svc.acknowledge_v2(data))
@router.post('/applications/review')
async def review_application(data:ApplicationInputV2,svc=Depends(service)):return await guarded(svc.preview(data,True))
@router.post('/applications')
async def application(data:ApplicationInputV2,svc=Depends(service)):return await guarded(svc.apply_v2(data))
