"""Actual original dispatch transitions + immutable note/source/output/recovery."""
import asyncio,unittest
from uuid import UUID,uuid4
from datetime import datetime,timedelta,timezone
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User,BusinessSession,WorkflowRecord,WorkflowCommand,Employee,CompanySubscription
from app.auth.security import create_access_token,create_employee_access_token
from app.auth.dependencies import AuthActor
from app.workflows.presentation_schema import PresentationInput
from app.workflows.presentation_service import PresentationService
import test_phase11_dispatch_persistence as dispatch
import test_phase11_procurement as procurement

class DispatchNoteAPITests(unittest.IsolatedAsyncioTestCase):
    cleanup=dispatch.DispatchPersistenceTests.cleanup;stock=dispatch.DispatchPersistenceTests.stock;cmd=dispatch.DispatchPersistenceTests.cmd;request=dispatch.DispatchPersistenceTests.request;enable=dispatch.DispatchPersistenceTests.enable;sale_source=dispatch.DispatchPersistenceTests.sale_source;prepare=dispatch.DispatchPersistenceTests.prepare;transition=dispatch.DispatchPersistenceTests.transition
    post=procurement.ProcurementTests.post
    async def asyncSetUp(self):
        await dispatch.DispatchPersistenceTests.asyncSetUp(self)
        self.sid=uuid4();self.db.add(BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));await self.db.commit();self.client.headers['Authorization']='Bearer '+create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(self.sid))
        template=await self.post('/templates',{'paper':'A4','blocks':[{'kind':'title','text':'Synthetic delivery note'},{'kind':'items'},{'kind':'totals'}]});command,self.source_sale=await self.prepare();self.dispatch=await self.request('',command);self.body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'business-document-copy-v1','purpose':'delivery_note','source_kind':'dispatch_transition','source_id':self.dispatch['request_id'],'template_id':template['id']};await self.db.commit();await self.transaction.commit()
    async def note(self,body=None,status=200,headers=None):
        r=await self.client.post('/api/inventory/workflows/business-documents',json=body or self.body,headers=headers);self.assertEqual(r.status_code,status,r.text[:500]);return r
    async def output(self,note):
        output=await self.post('/outputs',{'document_id':note['id'],'format':'pdf'});response=await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download');self.assertEqual(response.status_code,200,response.text[:100]);return output,response.content
    async def test_old_event_note_and_PDF_never_adopt_later_delivered_state_or_disabled_policy(self):
        original=await self.note();draft=original.json();output,raw=await self.output(draft);self.assertEqual(await self.stock(),96);self.assertEqual(draft['payload']['source_snapshot']['dispatch_transition_snapshot'],self.dispatch);self.assertNotIn('pod',draft['payload']['source_snapshot']['dispatch_transition_snapshot']['payload'])
        row=self.dispatch
        for action in ['pick','pack','assign','dispatch','deliver']:row=await self.transition(row,action,driver='Synthetic driver',vehicle='Synthetic vehicle',receiver='Synthetic receiver',proof_note='Operator attestation only')
        delivered=(await self.note({**self.body,'request_id':str(uuid4()),'source_id':row['request_id']})).json();snapshot=delivered['payload']['source_snapshot'];self.assertEqual(snapshot['dispatch_transition_snapshot'],row);self.assertEqual(snapshot['totals']['Evidence kind'],'Operator attestation only');self.assertEqual(snapshot['totals']['Provider delivery confirmed'],'No');await self.output(delivered)
        self.mode.dispatch_mode='disabled';sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';sub.commercial_terms={'features':{}};await self.db.commit();self.assertEqual((await self.note()).content,original.content)
        recovered=(await self.note({**self.body,'request_id':str(uuid4()),'template_id':str(uuid4())})).json();self.assertEqual(recovered['id'],draft['id']);self.assertEqual(recovered['payload'],draft['payload']);self.assertEqual((await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download')).content,raw);self.assertEqual(await self.stock(),96)
    async def test_current_tenant_permission_revocation_and_wrong_source_fail_without_new_note(self):
        headers={'Authorization':'Bearer '+create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier')};await self.note(status=403,headers=headers);await self.note({**self.body,'company_id':str(uuid4())},403);await self.note({**self.body,'source_id':str(UUID(self.source_sale['id']))},404)
        metadata=await self.client.get(f'/api/inventory/workflows/business-documents/dispatch-source/{self.c}/{self.dispatch["request_id"]}');self.assertEqual(metadata.status_code,200,metadata.text);self.assertEqual(metadata.json()['recorded_state'],'draft');self.assertFalse(metadata.json()['provider_delivery_confirmed'])
        session=await self.db.get(BusinessSession,self.sid);session.revoked_at=datetime.now(timezone.utc);await self.db.commit();await self.note(status=401);self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.body['request_id'])));self.assertEqual(await self.stock(),96)
    async def test_independent_first_note_requests_have_one_original_source_artifact(self):
        async def create(body):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version);return await PresentationService(db,actor).create(PresentationInput(**body))
        values=await asyncio.wait_for(asyncio.gather(*(create({**self.body,'request_id':str(uuid4())}) for _ in range(2))),20);self.assertEqual(values[0]['id'],values[1]['id']);self.assertEqual(values[0]['payload'],values[1]['payload']);self.assertEqual((await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==self.c,WorkflowRecord.kind=='document'))).scalar_one(),1);self.assertEqual(await self.stock(),96)
    async def test_generic_note_recovery_and_uncommitted_cancellation_keep_original_event(self):
        pending={**self.body,'request_id':str(uuid4())};review={'company_id':str(self.c),'request_id':pending['request_id'],'original_kind':'document_presentation','original_payload':pending,'reason':'Synthetic event-copy cancellation'};response=await self.client.post('/api/inventory/workflows/commands/'+pending['request_id']+'/cancel',json=review);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled');await self.note(pending,409)
        original=(await self.note()).json();review.update(request_id=self.body['request_id'],original_payload=self.body);response=await self.client.post('/api/inventory/workflows/commands/'+self.body['request_id']+'/cancel',json=review);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'committed');self.assertEqual(response.json()['result'],original);self.assertEqual(await self.stock(),96)
