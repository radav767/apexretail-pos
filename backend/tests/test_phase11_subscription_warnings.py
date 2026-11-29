"""Bounded UTC advisories and immutable config commands; no provider or trial creation."""
import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.models import CompanySubscription, WorkflowCommand, InventoryMovement, User
from app.subscriptions.warnings import WarningPolicyInput, WarningService, project_notice, policy_id
import test_phase11_procurement as fixtures

UTC=timezone.utc

class WarningProjectionTests(unittest.TestCase):
    def test_utc_day_windows_and_exact_boundaries_never_extend_terms(self):
        now=datetime(2026,11,29,12,tzinfo=UTC)
        sub=SimpleNamespace(status='active',current_period_ends_at=now+timedelta(days=7),trial_ends_at=None,grace_ends_at=None)
        self.assertIsNone(project_notice(sub,[7,3,1],now-timedelta(microseconds=1))['notice'])
        self.assertEqual(project_notice(sub,[7,3,1],now)['threshold_days'],7)
        self.assertEqual(project_notice(sub,[7,3,1],now+timedelta(days=4))['threshold_days'],3)
        self.assertEqual(project_notice(sub,[7,3,1],now+timedelta(days=6))['days_remaining'],1)
        self.assertEqual(project_notice(sub,[],sub.current_period_ends_at)['status'],'active')
        self.assertEqual(project_notice(sub,[],sub.current_period_ends_at+timedelta(microseconds=1))['status'],'expired')
        self.assertIsNone(project_notice(sub,[],now)['notice'])
        self.assertEqual(sub.status,'active');self.assertEqual(sub.current_period_ends_at,now+timedelta(days=7))
        local=now.astimezone(timezone(timedelta(hours=5,minutes=30)))
        self.assertEqual(project_notice(sub,[7,3,1],now)['days_remaining'],project_notice(sub,[7,3,1],local)['days_remaining'])
        with self.assertRaises(ValueError):project_notice(sub,[],now.replace(tzinfo=None))

    def test_grace_trial_suspension_and_unknown_never_hidden_by_empty_policy(self):
        now=datetime(2026,11,29,tzinfo=UTC)
        sub=SimpleNamespace(status='trial',trial_ends_at=now+timedelta(hours=1),current_period_ends_at=now-timedelta(days=1),grace_ends_at=None)
        self.assertEqual(project_notice(sub,[1],now)['notice']['code'],'subscription_expiry_approaching')
        sub.grace_ends_at=now+timedelta(days=1)
        grace=project_notice(sub,[],now+timedelta(hours=2));self.assertEqual(grace['notice']['code'],'subscription_grace_period')
        sub.status='grace_period';self.assertEqual(project_notice(sub,[],sub.grace_ends_at)['status'],'grace_period')
        self.assertEqual(project_notice(sub,[],sub.grace_ends_at+timedelta(seconds=1))['status'],'expired')
        for status in ['expired','suspended','cancelled','canceled','past_due','unknown']:
            sub.status=status;self.assertEqual(project_notice(sub,[],now)['notice']['severity'],'error')
        self.assertEqual(project_notice(None,[],now)['status'],'unconfigured')
        sub.status='active';sub.current_period_ends_at=None
        self.assertIsNone(project_notice(sub,[7],now)['notice'])

    def test_policy_bounds_and_no_commercial_or_injection_fields(self):
        base={'contract_version':'subscription-warning-policy-v1','company_id':uuid4(),'request_id':uuid4(),'version':0,'reminder_days':[30,7,1]}
        self.assertEqual(WarningPolicyInput(**base).reminder_days,[30,7,1])
        for days in [[1,7],[7,7],[0],[91],[True],['7'],list(range(30,17,-1))]:
            with self.subTest(days=days),self.assertRaises(ValidationError):WarningPolicyInput(**{**base,'reminder_days':days})
        for field,value in [('grace_days',90),('writes_allowed',True),('html','<script>'),('version',True),('contract_version','test')]:
            with self.subTest(field=field),self.assertRaises(ValidationError):WarningPolicyInput(**{**base,field:value})

class WarningPolicyTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    asyncSetUp=fixtures.ProcurementTests.asyncSetUp

    def body(self,version=0,days=None):
        return {'contract_version':'subscription-warning-policy-v1','company_id':str(self.c),'request_id':str(uuid4()),'version':version,'reminder_days':[7,3,1] if days is None else days}

    async def put(self,body,status=200,**kw):
        r=await self.client.put(f'/api/subscriptions/{self.c}/warning-policy',json=body,**kw)
        self.assertEqual(r.status_code,status,r.text);return r.json() if r.headers.get('content-type','').startswith('application/json') else {}

    async def read(self,status=200,**kw):
        r=await self.client.get(f'/api/subscriptions/{self.c}/warning-policy',**kw)
        self.assertEqual(r.status_code,status,r.text);return r.json()

    async def test_default_no_trial_bootstrap_and_persistence_without_business_effect(self):
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one()
        before=(sub.status,sub.trial_ends_at,sub.current_period_ends_at,sub.grace_ends_at,sub.commercial_terms)
        empty=await self.read();self.assertEqual(empty['reminder_days'],[]);self.assertEqual(empty['version'],0);self.assertTrue(empty['advisory_only']);self.assertTrue(empty['can_manage'])
        data=self.body();ack=await self.put(data);self.assertEqual(ack['id'],str(policy_id(self.c)));self.assertEqual((await self.read())['reminder_days'],[7,3,1])
        self.assertEqual((sub.status,sub.trial_ends_at,sub.current_period_ends_at,sub.grace_ends_at,sub.commercial_terms),before)
        self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),0)
        await self.db.delete(sub);await self.db.commit()
        self.assertEqual((await self.read())['status'],'unconfigured')
        self.assertEqual((await self.db.execute(select(func.count()).select_from(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one(),0)

    async def test_exact_replay_changed_input_stale_version_expired_read_and_new_write(self):
        data=self.body();ack=await self.put(data);self.assertEqual(await self.put(data),ack)
        await self.put({**data,'reminder_days':[1]},409)
        await self.put(self.body(),409)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        self.assertEqual((await self.read())['notice']['severity'],'error')
        self.assertEqual(await self.put(data),ack)
        await self.put(self.body(version=1,days=[]),402)
        await self.db.rollback()
        self.assertEqual((await self.read())['reminder_days'],[7,3,1])
        command=await self.db.get(WorkflowCommand,UUID(data['request_id']));self.assertEqual(command.result,ack)

    async def test_tenant_role_revocation_and_extra_fields(self):
        foreign=await self.client.get(f'/api/subscriptions/{uuid4()}/warning-policy');self.assertEqual(foreign.status_code,403)
        data=self.body();await self.put({**data,'company_id':str(uuid4())},422)
        await self.put({**data,'writes_allowed':True},422)
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        headers={'Authorization':'Bearer '+token}
        employee_read=await self.read(headers=headers);self.assertTrue(employee_read['advisory_only']);self.assertFalse(employee_read['can_manage'])
        await self.put(data,403,headers=headers)
        await self.db.refresh(self.employee)
        # Direct service cannot turn an employee permission dictionary into owner authority.
        actor=AuthActor(actor_type='employee',company_id=self.c,role='cashier',employee=self.employee,permissions={'business_settings_manage':True})
        with self.assertRaises(HTTPException) as denied:await WarningService(self.db,actor).save(WarningPolicyInput(**data))
        self.assertEqual(denied.exception.status_code,403)
        user=await self.db.get(User,self.u);user.session_version+=1;await self.db.commit();await self.read(status=401)

    async def test_partial_failure_rolls_back_policy_and_proof(self):
        data=self.body()
        async def fail(svc,*args,**kwargs):await svc.db.flush();raise RuntimeError('Synthetic warning proof failure')
        with patch.object(WarningService,'finish',fail):await self.put(data,500)
        self.assertEqual((await self.read())['version'],0)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(data['request_id'])))
        await self.put(data)

    async def test_recovery_returns_original_or_fences_delayed_command(self):
        data=self.body();ack=await self.put(data)
        async def recover(body,expected=200,headers=None):
            r=await self.client.post(f'/api/inventory/workflows/commands/{body["request_id"]}/cancel',json={'company_id':str(self.c),'request_id':body['request_id'],'original_kind':'subscription_warning','original_payload':body,'record_id':str(policy_id(self.c)),'reason':'Synthetic reviewed lost response'},**({'headers':headers} if headers else {}))
            self.assertEqual(r.status_code,expected,r.text);return r.json()
        original=await recover(data);self.assertEqual(original['status'],'committed');self.assertEqual(original['result'],ack)
        replacement=self.body(version=1);cancelled=await recover(replacement);self.assertEqual(cancelled['status'],'cancelled');await self.put(replacement,409)
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')
        await recover(data,403,{'Authorization':'Bearer '+token})

    async def test_independent_connections_conflicting_updates_commit_one_version(self):
        data=[WarningPolicyInput(**self.body()),WarningPolicyInput(**self.body(days=[30,1]))]
        identity,company=self.u,self.c
        await self.db.commit();await self.transaction.commit()
        async def writer(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,identity)
                actor=AuthActor(actor_type='user',company_id=company,role='owner',user=user,authenticated_session_version=user.session_version)
                try:return await WarningService(db,actor).save(body)
                except HTTPException as e:return e.status_code
        results=await asyncio.wait_for(asyncio.gather(*(writer(body) for body in data)),10)
        self.assertEqual(sum(isinstance(value,dict) for value in results),1);self.assertEqual(results.count(409),1)
        async with AsyncSession(self.engine) as db:
            commands=(await db.execute(select(func.count()).select_from(WorkflowCommand).where(WorkflowCommand.company_id==company,WorkflowCommand.kind=='subscription_warning'))).scalar_one()
            self.assertEqual(commands,1)

    async def test_independent_connections_exact_duplicate_returns_original_proof(self):
        data=WarningPolicyInput(**self.body());identity,company=self.u,self.c
        await self.db.commit();await self.transaction.commit()
        async def writer():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,identity)
                actor=AuthActor(actor_type='user',company_id=company,role='owner',user=user,authenticated_session_version=user.session_version)
                return await WarningService(db,actor).save(data)
        a,b=await asyncio.wait_for(asyncio.gather(writer(),writer()),10)
        self.assertEqual(a,b);self.assertEqual(a['version'],1)
