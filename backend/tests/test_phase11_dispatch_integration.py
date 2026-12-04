"""Run only after the exact lead patch: generic namespace guards/recovery parity."""
import unittest
from uuid import uuid4
from sqlalchemy import select
from app.models import CompanySubscription
from app.auth.security import create_employee_access_token
import test_phase11_dispatch_persistence as fixtures

class DispatchSharedIntegrationTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.DispatchPersistenceTests.asyncSetUp
    cleanup=fixtures.DispatchPersistenceTests.cleanup
    stock=fixtures.DispatchPersistenceTests.stock
    cmd=fixtures.DispatchPersistenceTests.cmd
    request=fixtures.DispatchPersistenceTests.request
    enable=fixtures.DispatchPersistenceTests.enable
    sale_source=fixtures.DispatchPersistenceTests.sale_source
    prepare=fixtures.DispatchPersistenceTests.prepare
    async def test_capabilities_and_generic_record_namespace_require_dispatch_permission(self):
        path=f'/api/dispatch/{self.c}/availability';cold=await self.client.get(path);self.assertEqual(cold.status_code,200,cold.text);self.assertFalse(cold.json()['business_enabled']);self.assertFalse(cold.json()['explicit_entitlement']);self.assertFalse(cold.json()['posting_available'])
        body,_=await self.prepare();row=await self.request('',body);ready=(await self.client.get(path)).json();self.assertTrue(ready['business_enabled']);self.assertTrue(ready['explicit_entitlement']);self.assertTrue(ready['posting_available']);self.assertTrue(ready['historical_evidence'])
        self.mode.dispatch_mode='disabled';self.assertFalse((await self.client.get(path)).json()['posting_available'])
        await self.db.refresh(self.employee);self.employee.permissions={'business_settings_manage':True,'dispatch_manage':False};await self.db.commit();token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');headers={'Authorization':'Bearer '+token}
        r=await self.client.get(f'/api/inventory/workflows/{self.c}/{row["id"]}',headers=headers);self.assertEqual(r.status_code,403,r.text)
        await self.db.refresh(self.employee);self.employee.permissions={'business_settings_manage':False,'dispatch_manage':True};await self.db.commit()
        r=await self.client.get(f'/api/inventory/workflows/{self.c}/{row["id"]}',headers=headers);self.assertEqual(r.status_code,200,r.text)
        r=await self.client.get(f'/api/dispatch/{self.c}/{row["id"]}/history',headers=headers);self.assertEqual(r.status_code,200,r.text)
    async def test_exact_generic_recovery_and_cancel_fence_after_mode_and_subscription_close(self):
        body,_=await self.prepare();row=await self.request('',body);self.mode.dispatch_mode='disabled'
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        cancel={'company_id':str(self.c),'request_id':body['request_id'],'original_kind':'dispatch_create','original_payload':body,'reason':'Review synthetic lost response'}
        r=await self.client.post(f'/api/inventory/workflows/commands/{body["request_id"]}/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['status'],'committed');self.assertEqual(r.json()['result'],row)
        pending={**body,'request_id':str(uuid4())};cancel.update(request_id=pending['request_id'],original_payload=pending)
        r=await self.client.post(f'/api/inventory/workflows/commands/{pending["request_id"]}/cancel',json=cancel);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['status'],'cancelled')
        await self.request('',pending,409)
    async def test_permission_removed_during_generic_recovery_wait_creates_no_fence(self):
        import asyncio
        from unittest.mock import patch
        from uuid import UUID
        from sqlalchemy import text,update
        from sqlalchemy.ext.asyncio import AsyncSession
        from app.models import Employee,WorkflowCancellation
        from app.auth.dependencies import AuthActor
        from app.employees.permissions import normalize_permissions
        from app.workflows.recovery import RecoveryService
        from app.workflows.schema import CancellationInput
        from app.dispatch import recovery as authority_module
        self.employee.permissions={'dispatch_manage':True};await self.db.commit();await self.transaction.commit()
        request=uuid4();original=self.cmd(branch_id=str(self.b),source_kind='sale',source_id=str(uuid4()),lines=[{'line_id':str(uuid4()),'quantity':'1'}]);original['request_id']=str(request)
        data=CancellationInput(company_id=self.c,request_id=request,original_kind='dispatch_create',original_payload=original,reason='Synthetic permission-wait review')
        entered=asyncio.Event();original_authority=authority_module.authority
        async def observed(*args):await original_authority(*args);entered.set()
        async def work():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                employee=await db.get(Employee,self.e);actor=AuthActor(actor_type='employee',company_id=self.c,role=employee.role,employee=employee,permissions=normalize_permissions(employee.role,employee.permissions),authenticated_session_version=employee.session_version)
                try:return await RecoveryService(db,actor).cancel_uncommitted(data)
                except Exception as error:return error
        async with AsyncSession(self.engine) as locker:
            await locker.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-workflow:'+str(request)})
            with patch.object(authority_module,'authority',new=observed):
                task=asyncio.create_task(work());await asyncio.wait_for(entered.wait(),10)
                async with AsyncSession(self.engine) as db:await db.execute(update(Employee).where(Employee.id==self.e).values(permissions={'dispatch_manage':False}));await db.commit()
                await locker.rollback();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,403,str(result));self.assertIsNone(await self.db.get(WorkflowCancellation,(request,self.c,'employee',self.e)))
