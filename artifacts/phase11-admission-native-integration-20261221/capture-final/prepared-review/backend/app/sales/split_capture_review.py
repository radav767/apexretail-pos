"""Nonpersisting projection through the existing ordinary/split sale writer.

No pricing/tax/credit calculator lives here. Tracked stock is never mutated, and
missing bootstrap state fails closed. Only the capture service may later post.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.sql.elements import TextClause
from app.models import AuditEvent, InventoryBalance, VariantInventoryBalance, ProductBatch, BatchAllocation
from app.accounting.planning import amount, tenders
from app.currencies.repository import CurrencyRepository
from app.currencies.service import CurrencyService
from app.workflows.core import WorkflowService
from .commands import normalized
from .schema import SaleOut
from .service import SalesService, VALID_PRODUCT_UNITS
from .split import SplitRepository
from .split_schema import SplitSaleCreate


def source_json(value):
    return json.dumps(normalized(value),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def public_review_items(items,actor):
    """Receipt-visible fields plus explicitly authorized original cost evidence.

    The internal source hash keeps unredacted cost provenance. Public projection
    uses the existing receipt DTO allowlist so future ORM fields cannot silently
    expose cost/profit metadata. No profit is computed or exposed by this review;
    profits_view alone never grants product_costs_view and vice versa.
    """
    from app.products.router import can_view_product_cost
    from .schema import SaleItemOut
    allowed=set(SaleItemOut.model_fields)
    if can_view_product_cost(actor):allowed.update({'unit_cost','line_cost','cost_snapshot_available'})
    return [{key:value for key,value in row.items() if key in allowed} for row in items]

class ReviewDB:
    """Trusted SELECTs only; deliberate business writes/bootstrap are rejected."""
    def __init__(self, db): self.real=db; self.audit=[]
    async def execute(self, statement, *args, **kwargs):
        safe=getattr(statement,'is_select',False)
        if isinstance(statement,TextClause):
            # Only the fixed native command/tender advisory-lock query is needed.
            safe=statement.text.strip() in {
                'SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))',
                'SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'}
        if not safe: raise HTTPException(409,'Review refused a database write; no sale was posted')
        with self.real.no_autoflush: return await self.real.execute(statement,*args,**kwargs)
    async def get(self,*args,**kwargs):
        with self.real.no_autoflush: return await self.real.get(*args,**kwargs)
    async def refresh(self,*args,**kwargs):
        with self.real.no_autoflush: return await self.real.refresh(*args,**kwargs)
    def add(self,row):
        if not isinstance(row,AuditEvent): raise HTTPException(409,'Review requires existing configuration; no bootstrap or business row was saved')
        self.audit.append(row)
    def add_all(self,rows):
        for row in rows:self.add(row)
    async def flush(self,*args,**kwargs): raise HTTPException(409,'Review cannot flush business or configuration changes')
    async def commit(self): raise HTTPException(409,'Review cannot commit business or configuration changes')

class ReviewRepository(SplitRepository):
    def __init__(self,db,input):
        super().__init__(ReviewDB(db));self.input=input;self.clones={};self.originals={};self.source=None;self.native=None;self.saved_items=None;self.outstanding=None;self.lot_evidence=[];self.batch_allocations=[];self.return_holds=[];self.business_days={}
    async def begin_command(self,data,actor):
        self.command_actor=actor
        from .commands import begin_review
        return await begin_review(self.db,data,actor)
    def clone(self,row):
        if row is None:return None
        key=(type(row),row.id)
        if key not in self.clones:
            values={column.key:deepcopy(getattr(row,column.key)) for column in inspect(type(row)).columns}
            self.originals[key]=deepcopy(values);self.clones[key]=type(row)(**values)
        return self.clones[key]
    async def get_product(self,company_id,product_id):
        row=await super().get_product(company_id,product_id)
        if row.product_type in {'composite','bundle'}:raise HTTPException(409,'Recipes and bundles are not qualified for split capture')
        unit=(row.unit or 'each').strip().lower()
        if unit not in VALID_PRODUCT_UNITS or any(item.selling_unit is not None and item.selling_unit!=unit for item in self.input.items if item.product_id==row.id):raise HTTPException(409,'Only the configured original base selling unit is qualified')
        return self.clone(row)
    async def get_variant(self,*args):return self.clone(await super().get_variant(*args))
    async def get_balance(self,company,branch,product):
        row=(await self.db.execute(select(InventoryBalance).where(InventoryBalance.company_id==company,InventoryBalance.branch_id==branch.id,InventoryBalance.product_id==product.id,InventoryBalance.active.is_(True),InventoryBalance.deleted.is_(False)).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if row is None:raise HTTPException(409,'Review requires existing branch stock; no balance was initialized')
        return self.clone(row)
    async def get_variant_balance(self,company,branch,product,variant):
        row=(await self.db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.company_id==company,VariantInventoryBalance.branch_id==branch.id,VariantInventoryBalance.product_id==product,VariantInventoryBalance.variant_id==variant,VariantInventoryBalance.deleted.is_(False)).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if row is None:raise HTTPException(409,'Review requires existing variant stock; no balance was initialized')
        return self.clone(row)
    async def sync_product_total(self,product):return product.stock_qty
    async def customer_outstanding(self,*args):
        self.outstanding=await super().customer_outstanding(*args);return self.outstanding
    def record_command(self,*args):pass
    async def prepare_split(self,data,actor,total,*,shift=None):
        repo=CurrencyRepository(self.db);service=CurrencyService(repo);rows=[];inputs=[]
        for leg in self.input.tenders:
            snapshot=await service.resolve_snapshot(data.company_id,leg.method,leg.currency_code,leg.applied_original)
            currency=snapshot['currency'];amount(leg.applied_original,currency.decimal_places)
            rate=Decimal(snapshot['exchange_rate_snapshot'])
            tender=leg.tendered_original if leg.method=='cash' else leg.applied_original
            if leg.method=='cash':amount(tender,currency.decimal_places)
            rows.append({'id':leg.id,'method':leg.method,'currency_code':currency.code,'applied_original':leg.applied_original,'tendered_original':leg.tendered_original,'exchange_rate_snapshot':rate,'exchange_rate_id':snapshot['exchange_rate_id']})
            inputs.append({'id':leg.id,'method':leg.method,'currency':currency.code,'places':currency.decimal_places,'applied':leg.applied_original,'tendered':tender,'rate':rate})
        plan=tenders(total,2,inputs);allocations={r['id']:r for r in plan['legs']}
        for row in rows:row['applied_base']=allocations[str(row['id'])]['applied_base']
        # A native, full strict DTO is prepared and validated by the original repo.
        native=data.model_copy(deep=True);native.expected_total=total
        native=SplitSaleCreate.model_validate({**native.model_dump(),'tenders':rows})
        result=await super().prepare_split(native,actor,total,shift=shift)
        self.native=native
        return result
    async def project_lots(self,movements):
        from app.business_operations.batches import allocate_batch_movements,pending_return_quantity,business_today
        from uuid import uuid4
        facade=BatchReviewDB(self)
        for movement in movements:
            if movement.id is None:movement.id=uuid4()
            held=await pending_return_quantity(self.db,movement.company_id,movement.branch_id,movement.product_id,movement.variant_id)
            self.return_holds.append({'product_id':movement.product_id,'variant_id':movement.variant_id,'quantity':held})
            self.business_days[str(movement.company_id)]=str(await business_today(self.db,movement.company_id))
        await allocate_batch_movements(facade,movements)
    async def save_sale(self,sale,items,*args,**kwargs):
        await self.project_lots(args[2]);self.saved_items=items;return sale
    async def save_credit_sale(self,sale,items,*args,**kwargs):
        await self.project_lots(args[2]);self.saved_items=items;return sale

class BatchReviewDB:
    """Only the existing negative-sale lot hook; its flush/add are memory-only.

    Generic ReviewDB still refuses all flush and business add calls. This narrow
    adapter accepts only transient negative BatchAllocation evidence, never a
    balance/lot/hold writer, and verifies the real session is untouched.
    """
    def __init__(self,repo):self.repo=repo
    async def execute(self,statement,*args,**kwargs):
        result=await self.repo.db.execute(statement,*args,**kwargs)
        descriptions=getattr(statement,'column_descriptions',[])
        if len(descriptions)==1 and descriptions[0].get('expr') is ProductBatch:
            rows=[self.repo.clone(row) for row in result.scalars().all()]
            class Rows:
                def scalars(self):return self
                def all(self):return rows
            return Rows()
        return result
    async def get(self,*args,**kwargs):return await self.repo.db.get(*args,**kwargs)
    async def flush(self,*args,**kwargs):
        real=self.repo.db.real
        if real.new or real.dirty or real.deleted:raise HTTPException(409,'Lot review detected a persistent mutation')
    def add(self,row):
        if not isinstance(row,BatchAllocation) or row.quantity>=0:raise HTTPException(409,'Lot review cannot create balances, holds or persistent business rows')
        self.repo.batch_allocations.append({'batch_id':row.batch_id,'quantity':row.quantity})

async def project(db,actor,input):
    if db.new or db.dirty or db.deleted:raise HTTPException(409,'Split review requires a clean isolated transaction')
    from .split_capture import current
    context=await current(db,actor,input)
    if not actor.pos_session or context['device_id']!=input.device_id or context['assignment_revision']!=input.assignment_revision:raise HTTPException(403,'Current opaque POS register is required')
    from app.employees.permissions import has_permission
    if not has_permission(actor.permissions,'sales_process'):raise HTTPException(403,'Sales permission is required')
    if input.discount_amount and not has_permission(actor.permissions,'sales_discount'):raise HTTPException(403,'Reviewed split capture cannot consume manager approval')
    # Placeholder totals exist only within the nonpersisting projection. They never
    # form a client post/proof; prepare_split replaces them from authoritative total.
    dummy=[{'id':r.id,'method':r.method,'currency_code':r.currency_code,'applied_original':r.applied_original,'tendered_original':r.tendered_original,'applied_base':'.01','exchange_rate_snapshot':'1'} for r in input.tenders]
    data=SplitSaleCreate(contract_version='split-v2',company_id=input.company_id,branch_id=input.branch_id,device_id=input.device_id,assignment_revision=input.assignment_revision,currency_config_version=input.currency_config_version,customer_id=input.customer_id,shift_id=input.shift_id,client_sale_id=input.client_sale_id,items=[r.model_dump() for r in input.items],discount_amount=input.discount_amount,sale_discount_amount=input.sale_discount_amount,expected_total='.01',tenders=dummy)
    repo=ReviewRepository(db,input)
    # The existing native begin_command owns sale/tender locks BEFORE the first
    # product/stock lock. Unit validation stays in get_product at that boundary;
    # never preload row locks here and invert tender→product lock order.
    sale=await SalesService(repo).create_sale(data,actor=actor)
    if repo.native is None or repo.saved_items is None:raise HTTPException(409,'This identity already has native evidence; recover its original capture')
    final=await current(db,actor,input)
    if final!=context:raise HTTPException(403,'Actor/register changed while reviewing; nothing was posted')
    if db.new or db.dirty or db.deleted:raise HTTPException(409,'Review detected unexpected tracked changes; nothing was posted')
    summary={key:getattr(sale,key) for key in ('company_id','branch_id','device_id','employee_id','customer_id','customer_name_snapshot','customer_code_snapshot','price_level_name_snapshot','shift_id','base_currency_code','subtotal_amount','tax_name','tax_rate','tax_amount','tax_inclusive','total_amount','discount_amount','sale_discount_amount','amount_received','change_due','shop_name_snapshot','shop_address_snapshot','branch_name_snapshot','pos_name_snapshot','pos_number_snapshot','receipt_footer_snapshot')}
    items=[{column.key:getattr(row,column.key) for column in inspect(type(row)).columns if column.key not in {'id','sale_id','created_at','updated_at'}} for row in repo.saved_items]
    # Initial stock evidence, not clones modified by the projection. Product
    # mutable media/metadata are deliberately omitted from the bounded source.
    stocks=[]
    for (kind,key),row in repo.originals.items():
        stocks.append({'table':kind.__tablename__,'id':key,**{name:row[name] for name in ('quantity','stock_qty','active','deleted','unit','product_type','selling_price','cost_price','name','track_inventory','tax_rate','tax_exempt','expires_on','code','variant_id','product_id','branch_id') if name in row}})
    stocks.sort(key=lambda row:(row['table'],str(row['id'])))
    source={'summary':summary,'items':items,'native':repo.native.model_dump(),'stock_sources':stocks,'customer_outstanding':repo.outstanding,'batch_allocations':repo.batch_allocations,'return_holds':repo.return_holds,'business_days':repo.business_days}
    digest=hashlib.sha256(source_json(source).encode()).hexdigest()
    # model_dump json preserves exact Decimal strings in the native full DTO.
    return {'contract_version':'split-capture-review-v1','review_only':True,'posting_enabled':False,'release_enabled':False,'request_id':str(input.request_id),'client_sale_id':str(input.client_sale_id),'review_input':input.model_dump(mode='json'),'review_sha256':digest,'expires_at':(datetime.now(timezone.utc)+timedelta(seconds=120)).isoformat().replace('+00:00','Z'),'original_v2':repo.native.model_dump(mode='json'),'summary':json.loads(source_json(summary)),'items':json.loads(source_json(public_review_items(items,actor))),'tenders':json.loads(source_json(repo.split_plan['rows']))}
