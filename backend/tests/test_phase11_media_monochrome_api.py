"""Actual private-logo API ownership/replay/isolation; no production/provider IO."""
import asyncio,base64,unittest
from uuid import UUID,uuid4
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import WorkflowRecord,WorkflowCommand,CompanySubscription,User,BusinessSession,Branch
from app.auth.security import create_access_token,create_employee_access_token
from app.auth.dependencies import AuthActor
from app.workflows.media_monochrome import MonochromeService,MonochromeInput
import test_phase11_procurement as fixtures
from test_phase11_media_monochrome import payload
from PIL import Image

class MonochromeAPITests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup;post=fixtures.ProcurementTests.post;stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.sid=uuid4();self.db.add(BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));await self.db.commit()
        self.client.headers['Authorization']='Bearer '+create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(self.sid))
        self.original=await self.post('/media',{'branch_id':str(self.b),'content_type':'image/png','data_base64':payload(Image.new('RGBA',(40,20),'green'))['data_base64']})
        self.body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'private-logo-monochrome-v1','source_media_id':self.original['id'],'branch_id':str(self.b)}
    async def derive(self,body=None,status=200,headers=None):
        response=await self.client.post('/api/inventory/workflows/media-monochrome',json=body or self.body,headers=headers);self.assertEqual(response.status_code,status,response.text[:600]);return response
    async def test_exact_recovery_immutable_original_template_and_saved_pdf(self):
        template=await self.post('/templates',{'branch_id':str(self.b),'blocks':[{'kind':'logo','media_id':self.original['id']},{'kind':'title','text':'Synthetic original customer logo'}]})
        document=await self.post('/documents',{'template_id':template['id'],'source_kind':'sale','source_id':str(self.sale.id)})
        output=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});path=f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download';before=(await self.client.get(path)).content
        first=await self.derive();derived=first.json();self.assertNotEqual(derived['id'],self.original['id']);self.assertEqual(derived['payload']['source_sha256'],self.original['payload']['sha256']);self.assertEqual((await self.derive()).content,first.content)
        await self.derive({**self.body,'branch_id':None},409)
        await self.derive({**self.body,'request_id':str(uuid4()),'source_media_id':derived['id']},409)
        original=await self.db.get(WorkflowRecord,UUID(self.original['id']));self.assertEqual(original.payload,self.original['payload'])
        for media in [self.original,derived]:await self.post('/retention/media',{'media_id':media['id'],'archived':True,'reason':'Synthetic retain original evidence'})
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit();self.assertEqual((await self.derive()).content,first.content)
        self.assertEqual((await self.client.get(path)).content,before);self.assertEqual((await self.db.get(WorkflowRecord,UUID(template['id']))).payload,template['payload']);self.assertEqual(await self.stock(),100)
    async def test_tenant_role_branch_revocation_and_original_cancellation(self):
        await self.derive({**self.body,'company_id':str(uuid4())},403)
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.derive(headers={'Authorization':'Bearer '+token},status=403)
        await self.derive({**self.body,'branch_id':str(uuid4())},409)
        cancellation={'company_id':str(self.c),'request_id':self.body['request_id'],'original_kind':'media_monochrome','original_payload':self.body,'reason':'Synthetic original request cancellation'}
        response=await self.client.post('/api/inventory/workflows/commands/'+self.body['request_id']+'/cancel',json=cancellation);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled');await self.derive(status=409)
        session=await self.db.get(BusinessSession,self.sid);session.revoked_at=datetime.now(timezone.utc);await self.db.commit();await self.derive({**self.body,'request_id':str(uuid4())},401)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual(await self.stock(),100)
    async def test_independent_requests_reuse_one_derivative_without_resurrection(self):
        await self.db.commit();await self.transaction.commit()
        async def create(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
                return await MonochromeService(db,actor).derive(MonochromeInput(**body))
        results=await asyncio.wait_for(asyncio.gather(*(create({**self.body,'request_id':str(uuid4())}) for _ in range(2))),20)
        self.assertEqual(results[0]['id'],results[1]['id']);self.assertEqual(results[0]['payload'],results[1]['payload']);self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='document_media'))).scalar_one(),2)
        await self.post('/retention/media',{'media_id':results[0]['id'],'archived':True,'reason':'Synthetic explicit archive'});await self.derive(status=409)
    async def test_archive_quota_and_post_flush_failure_preserve_original_without_partial_proof(self):
        original_finish=MonochromeService.finish
        async def fail(svc,*args,**kwargs):await svc.db.flush();raise RuntimeError('Synthetic derivative post-flush failure')
        with patch.object(MonochromeService,'finish',fail):await self.derive(status=500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='document_media'))).scalar_one(),1)
        for _ in range(63):self.db.add(WorkflowRecord(company_id=self.c,branch_id=self.b,kind='document_media',state='validated',payload=self.original['payload']))
        await self.db.commit();await self.derive(status=409);self.assertEqual(await self.stock(),100)
