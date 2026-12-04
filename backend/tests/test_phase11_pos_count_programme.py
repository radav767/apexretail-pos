"""Area2 changed behavior only: scoped presentation and read-only durable-count scan."""
import asyncio,unittest
from uuid import UUID,uuid4
from datetime import date,timedelta
from unittest.mock import patch
from sqlalchemy import select,text,update,func
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from app.main import app
from app.models import User,Product,ProductVariant,ProductBatch,VariantInventoryBalance,WorkflowCommand,InventoryMovement
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.business_settings.pos_preferences import router as preferences_router,SellingPreferencesService,SaveSelling
from app.workflows.count_workspace import router as count_router
import test_phase11_procurement as fixtures

# Test factory integration only. Production wiring is owned by the programme lead.
app.include_router(preferences_router,prefix='/api')
app.include_router(count_router,prefix='/api')

class PosCountProgrammeTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.ProcurementTests.asyncSetUp
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    def body(self,scope='company',version=0,**values):return {'contract_version':'pos-selling-preferences-v1','company_id':str(self.c),'request_id':str(uuid4()),'scope':scope,'version':version,'preferences':values}
    async def save(self,body,status=200,headers=None):
        r=await self.client.put(f'/api/settings/pos-preferences/{self.c}',json=body,headers=headers);self.assertEqual(r.status_code,status,r.text);return r
    async def read(self,**params):
        r=await self.client.get(f'/api/settings/pos-preferences/{self.c}',params=params);self.assertEqual(r.status_code,200,r.text);return r.json()
    async def test_separate_scopes_preserve_legacy_requests_inheritance_and_immutable_proofs(self):
        legacy={'company_id':str(self.c),'request_id':str(uuid4()),'scope':'company','version':0,'preferences':{'selector_view':'cards'}}
        original=await self.client.put(f'/api/settings/preferences/{self.c}',json=legacy);self.assertEqual(original.status_code,200,original.text)
        company=self.body(color_scheme='dark',product_view='list',customer_display='cart');saved=await self.save(company)
        branch={**self.body('branch',checkout_layout='stacked'),'branch_id':str(self.b)};await self.save(branch)
        device_id=str(self.device.id);device={**self.body('device',density='compact'),'branch_id':str(self.b),'device_id':device_id};await self.save(device)
        result=await self.read(branch_id=str(self.b),device_id=device_id);self.assertEqual([result['effective'][key] for key in ['color_scheme','checkout_layout','density']],['dark','stacked','compact']);self.assertEqual(result['sources']['product_view'],'company')
        await self.save({**self.body('device',1),'branch_id':str(self.b),'device_id':device_id});self.assertEqual((await self.read(branch_id=str(self.b),device_id=device_id))['effective']['density'],'comfortable')
        self.assertEqual((await self.save(company)).json(),saved.json());self.assertEqual((await self.client.put(f'/api/settings/preferences/{self.c}',json=legacy)).json(),original.json())
        old=(await self.client.get(f'/api/settings/preferences/{self.c}')).json();self.assertEqual(old['effective'],{'selector_view':'cards','tool_color_scheme':'light'})
        self.assertEqual(await self.stock(),100);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),0)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text('UPDATE workflow_commands SET result=\'{}\'::jsonb WHERE request_id=:id'),{'id':UUID(company['request_id'])})
    async def test_unknown_authority_menu_and_assignment_changes_fail_closed(self):
        await self.save(self.body(posting_enabled=True),422);await self.save(self.body(menu_order=['sales']*6),422);await self.save({**self.body(),'branch_id':str(self.b)},422)
        await self.db.refresh(self.device);device_id=str(self.device.id);body={**self.body('device',terminal_mode='touch'),'branch_id':str(self.b),'device_id':device_id};await self.save(body)
        await self.db.refresh(self.device);self.device.assignment_revision+=1;await self.db.commit();await self.save(body,409)
        current=await self.read(branch_id=str(self.b),device_id=device_id);self.assertEqual(current['effective']['terminal_mode'],'standard');self.assertEqual(current['scopes'][-1]['version'],0)
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.save(self.body(color_scheme='dark'),403,{'Authorization':'Bearer '+denied})
        self.assertEqual((await self.client.get(f'/api/settings/pos-preferences/{uuid4()}')).status_code,403)
    async def test_independent_preference_version_race_has_one_current_owner(self):
        bodies=[self.body(product_view='list'),self.body(product_view='grid')];await self.db.commit();await self.transaction.commit()
        async def work(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await SellingPreferencesService(db,actor).save(SaveSelling(**body))
                except Exception as error:return error
        values=await asyncio.wait_for(asyncio.gather(*(work(body) for body in bodies)),20);self.assertEqual(sum(isinstance(v,dict) for v in values),1,str(values));self.assertEqual(next(v for v in values if not isinstance(v,dict)).status_code,409)
        at=next(i for i,v in enumerate(values) if isinstance(v,dict));self.assertEqual(await work(bodies[at]),values[at])
    async def test_revocation_while_preference_waits_leaves_no_new_record_or_proof(self):
        from app.business_settings import pos_preferences
        original=pos_preferences.dimensions;entered=asyncio.Event();release=asyncio.Event();calls=0;body=self.body(color_scheme='dark');await self.db.commit();await self.transaction.commit()
        async def paused(*args,**kwargs):
            nonlocal calls
            result=await original(*args,**kwargs);calls+=1
            if calls==2:entered.set();await release.wait()
            return result
        async def write():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await SellingPreferencesService(db,actor).save(SaveSelling(**body))
                except Exception as error:return error
        with patch.object(pos_preferences,'dimensions',new=paused):
            task=asyncio.create_task(write());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:await db.execute(update(User).where(User.id==self.u).values(session_version=User.session_version+1));await db.commit()
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
    async def test_scan_ambiguity_preserves_frozen_lots_measurements_and_no_stock_effect(self):
        self.client._transport.raise_app_exceptions=True
        from app.models import Category
        category=Category(company_id=self.c,name='Synthetic physical count category');self.db.add(category);await self.db.flush();self.product.category_id=category.id
        self.product.barcode='SCAN-PARENT';variant=ProductVariant(company_id=self.c,product_id=self.p,name='Original scanned variant',barcode='SCAN-VARIANT',cost_price=2);self.db.add(variant);await self.db.flush();vid=variant.id
        self.db.add(VariantInventoryBalance(company_id=self.c,shop_id=self.shop.id,branch_id=self.b,product_id=self.p,variant_id=vid,quantity=7,reorder_level=0))
        for index,quantity in enumerate([2,5]):self.db.add(ProductBatch(company_id=self.c,branch_id=self.b,product_id=self.p,variant_id=vid,code='LOT-'+str(index),expires_on=date.today()+timedelta(days=60),quantity=quantity))
        await self.db.commit();count=await self.post('/counts',{'branch_id':str(self.b),'scope':'partial','product_ids':[str(self.p)]});before=count['payload']
        path=f'/api/inventory/count-workspace/scan/{self.c}/{count["id"]}'
        r=await self.client.get(path,params={'code':'SCAN-VARIANT'});self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()['matches']),3);self.assertTrue(r.json()['requires_position_choice']);self.assertTrue(r.json()['measures_nothing']);self.assertFalse(r.json()['changes_stock'])
        unknown=await self.client.get(path,params={'code':'OUTSIDE-SCOPE'});self.assertEqual(unknown.json()['matches'],[])
        control=await self.client.get(path,params={'code':'BAD\x00CODE'});self.assertEqual(control.status_code,422)
        current=(await self.client.get(f'/api/inventory/workflows/{self.c}/{count["id"]}')).json();self.assertEqual(current['payload'],before);self.assertEqual(await self.stock(),100)
        self.product.active=False;await self.db.commit();scope=await self.client.get(f'/api/inventory/count-workspace/catalog/{self.c}',params={'branch_id':str(self.b),'search':'SCAN-PARENT','page':1,'page_size':1});self.assertEqual(scope.status_code,200,scope.text);self.assertEqual(scope.json()['selection_contract'],'count-scope-selection-v1');self.assertEqual(scope.json()['items'][0]['id'],str(self.p));self.assertFalse(scope.json()['items'][0]['active']);self.assertEqual(scope.json()['items'][0]['category_name'],'Synthetic physical count category');self.assertIsNone(scope.json()['items'][0]['selling_price']);self.assertNotIn('unit_cost',scope.text)
    async def test_scan_scope_role_tenant_and_current_revocation_denials(self):
        from app.models import Branch
        other=Branch(company_id=self.c,shop_id=self.shop.id,name='Synthetic other count location');self.db.add(other);await self.db.commit();other_id=other.id
        count=await self.post('/counts',{'branch_id':str(other_id),'scope':'partial','product_ids':[str(self.p)]})
        self.employee.permissions={**(self.employee.permissions or {}),'inventory_count':True};await self.db.commit()
        employee=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        foreign=await self.client.get(f'/api/inventory/count-workspace/scan/{self.c}/{count["id"]}',params={'code':'ANY'},headers={'Authorization':'Bearer '+employee});self.assertEqual(foreign.status_code,403,foreign.text)
        wrong=await self.client.get(f'/api/inventory/count-workspace/catalog/{uuid4()}',params={'branch_id':str(self.b)});self.assertEqual(wrong.status_code,403,wrong.text)
        await self.db.refresh(self.employee);self.employee.permissions={**(self.employee.permissions or {}),'inventory_count':False,'manage_inventory':False};await self.db.commit()
        denied=await self.client.get(f'/api/inventory/count-workspace/catalog/{self.c}',params={'branch_id':str(self.b)},headers={'Authorization':'Bearer '+employee});self.assertEqual(denied.status_code,403,denied.text)
        await self.db.refresh(self.user);self.user.session_version+=1;await self.db.commit()
        revoked=await self.client.get(f'/api/inventory/count-workspace/catalog/{self.c}',params={'branch_id':str(self.b)});self.assertEqual(revoked.status_code,401,revoked.text)
