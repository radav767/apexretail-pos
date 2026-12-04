"""Only new designer persistence/API/races; isolated synthetic database binding."""
import asyncio,copy,unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from uuid import UUID,uuid4
import httpx
from fastapi import FastAPI,HTTPException
from sqlalchemy import select,func,text
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import AuthActor,get_auth_actor
from app.auth.security import create_access_token,create_employee_access_token
from app.db.session import get_db
from app.models import User,BusinessSession,WorkflowRecord,WorkflowCommand,CompanySubscription
from app.workflows import design_service,documents
from app.workflows.design_schema import DesignInput
from app.workflows.design import render_design
import test_phase11_procurement as fixtures
UTC=timezone.utc

class DesignerAPITests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.sid=uuid4();self.db.add(BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(UTC)+timedelta(hours=1)));await self.db.commit()
        self.token=create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(self.sid));self.client.headers['Authorization']='Bearer '+self.token
        self.design=self.client
        self.body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'bounded-document-design-v1','branch_id':str(self.b),'previous_id':None,'paper':'80mm','blocks':[{'kind':'title','text':'Synthetic design Ω'},{'kind':'items'},{'kind':'totals'}],'style':{'font':'dejavu-sans','font_size_pt':12,'line_height_percent':150,'margin_mm':4,'alignment':'center'}}
        await self.db.commit();await self.transaction.commit()
    async def publish(self,body=None,status=200,headers=None):
        r=await self.design.post('/api/inventory/workflows/designs',json=body or self.body,headers=headers);self.assertEqual(r.status_code,status,r.text[:500]);return r
    async def test_original_response_lost_retry_frozen_HTML_PDF_and_stock_neutrality(self):
        original=await self.publish();self.assertEqual((await self.publish()).content,original.content);template=original.json();self.assertEqual(template['payload']['layout_version'],3)
        document=await self.post('/documents',{'template_id':template['id'],'source_kind':'sale','source_id':str(self.sale.id)});html=document['payload']['html'];self.assertIn('font-size:12pt',html);self.assertIn('font-src data:',html);pdf=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});raw=(await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{pdf["id"]}/download')).content
        edited={**self.body,'request_id':str(uuid4()),'previous_id':template['id'],'style':{**self.body['style'],'font_size_pt':9}}
        await self.publish(edited);self.assertEqual((await self.publish()).content,original.content);self.assertEqual((await self.client.get(f'/api/inventory/workflows/{self.c}/{document["id"]}')).json()['payload']['html'],html)
        with patch('app.workflows.outputs.pdf_bytes',side_effect=AssertionError('Never regenerate stored output')):
            retry=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});self.assertEqual(retry['id'],pdf['id'])
        self.assertEqual((await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{pdf["id"]}/download')).content,raw);self.assertEqual(await self.stock(),100)
        await self.publish({**self.body,'style':{**self.body['style'],'font_size_pt':13}},409)
    async def test_role_tenant_branch_license_and_post_flush_rollback(self):
        employee=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.publish(status=403,headers={'Authorization':'Bearer '+employee});await self.publish({**self.body,'company_id':str(uuid4())},403);await self.publish({**self.body,'branch_id':str(uuid4())},404)
        finish=design_service.DesignService.finish
        async def fail(svc,*args,**kwargs):await svc.db.flush();raise RuntimeError('synthetic designer proof failure')
        with patch.object(design_service.DesignService,'finish',new=fail):await self.publish(status=500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='template'))).scalar_one(),0)
        result=await self.publish();sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit();self.assertEqual((await self.publish()).content,result.content);await self.publish({**self.body,'request_id':str(uuid4())},402);self.assertEqual(await self.stock(),100)
    async def test_independent_latest_version_race_has_one_child_and_exact_original_recovery(self):
        parent=(await self.publish()).json();await self.db.commit()
        async def write(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                try:return await design_service.DesignService(db,actor).publish_design(DesignInput(**body))
                except HTTPException as e:return e.status_code
        bodies=[{**self.body,'request_id':str(uuid4()),'previous_id':parent['id']} for _ in range(2)];results=await asyncio.wait_for(asyncio.gather(*(write(b) for b in bodies)),20);self.assertEqual(sum(isinstance(r,dict) for r in results),1);self.assertIn(409,results);self.assertEqual(await self.stock(),100)
    async def test_managed_session_revoked_during_UUID_wait_cannot_publish(self):
        entered=asyncio.Event()
        async with AsyncSession(self.engine) as blocker:
            await blocker.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-workflow:'+self.body['request_id']})
            async def write():
                async with AsyncSession(self.engine,expire_on_commit=False) as db:
                    user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version);execute=db.execute
                    async def observe(statement,*args,**kwargs):
                        if args and isinstance(args[0],dict) and str(args[0].get('key','')).startswith('phase11-workflow:'):entered.set()
                        return await execute(statement,*args,**kwargs)
                    with patch.object(db,'execute',new=observe):
                        try:return await design_service.DesignService(db,actor).publish_design(DesignInput(**self.body))
                        except HTTPException as e:return e.status_code
            task=asyncio.create_task(write());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:
                session=await db.get(BusinessSession,self.sid);session.revoked_at=datetime.now(UTC);await db.commit()
            await blocker.rollback();self.assertIn(await asyncio.wait_for(task,15),[401,403])
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual(await self.stock(),100)

    async def test_generic_request_recovery_and_uncommitted_cancellation_preserve_original_body(self):
        cancelled={**self.body,'request_id':str(uuid4())}
        values={'company_id':str(self.c),'request_id':cancelled['request_id'],'original_kind':'template_design_publish','original_payload':cancelled,'reason':'Synthetic cancelled before posting'}
        response=await self.client.post('/api/inventory/workflows/commands/'+cancelled['request_id']+'/cancel',json=values);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled');await self.publish(cancelled,409)
        original=(await self.publish()).json();values={**values,'request_id':self.body['request_id'],'original_payload':self.body}
        response=await self.client.post('/api/inventory/workflows/commands/'+self.body['request_id']+'/cancel',json=values);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'committed');self.assertEqual(response.json()['result'],original);self.assertEqual(await self.stock(),100)

    async def test_new_logo_width_obeys_selected_margins_before_any_asset_read(self):
        body={**self.body,'style':{**self.body['style'],'margin_mm':6},'blocks':[{'kind':'logo','media_id':str(uuid4()),'width_mm':72,'alignment':'center'}]}
        await self.publish(body,422);self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual(await self.stock(),100)
