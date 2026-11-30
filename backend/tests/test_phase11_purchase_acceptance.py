"""Configured native precisions, multi-position revisions and live authority contention."""
import asyncio,unittest
from uuid import uuid4,UUID
from datetime import datetime,timezone
from decimal import Decimal as D
from unittest.mock import patch
from sqlalchemy import select,func,update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import CompanySetting,CompanyCurrency,CurrencyExchangeRate,Product,InventoryBalance,InventoryMovement,SupplierLedgerEntry,WorkflowCommand,WorkflowRecord,User
from app.auth.dependencies import AuthActor
from app.workflows.procurement import ProcurementService
from app.workflows.schema import SupplierReturnInput
import test_phase11_return_plans as fixtures

class PurchaseAcceptanceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.ReturnPlanTests.asyncSetUp
    cleanup=fixtures.ReturnPlanTests.cleanup
    draft=fixtures.ReturnPlanTests.draft
    post=fixtures.ReturnPlanTests.post
    stock=fixtures.ReturnPlanTests.stock
    seed=fixtures.ReturnPlanTests.seed
    plan=fixtures.ReturnPlanTests.plan
    transition=fixtures.ReturnPlanTests.transition
    raw=fixtures.ReturnPlanTests.raw

    async def test_configured_zero_to_four_place_inclusive_gross_multi_position_edit_and_residuals(self):
        initial=await self.draft();supplier=initial['payload']['supplier_id']
        settings=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();settings.multi_currency_enabled=True
        other=Product(company_id=self.c,name='Synthetic other purchasing position',selling_price=5,cost_price=1,stock_qty=0);self.db.add(other);await self.db.commit();other_id=other.id
        for places in range(5):
            currency=CompanyCurrency(company_id=self.c,code='PFX'+str(places),display_name='Synthetic precision '+str(places),symbol='X',decimal_places=places,active=True,is_base=False);self.db.add(currency);await self.db.flush();currency_id=currency.id
            rate=CurrencyExchangeRate(company_id=self.c,currency_id=currency.id,currency_code=currency.code,foreign_units_per_base=D('3.7'),effective_at=datetime.now(timezone.utc));self.db.add(rate);await self.db.commit();rate_id=rate.id
            ids=[str(uuid4()),str(uuid4())];quantum=D(1).scaleb(-places)
            body={'company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'supplier_id':supplier,'contract_version':'purchase-terms-v2','lines':[{'line_id':ids[0],'product_id':str(self.p),'quantity':'3.001','unit':'each','unit_cost':'0'},{'line_id':ids[1],'product_id':str(other_id),'quantity':'2','unit':'each','unit_cost':'0'}],
                'terms':{'expected_delivery_on':None,'currency_code':'PFX'+str(places),'currency_places':places,'base_currency_code':'USD','exchange_rate_id':str(rate_id),'exchange_rate_snapshot':'3.7','tax_rate':'17.5','tax_inclusive':True,'inventory_cost_basis':'gross','prices':[{'line_id':ids[0],'unit_price':str(D(7)+quantum)},{'line_id':ids[1],'unit_price':str(D(11)+quantum)}]}}
            reviewed=await self.post('/purchase-orders/v2/review',body);body['lines']=reviewed['lines']
            po=await self.post('/purchase-orders/v2',body)
            edit={**body,'request_id':str(uuid4()),'version':po['version'],'terms':{**body['terms'],'expected_delivery_on':'2027-01-03'}}
            path=f"/api/inventory/workflows/purchase-orders/{po['id']}/terms-v2"
            response=await self.client.put(path,json=edit);self.assertEqual(response.status_code,200,response.text);replay=await self.client.put(path,json=edit);self.assertEqual(response.content,replay.content);edited=response.json()
            self.assertEqual(edited['payload']['financial_terms']['expected_delivery_on'],'2027-01-03');self.assertEqual(edited['payload']['financial_terms']['inventory_cost_basis'],'gross')
            approval={'request_id':str(uuid4()),'version':edited['version']}
            if places==4:
                current=await self.db.get(CompanyCurrency,currency_id);current.decimal_places=3;await self.db.commit();await self.post(f"/purchase-orders/{po['id']}/approve",approval,409)
                current=await self.db.get(CompanyCurrency,currency_id);current.decimal_places=4;await self.db.commit()
            approved=await self.post(f"/purchase-orders/{po['id']}/approve",approval)
            self.db.add(CurrencyExchangeRate(company_id=self.c,currency_id=currency_id,currency_code='PFX'+str(places),foreign_units_per_base=D('99'),effective_at=datetime.now(timezone.utc)));await self.db.commit()
            snapshots=[]
            for quantities in [('1','.667'),('2.001','1.333')]:
                result=await self.post(f"/purchase-orders/{po['id']}/receive",{'version':approved['version'] if not snapshots else result['order']['version'],'reference':'Synthetic precision receipt '+str(places),'lines':[{'line_id':key,'quantity':quantity} for key,quantity in zip(ids,quantities)]});snapshots.append(result['financial_allocations'])
                for received in result['lines']:
                    movement=await self.db.get(InventoryMovement,UUID(received['movement_id']))
                    original=next(row for row in approved['payload']['lines'] if row['line_id']==received['line_id'])
                    self.assertEqual(D(movement.unit_cost),D(original['unit_cost']))
                    self.assertEqual(D(movement.quantity),D(received['base_quantity']))
            for original in approved['payload']['financial_terms']['rows']:
                for key in ['net_original','tax_original','gross_original','net_base','tax_base','gross_base','inventory_value_base']:
                    actual=sum((D(row[key]) for snapshot in snapshots for row in snapshot['rows'] if row['line_id']==original['line_id']),D(0));self.assertEqual(actual,D(original[key]),(places,key))
            self.assertEqual((await self.client.put(path,json=edit)).content,response.content)
        self.assertEqual(await self.stock(),D('115.005'))
        self.assertEqual((await self.db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.c,InventoryBalance.product_id==other_id))).scalar_one(),D('10'))
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),20)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(SupplierLedgerEntry).where(SupplierLedgerEntry.company_id==self.c))).scalar_one(),0)

    async def test_revocation_while_waiting_cannot_post_an_approved_original(self):
        await self.seed();plan=await self.plan();plan=await self.transition(plan,'review');plan=await self.transition(plan,'approve');await self.db.commit();await self.transaction.commit()
        from app.workflows import return_plans
        original=return_plans.approved_plan;entered=asyncio.Event();release=asyncio.Event()
        async def paused(*args):entered.set();await release.wait();return await original(*args)
        async def post():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await ProcurementService(db,actor).supplier_return(UUID(self.po),SupplierReturnInput(**self.original))
                except Exception as error:return error
        with patch.object(return_plans,'approved_plan',new=paused):
            task=asyncio.create_task(post());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:await db.execute(update(User).where(User.id==self.u).values(session_version=User.session_version+1));await db.commit()
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertEqual(await self.stock(),103)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.original['request_id'])))
        row=await self.db.get(WorkflowRecord,UUID(plan['id']));self.assertEqual(row.state,'approved')
