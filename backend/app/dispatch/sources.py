"""Strict proof readers. No stock/payment writes and no guessed legacy ownership."""
from decimal import Decimal
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from app.models import Sale,SaleItem,SaleCommandReceipt,InventoryMovement,AuditEvent,WorkflowRecord,BatchAllocation
from app.printing.service import digest

def movement_snapshot(row):
    return {'id':str(row.id),'branch_id':str(row.branch_id),'product_id':str(row.product_id),'variant_id':str(row.variant_id) if row.variant_id else None,'type':row.movement_type,'quantity':str(row.quantity),'before':str(row.before_qty),'after':str(row.after_qty),'reference':row.reference}

async def source(db,company,branch,kind,id):
    if kind=='sale':
        sale=(await db.execute(select(Sale).where(Sale.id==id,Sale.company_id==company,Sale.branch_id==branch).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        proof=(await db.execute(select(SaleCommandReceipt).where(SaleCommandReceipt.company_id==company,SaleCommandReceipt.sale_id==id))).scalar_one_or_none()
        if not sale or not proof or sale.original_sale_id or sale.status!='completed' or proof.branch_id!=branch or sale.client_sale_id!=proof.client_sale_id:raise HTTPException(409,'A completed sale with immutable transaction proof is required')
        if (await db.execute(select(Sale.id).where(Sale.company_id==company,Sale.original_sale_id==id).limit(1))).first():raise HTTPException(409,'Refunded source requires fulfillment reconciliation')
        items=(await db.execute(select(SaleItem).where(SaleItem.sale_id==id).order_by(SaleItem.id))).scalars().all()
        movements=(await db.execute(select(InventoryMovement).where(InventoryMovement.company_id==company,InventoryMovement.branch_id==branch,InventoryMovement.reference==sale.receipt_number))).scalars().all()
        seen=set();lines=[]
        for item in items:
            key=(item.product_id,item.variant_id)
            matches=[m for m in movements if (m.product_id,m.variant_id)==key and m.movement_type==('variant_sale' if item.variant_id else 'sale')]
            if key in seen or len(matches)!=1 or Decimal(matches[0].quantity)!=Decimal(item.quantity) or Decimal(matches[0].before_qty)-Decimal(matches[0].after_qty)!=Decimal(item.quantity):raise HTTPException(409,'Ambiguous, recipe, lot or non-stock source proof requires separate acceptance')
            seen.add(key);m=matches[0]
            lines.append({'line_id':str(item.id),'product_id':str(item.product_id),'variant_id':str(item.variant_id) if item.variant_id else None,'name':item.product_name,'variant_name':item.variant_name_snapshot,'quantity':str(item.quantity),'unit':item.selling_unit,'movement_ids':[str(m.id)]})
        if not lines or len(movements)!=len(lines):raise HTTPException(409,'Source movement ownership is incomplete')
        value={'source_kind':kind,'source_id':str(id),'reference':sale.receipt_number,'branch_id':str(branch),'command_hash':proof.payload_hash,'original_command':{'request_id':str(proof.client_sale_id),'actor_type':proof.actor_type,'actor_id':str(proof.actor_id),'device_id':str(proof.device_id) if proof.device_id else None,'assignment_revision':proof.assignment_revision},'lines':lines}
    else:
        proof=(await db.execute(select(AuditEvent).where(AuditEvent.company_id==company,AuditEvent.action=='inventory_transfer_committed_v1',AuditEvent.details['request_id'].as_string()==str(id)))).scalar_one_or_none()
        if not proof:raise HTTPException(409,'An immutable completed transfer request is required')
        details=proof.details
        if details.get('command_version')!=2 or not details.get('command_actor_id') or details.get('command_actor_type') not in {'user','employee'}:raise HTTPException(409,'Original transfer command has incomplete immutable identity proof')
        request=details.get('request',{})
        if request.get('source_branch_id')!=str(branch):raise HTTPException(403,'Transfer source location differs')
        ids=[UUID(v) for v in details.get('movement_ids',[])]
        movements=(await db.execute(select(InventoryMovement).where(InventoryMovement.company_id==company,InventoryMovement.id.in_(ids)))).scalars().all()
        lines=[]
        for item in request.get('items',[]):
            matches=[m for m in movements if str(m.product_id)==item['product_id'] and str(m.variant_id or '')==item.get('variant_id','')]
            out=[m for m in matches if m.movement_type=='transfer_out' and str(m.branch_id)==str(branch)]
            incoming=[m for m in matches if m.movement_type=='transfer_in' and str(m.branch_id)==request.get('destination_branch_id')]
            q=Decimal(item['quantity'])
            if len(out)!=1 or len(incoming)!=1 or any(Decimal(m.quantity)!=q for m in matches) or Decimal(out[0].before_qty)-Decimal(out[0].after_qty)!=q or Decimal(incoming[0].after_qty)-Decimal(incoming[0].before_qty)!=q:raise HTTPException(409,'Original completed transfer pair requires reconciliation')
            lines.append({'line_id':str(out[0].id),'product_id':item['product_id'],'variant_id':item.get('variant_id'),'name':out[0].product_name,'quantity':str(q),'unit':'original_stock_unit','movement_ids':[str(out[0].id),str(incoming[0].id)]})
        if not lines or len(movements)!=len(lines)*2 or len(ids)!=len(movements):raise HTTPException(409,'Original transfer movement proof is incomplete')
        value={'source_kind':kind,'source_id':str(id),'reference':out[0].reference,'branch_id':str(branch),'destination_branch_id':request['destination_branch_id'],'command_hash':details['payload_hash'],'original_command':{'request_id':str(id),'actor_type':details['command_actor_type'],'actor_id':details['command_actor_id'],'device_id':str(proof.device_id) if proof.device_id else None,'assignment_revision':details.get('command_device_revision')},'lines':lines}
    if (await db.execute(select(BatchAllocation.id).where(BatchAllocation.movement_id.in_([m.id for m in movements])).limit(1))).first():raise HTTPException(409,'Lot-attributed source requires separately qualified fulfillment review')
    value['original_movements']=[movement_snapshot(m) for m in sorted(movements,key=lambda m:str(m.id))]
    return {**value,'ownership_digest':digest(value)}

async def assert_source_refundable(db,company,sale_id):
    """Call under the original Sale FOR UPDATE mutex, before any refund effects."""
    row=(await db.execute(select(WorkflowRecord.id).where(WorkflowRecord.company_id==company,WorkflowRecord.kind=='dispatch',WorkflowRecord.state!='cancelled',WorkflowRecord.payload['source']['source_kind'].as_string()=='sale',WorkflowRecord.payload['source']['source_id'].as_string()==str(sale_id)).limit(1))).first()
    if row:raise HTTPException(409,'Source has active or delivered dispatch allocations; review fulfillment before refunding')
