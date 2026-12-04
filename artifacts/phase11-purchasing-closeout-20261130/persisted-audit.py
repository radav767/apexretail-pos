"""Read-only synthetic persistence audit for uncovered lot attribution/native residuals."""
import asyncio,os,json
from uuid import UUID
from decimal import Decimal as D
from sqlalchemy import select,func,text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.models import Company,WorkflowRecord,WorkflowCommand,InventoryMovement,ProductBatch,BatchAllocation,VariantInventoryBalance,SupplierInvoiceV2,SupplierLedgerEntry,SupplierApplicationV2
url=make_url(os.environ['DATABASE_URL']);assert os.environ['APP_ENV']=='test' and url.database=='apexretail_phase7c_test_phase7e' and not url.host and url.query['host']=='/tmp/apex-phase11-permissions-pg-4ze57fos' and url.query['port']=='55445'
async def main():
 engine=create_async_engine(url);factory=async_sessionmaker(engine,expire_on_commit=False)
 try:
  async with factory() as db:
   await db.execute(text('SET TRANSACTION READ ONLY'))
   # Scope only the actual four-native first-party fixture references, never arbitrary records.
   candidates=(await db.execute(select(SupplierInvoiceV2.company_id).where(SupplierInvoiceV2.reference.like('SYN-ORIGINAL-INVOICE-%')).group_by(SupplierInvoiceV2.company_id).having(func.count()==4))).scalars().all();completed=[]
   for company_id in candidates:
    company=await db.get(Company,company_id);assert company.name=='Synthetic purchasing acceptance'
    invoices=(await db.execute(select(SupplierInvoiceV2).where(SupplierInvoiceV2.company_id==company_id,SupplierInvoiceV2.reference.like('SYN-ORIGINAL-INVOICE-%')))).scalars().all()
    # Incomplete interrupted fixtures are not accepted. Read-only completeness filter only.
    counts=(await db.execute(select(func.count()).select_from(SupplierApplicationV2).where(SupplierApplicationV2.company_id==company_id))).scalar_one()
    if counts!=12:continue
    summaries=[]
    for invoice in invoices:
     record=await db.get(WorkflowRecord,invoice.id);match=record.payload['matches'][0];receipt=await db.get(WorkflowCommand,UUID(match['receipt_id']));source=receipt.result['financial_allocations']['rows'][0]
     returns=(await db.execute(select(WorkflowCommand).where(WorkflowCommand.company_id==company_id,WorkflowCommand.record_id==invoice.po_id,WorkflowCommand.kind=='supplier_return'))).scalars().all();assert len(returns)==2
     assert {r.result['receipt_id'] for r in returns}=={str(receipt.request_id)}
     batch=await db.get(ProductBatch,UUID(match['batch_id']));assert batch.company_id==company_id and batch.branch_id==invoice.branch_id and batch.variant_id==UUID(match['variant_id']) and batch.quantity==0
     balance=(await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.company_id==company_id,VariantInventoryBalance.branch_id==invoice.branch_id,VariantInventoryBalance.variant_id==batch.variant_id))).scalar_one();assert balance.quantity==0
     movement_ids=[UUID(receipt.result['lines'][0]['movement_id']),*[UUID(r.result['movement_id']) for r in returns]]
     movements=(await db.execute(select(InventoryMovement).where(InventoryMovement.id.in_(movement_ids)))).scalars().all();assert len(movements)==3
     allocations=(await db.execute(select(BatchAllocation).where(BatchAllocation.movement_id.in_(movement_ids)))).scalars().all();assert len(allocations)==3 and {a.batch_id for a in allocations}=={batch.id};assert sum((a.quantity for a in allocations),D(0))==0
     assert sum((m.after_qty-m.before_qty for m in movements),D(0))==0
     assert sorted(a.quantity for a in allocations)==[D(-4),D(-2),D(6)]
     original_movement=next(m for m in movements if m.movement_type=='grn');assert original_movement.unit_cost==D(match['movement_unit_cost']) and original_movement.unit_cost!=D(88)
     for key in ['net_original','tax_original','gross_original','net_base','tax_base','gross_base','inventory_value_base']:
      assert sum((D(r.result['financial_claim']['allocation'][key]) for r in returns),D(0))==D(source[key])
     for returned in returns:
      claim=returned.result['financial_claim'];assert claim['currency_code']==invoice.currency_code and claim['currency_places']==invoice.currency_places and D(claim['exchange_rate_snapshot'])==2 and claim['payment_moved'] is False
     credits=(await db.execute(select(SupplierLedgerEntry).where(SupplierLedgerEntry.company_id==company_id,SupplierLedgerEntry.po_id==invoice.po_id,SupplierLedgerEntry.kind=='credit'))).scalars().all();assert len(credits)==3
     applications=(await db.execute(select(SupplierApplicationV2).where(SupplierApplicationV2.invoice_v2_id==invoice.id))).scalars().all();assert len(applications)==3
     assert sum((r.amount_original for r in credits),D(0))==sum((r.amount_original for r in applications),D(0))==invoice.amount_original
     assert sum((r.amount_base for r in credits),D(0))==sum((r.credit_base for r in applications),D(0))==sum((r.invoice_base for r in applications),D(0))==invoice.amount_base
     summaries.append({'precision':invoice.currency_places,'original_rate':'2','batch_original_attribution_deltas':['6','-2','-4'],'batch_and_variant_final_quantity':'0','original_receipt_movement_unchanged':True,'native_tax_base_inventory_credit_application_residuals_conserved':True})
    assert {r['precision'] for r in summaries}=={0,1,2,3};completed.append({'synthetic_company_id':str(company_id),'native_cases':sorted(summaries,key=lambda r:r['precision'])})
   assert len(completed)>=2,'Expected both actual successful browser fixture companies'
   assert (await db.execute(text('SHOW transaction_read_only'))).scalar_one()=='on'
   print(json.dumps({'synthetic_only':True,'read_only_transaction_verified':True,'companies_with_complete_native_workflows':completed,'browser_run_acceptance_inferred_from_this_audit':False,'production_changed':False},indent=2));await db.rollback()
 finally:await engine.dispose()
asyncio.run(main())
