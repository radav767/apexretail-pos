"""Approved copies/current mail boundaries using only synthetic data/transport."""
import asyncio,unittest
from uuid import uuid4,UUID
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from app.models import WorkflowRecord,WorkflowCommand,User,InventoryMovement
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.workflows.po_issue import POIssueService,POIssueInput
from app.workflows.procurement import ProcurementService
from app.workflows.schema import ReceiveInput,ReviewInput
from app.communications.document_outbox import submit_claim
import test_phase11_document_mail as mail
import test_phase11_procurement as procurement

class POIssueTests(unittest.IsolatedAsyncioTestCase):
    cleanup=mail.DocumentMailTests.cleanup;post=mail.DocumentMailTests.post;stock=mail.DocumentMailTests.stock
    consent=mail.DocumentMailTests.consent;request=mail.DocumentMailTests.request;body=mail.DocumentMailTests.body;queued=mail.DocumentMailTests.queued;claim=mail.DocumentMailTests.claim;job=mail.DocumentMailTests.job;record=mail.DocumentMailTests.record
    async def asyncSetUp(self):
        await mail.DocumentMailTests.asyncSetUp(self);self.client.headers['Authorization']='Bearer '+self.token
        self.po=await procurement.ProcurementTests.prepare(self);self.issue_body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'approved-po-issue-v1','po_id':self.po['id'],'approval_request_id':self.po['request_id'],'template_id':self.document['payload']['template_id']};await self.db.commit()
    async def issue(self,body=None,status=200,headers=None):
        r=await self.client.post('/api/inventory/workflows/purchase-issues',json=body or self.issue_body,headers=headers);self.assertEqual(r.status_code,status,r.text[:500]);return r
    async def issued_pdf(self):
        r=await self.issue();document=r.json();output=await self.post('/outputs',{'document_id':document['id'],'format':'pdf'});self.output_id=UUID(output['id']);self.pdf=(await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{self.output_id}/download')).content;await self.db.commit();return document,output
    async def cancel(self):return await self.post('/purchase-orders/'+self.po['id']+'/cancel',{'version':self.po['version'],'reason':'Synthetic explicit order cancellation'})
    async def test_original_approved_copy_and_output_after_receipt_catalog_changes(self):
        response=await self.issue();doc=response.json();self.assertEqual((await self.issue()).content,response.content);self.assertEqual(doc['payload']['source_snapshot']['approval_snapshot'],self.po);self.assertEqual(await self.stock(),100)
        doc,output=await self.issued_pdf();original=self.pdf;self.product.name='Changed current catalog';await self.db.commit()
        await self.post('/purchase-orders/'+self.po['id']+'/receive',{'version':self.po['version'],'reference':'SYN-ISSUE-RECEIPT','lines':[{'line_id':self.line,'quantity':'2'}]});self.assertEqual(await self.stock(),102)
        self.assertEqual((await self.issue()).content,response.content);second=(await self.issue({**self.issue_body,'request_id':str(uuid4()),'template_id':str(uuid4())})).json();self.assertEqual(second['payload'],doc['payload']);self.assertEqual((await self.client.get(f'/api/inventory/workflows/outputs/{self.c}/{self.output_id}/download')).content,original)
        projection=await self.client.get(f'/api/inventory/workflows/purchase-issues/communication/{self.c}/{doc["id"]}');self.assertEqual(projection.status_code,200,projection.text);self.assertEqual(projection.json()['current_order_state'],'partially_received');self.assertEqual(projection.json()['mail_job_count'],0);self.assertFalse(projection.json()['issue_proves_supplier_receipt']);self.assertFalse(projection.json()['provider_delivery_confirmed'])
    async def test_cancelled_issue_wrong_scope_and_flush_failure_create_no_copy(self):
        denied=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');await self.issue(status=403,headers={'Authorization':'Bearer '+denied});await self.issue({**self.issue_body,'company_id':str(uuid4())},403);await self.issue({**self.issue_body,'approval_request_id':str(uuid4())},409)
        async def fail(svc,*args,**kw):await svc.db.flush();raise RuntimeError('Synthetic issue proof failure')
        with patch.object(POIssueService,'finish',new=fail):await self.issue(status=500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(self.issue_body['request_id'])));await self.cancel();await self.issue(status=409);self.assertEqual(await self.stock(),100)
    async def test_cancelled_unsent_mail_blocked_but_exact_queued_proof_retained(self):
        doc,output=await self.issued_pdf();consent,body,queued=await self.queued();claim=await self.claim();await self.cancel()
        self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'not_submitted');self.assertEqual(self.transport.messages,[]);self.assertEqual((await self.record(queued['id'])).state,'blocked');self.assertEqual((await self.request('/outbox',body)).json(),queued);await self.request('/outbox',self.body(consent),409);self.assertEqual((await self.issue()).json(),doc);self.assertEqual(await self.stock(),100)
    async def test_uncertain_original_not_retracted_by_later_order_cancel(self):
        doc,output=await self.issued_pdf();consent,body,queued=await self.queued();self.transport.state='uncertain';claim=await self.claim();self.assertEqual(await submit_claim(self.db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True),'uncertain');await self.cancel();self.assertIsNone(await self.claim());self.assertEqual((await self.request('/outbox',body)).json(),queued);self.assertEqual((await self.record(queued['id'])).state,'uncertain');self.assertEqual(len(self.transport.messages),1)
        projection=(await self.client.get(f'/api/inventory/workflows/purchase-issues/communication/{self.c}/{doc["id"]}')).json();self.assertEqual(projection['mail_jobs'][0]['state'],'uncertain');self.assertFalse(projection['provider_delivery_confirmed']);self.assertFalse(projection['manual_share_delivery_observable'])
    async def actor(self,db):
        user=await db.get(User,self.u);return AuthActor('user',self.c,user.role,user=user,business_session_id=self.sid,authenticated_session_version=user.session_version)
    async def test_independent_issue_receive_race_has_one_stock_owner(self):
        await self.db.commit()
        async def issue():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                try:return await POIssueService(db,await self.actor(db)).issue(POIssueInput(**self.issue_body))
                except HTTPException as e:return e.status_code
        async def receive():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                data=ReceiveInput(company_id=self.c,request_id=uuid4(),version=self.po['version'],reference='SYN-INDEPENDENT-ISSUE',lines=[{'line_id':self.line,'quantity':'2'}]);return await ProcurementService(db,await self.actor(db)).receive(UUID(self.po['id']),data)
        issued,received=await asyncio.wait_for(asyncio.gather(issue(),receive()),20);self.assertTrue(isinstance(issued,dict) or issued==409);self.assertEqual(received['order']['state'],'partially_received');self.assertEqual(await self.stock(),102);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),1)
    async def test_independent_cancel_worker_race_retains_unknown_boundary_without_duplicate(self):
        await self.issued_pdf();consent,body,queued=await self.queued();claim=await self.claim();await self.db.commit();self.transport.state='uncertain'
        async def cancel():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:return await ProcurementService(db,await self.actor(db)).cancel_po(UUID(self.po['id']),ReviewInput(company_id=self.c,request_id=uuid4(),version=self.po['version'],reason='Synthetic race with release boundary'))
        async def send():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:return await submit_claim(db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True)
        cancelled,state=await asyncio.wait_for(asyncio.gather(cancel(),send()),20);self.assertEqual(cancelled['state'],'cancelled');self.assertIn(state,['uncertain','not_submitted']);self.assertEqual(len(self.transport.messages),1 if state=='uncertain' else 0);record=await self.record(queued['id']);self.assertEqual(record.state,'uncertain' if state=='uncertain' else 'blocked');self.assertEqual(await self.stock(),100)

    async def test_original_foreign_supplier_prices_and_precision_are_visible_without_current_conversion(self):
        from app.core.config import get_settings
        from app.models import CompanyCurrency
        from test_phase11_purchase_terms import PurchaseTermsTests
        with patch.object(get_settings(),'purchase_terms_mode','test'):
            draft=await PurchaseTermsTests.draft(self,True);approved=await self.post('/purchase-orders/'+draft['id']+'/approve',{'version':draft['version']})
        currency=await self.db.get(CompanyCurrency,self.currency_id);currency.decimal_places=0;currency.active=False;await self.db.commit()
        body={**self.issue_body,'request_id':str(uuid4()),'po_id':approved['id'],'approval_request_id':approved['request_id']};document=(await self.issue(body)).json();snapshot=document['payload']['source_snapshot'];self.assertEqual(snapshot['totals']['Original precision'],'4');self.assertIn('1.0001 X4',snapshot['rows'][0]['amount']);self.assertIn('; gross 3.0003',snapshot['rows'][0]['amount']);self.assertEqual(snapshot['approval_snapshot'],approved);self.assertEqual(await self.stock(),100)

    async def test_distinct_owner_enqueue_vs_worker_consent_PO_lock_order_has_no_deadlock(self):
        from datetime import datetime,timedelta,timezone
        from app.models import BusinessSession
        from app.communications.document_schema import MailEnqueueInput
        from app.communications.document_outbox import DocumentMailService
        await self.issued_pdf();consent,body,queued=await self.queued();claim=await self.claim()
        other=User(company_id=self.c,email=uuid4().hex+'@example.invalid',password_hash='synthetic-only',role='owner');self.db.add(other);await self.db.flush();sid=uuid4();self.db.add(BusinessSession(id=sid,user_id=other.id,company_id=self.c,session_version=0,remembered=False,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));other_id=other.id;await self.db.commit()
        at_consent=asyncio.Event();release_queue=asyncio.Event();worker_has_consent=asyncio.Event();self.transport.state='uncertain';replacement={**body,'request_id':str(uuid4())}
        async def queue():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,other_id);actor=AuthActor('user',self.c,user.role,user=user,business_session_id=sid,authenticated_session_version=0);service=DocumentMailService(db,actor,settings=self.mail_settings);record=service.record
                async def observe(company,identity,kind=None,lock=False):
                    if kind=='delivery_mail_consent' and lock:at_consent.set();await release_queue.wait()
                    return await record(company,identity,kind,lock)
                with patch.object(service,'record',new=observe):
                    try:return await service.enqueue(MailEnqueueInput(**replacement))
                    except HTTPException as error:return error.status_code
        async def send():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                execute=db.execute
                async def observe(statement,*args,**kwargs):
                    result=await execute(statement,*args,**kwargs)
                    if getattr(statement,'_for_update_arg',None) is not None and 'workflow_records' in str(statement) and UUID(consent['id']) in statement.compile().params.values():worker_has_consent.set()
                    return result
                with patch.object(db,'execute',new=observe):return await submit_claim(db,claim,transport=self.transport,box=self.box,provider_delivery_authorized=True)
        queued_task=asyncio.create_task(queue());await asyncio.wait_for(at_consent.wait(),10);worker_task=asyncio.create_task(send());await asyncio.wait_for(worker_has_consent.wait(),10);release_queue.set();result,state=await asyncio.wait_for(asyncio.gather(queued_task,worker_task),20);self.assertEqual(result,403);self.assertEqual(state,'uncertain');self.assertEqual(len(self.transport.messages),1);self.assertIsNone(await self.db.get(WorkflowCommand,UUID(replacement['request_id'])));self.assertEqual(await self.stock(),100)

    async def test_older_issued_copy_discovery_and_generic_cancellation_recovery_after_order_cancel(self):
        original=await self.issue();document=original.json();await self.db.commit()
        other=await self.post('/documents',{'template_id':self.issue_body['template_id'],'source_kind':'sale','source_id':str(self.sale.id)})
        newest=await self.client.get(f'/api/inventory/workflows/{self.c}',params={'kind':'document','limit':1,'offset':0});self.assertEqual(newest.status_code,200,newest.text);self.assertEqual(newest.json()[0]['id'],other['id']);self.assertNotEqual(newest.json()[0]['id'],document['id'])
        await self.cancel();source=await self.client.get(f'/api/inventory/workflows/purchase-issues/source/{self.c}/{self.po["id"]}');self.assertEqual(source.status_code,200,source.text);self.assertEqual(source.json()['issued_document_id'],document['id']);self.assertFalse(source.json()['first_issue_currently_allowed']);self.assertEqual((await self.issue()).content,original.content)
        pending={**self.issue_body,'request_id':str(uuid4())};review={'company_id':str(self.c),'request_id':pending['request_id'],'original_kind':'po_issue','original_payload':pending,'reason':'Synthetic retained issue cancellation'}
        response=await self.client.post('/api/inventory/workflows/commands/'+pending['request_id']+'/cancel',json=review);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'cancelled');await self.issue(pending,409)
        review={**review,'request_id':self.issue_body['request_id'],'original_payload':self.issue_body};response=await self.client.post('/api/inventory/workflows/commands/'+self.issue_body['request_id']+'/cancel',json=review);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['status'],'committed');self.assertEqual(response.json()['result'],document);self.assertEqual(await self.stock(),100)
