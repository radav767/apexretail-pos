"""New E07 prepared evidence, never a live vendor/accounting or payment test."""
import asyncio,io,json,unittest
from uuid import UUID,uuid4
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from app.main import app
from app.models import WorkflowRecord,WorkflowCommand,User,CompanySubscription,Sale,BusinessSession
from app.models.accounting_foundation import AccountingMappingVersion,AccountingOutboxIntent
from app.auth.dependencies import AuthActor
from app.auth.security import create_employee_access_token
from app.accounting.foundation import router,AccountingService,MappingInput,PrepareInput,settings
from app.accounting.xlsx_export import router as xlsx_router
import test_phase11_procurement as fixtures
from test_phase11_xlsx_export import sheets

# New routers are wired only into this disposable test application here. The
# coordinating lead owns production application/router integration.
app.include_router(router,prefix='/api');app.include_router(xlsx_router,prefix='/api')

class AccountingFoundationTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.legacy_sale_id=str(self.sale.id)
        mode=patch.object(settings(),'preparation_mode','prepare');mode.start();self.addCleanup(mode.stop)
        response=await self.client.post('/api/sales',json={'company_id':str(self.c),'branch_id':str(self.b),'device_id':str(self.device.id),'assignment_revision':self.device.assignment_revision,'client_sale_id':str(uuid4()),'payment_method':'cash','amount_received':'12','items':[{'product_id':str(self.p),'quantity':'1'}]});self.assertEqual(response.status_code,200,response.text);self.sale=response.json()['id']
        self.target='synthetic-book-'+uuid4().hex
    async def call(self,path,body,status=200):
        r=await self.client.post('/api/accounting/preparation'+path,json=body);self.assertEqual(r.status_code,status,r.text);return r
    def map_body(self):return {'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'accounting-mapping-v1','branch_id':str(self.b),'target_key':self.target,'target_label':'Synthetic Ω uncommissioned accounting book','mappings':[{'measure':'billed','account_id':'SYNTHETIC-GROSS'},{'measure':'tax','account_id':'SYNTHETIC-TAX','tax_code':'UNVERIFIED'}]}
    async def preparation(self):
        mapping=(await self.call('/mappings',self.map_body())).json();body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'accounting-intent-v1','branch_id':str(self.b),'mapping_id':mapping['id'],'source_sale_id':self.sale,'expected_source_sha256':'0'*64};review=(await self.call('/intents/review',body)).json();self.assertTrue(review['reserves_nothing']);body['expected_source_sha256']=review['expected_source_sha256'];return body,mapping,review
    async def test_original_request_frozen_mapping_source_and_disabled_expired_exact_recovery(self):
        body,mapping,review=await self.preparation();before=await self.stock();first=await self.call('/intents',body);again=await self.call('/intents',body);self.assertEqual(first.content,again.content);saved=first.json();self.assertEqual(saved['payload']['source'],review['source']);self.assertFalse(saved['payload']['submitted']);self.assertFalse(saved['payload']['provider_confirmed']);self.assertFalse(saved['payload']['payment_moved'])
        await self.call('/intents',{**body,'request_id':str(uuid4())},409)
        newer=(await self.call('/mappings',self.map_body())).json();self.assertEqual(newer['payload']['mapping_version'],2);self.assertEqual(saved['payload']['mapping_id'],mapping['id'])
        await self.call('/intents',{**body,'request_id':str(uuid4()),'mapping_id':newer['id']},409)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';await self.db.commit()
        with patch.object(settings(),'preparation_mode','disabled'):
            self.assertEqual((await self.call('/intents',body)).content,first.content);await self.call('/intents',{**body,'request_id':str(uuid4())},402)
        self.assertEqual(await self.stock(),before)
    async def test_scope_denial_and_revocation_while_source_waits_leave_no_intent(self):
        body,_,_=await self.preparation();await self.call('/intents/review',{**body,'company_id':str(uuid4())},403);await self.call('/intents/review',{**body,'branch_id':str(uuid4())},404)
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role='cashier');r=await self.client.post('/api/accounting/preparation/intents/review',json=body,headers={'Authorization':'Bearer '+token});self.assertEqual(r.status_code,403,r.text)
        await self.db.commit();await self.transaction.commit();entered=asyncio.Event();release=asyncio.Event();source=AccountingService.source
        async def pause(service,data):
            result=await source(service,data);entered.set();await release.wait();return result
        async def work():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await AccountingService(db,actor).prepare(PrepareInput(**body))
                except Exception as e:return e
        with patch.object(AccountingService,'source',new=pause):
            task=asyncio.create_task(work());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:user=await db.get(User,self.u);user.session_version+=1;await db.commit()
            release.set();result=await asyncio.wait_for(task,15)
        self.assertEqual(result.status_code,401,str(result));self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
    async def test_independent_duplicate_and_competing_identity_use_one_source(self):
        body,_,_=await self.preparation();await self.db.commit();await self.transaction.commit()
        async def work(data):
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version)
                try:return await AccountingService(db,actor).prepare(PrepareInput(**data))
                except Exception as e:return e
        values=await asyncio.wait_for(asyncio.gather(work(body),work(body)),20);self.assertTrue(all(isinstance(v,dict) for v in values),str(values));self.assertEqual(values[0],values[1]);rejected=await work({**body,'request_id':str(uuid4())});self.assertEqual(rejected.status_code,409)
        async with AsyncSession(self.engine) as db:self.assertEqual((await db.execute(select(func.count()).select_from(AccountingOutboxIntent).where(AccountingOutboxIntent.company_id==self.c))).scalar_one(),1)
    async def test_flush_failure_and_corrupted_original_source_cannot_commit(self):
        body,_,_=await self.preparation();await self.db.commit();await self.transaction.commit();finish=AccountingService.finish
        async def fail(service,*args,**kwargs):await service.db.flush();raise RuntimeError('Synthetic accounting prepare flush failure')
        with patch.object(AccountingService,'finish',new=fail):await self.call('/intents',body,500)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        source=AccountingService.source
        async def corrupt(service,data):
            from app.workflows.documents import canonical,digest
            mapping,value,_,_=await source(service,data);value['billed']='999.00';raw=canonical(value);return mapping,value,raw,digest(raw)
        with patch.object(AccountingService,'source',new=corrupt):
            quote=(await self.call('/intents/review',body)).json();bad={**body,'expected_source_sha256':quote['expected_source_sha256']};await self.call('/intents',bad,409)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])));self.assertEqual((await self.db.execute(select(func.count()).select_from(AccountingOutboxIntent).where(AccountingOutboxIntent.company_id==self.c))).scalar_one(),0)
        await self.call('/intents',body)
    async def test_new_xlsx_endpoint_uses_actual_scoped_persisted_ledger_and_literal_amounts(self):
        now=datetime.now(timezone.utc);r=await self.client.get(f'/api/reports/reconciliation/{self.c}/export.xlsx',params={'start':(now-timedelta(days=1)).isoformat(),'end':(now+timedelta(seconds=2)).isoformat(),'branch_id':str(self.b)});self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        archive,workbook=sheets(r.content);snapshot=json.loads(''.join(row[1] for row in workbook['Source JSON'][1:]));self.assertEqual(snapshot['scope']['company'],str(self.c));self.assertEqual(snapshot['receipt_count'],(await self.db.execute(select(func.count()).select_from(Sale).where(Sale.company_id==self.c,Sale.branch_id==self.b))).scalar_one());self.assertEqual(next(r for r in snapshot['receipts'] if r['source_id']==self.sale)['billed'],'12.00');self.assertFalse(snapshot['posting_enabled']);self.assertEqual(await self.stock(),99)
        denied=await self.client.get(f'/api/reports/reconciliation/{uuid4()}/export.xlsx',params={'start':(now-timedelta(days=1)).isoformat(),'end':now.isoformat()});self.assertEqual(denied.status_code,403)

    async def test_disabled_mode_has_no_mapping_proof_and_client_amounts_are_not_inputs(self):
        body=self.map_body()
        with patch.object(settings(),'preparation_mode','disabled'):await self.call('/mappings',body,503)
        self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        body['mappings'].append(body['mappings'][0]);await self.call('/mappings',body,422)
        huge=self.map_body();huge['target_label']='x'*16385;await self.call('/mappings',huge,413)
        original,_,_=await self.preparation();await self.call('/intents',{**original,'amount':'999.99'},422)
    async def test_legacy_unknown_receipt_values_remain_unknown_and_unsubmitted(self):
        mapping=(await self.call('/mappings',self.map_body())).json();body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'accounting-intent-v1','branch_id':str(self.b),'mapping_id':mapping['id'],'source_sale_id':self.legacy_sale_id,'expected_source_sha256':'0'*64}
        review=(await self.call('/intents/review',body)).json();self.assertEqual(review['source']['subtotal'],'12.00');self.assertIsNone(review['source']['discount']);self.assertIsNone(review['source']['base_code'])
        body['expected_source_sha256']=review['expected_source_sha256'];saved=(await self.call('/intents',body)).json();self.assertEqual(saved['payload']['source']['subtotal'],'12.00');self.assertIsNone(saved['payload']['source']['discount']);self.assertIsNone(saved['payload']['source']['base_code']);self.assertFalse(saved['payload']['submitted'])

    async def test_managed_session_retirement_during_lock_wait_blocks_preparation_and_replay(self):
        body,_,_=await self.preparation();user=await self.db.get(User,self.u);managed=BusinessSession(user_id=self.u,company_id=self.c,session_version=user.session_version,audience='backoffice',remembered=False,expires_at=datetime.now(timezone.utc)+timedelta(hours=1));self.db.add(managed);await self.db.commit();mid=managed.id;await self.transaction.commit();source=AccountingService.source;entered=asyncio.Event();release=asyncio.Event()
        async def pause(service,data):
            result=await source(service,data);entered.set();await release.wait();return result
        async def work():
            async with AsyncSession(self.engine,expire_on_commit=False) as db:
                user=await db.get(User,self.u);actor=AuthActor(actor_type='user',company_id=self.c,role=user.role,user=user,authenticated_session_version=user.session_version,business_session_id=mid)
                try:return await AccountingService(db,actor).prepare(PrepareInput(**body))
                except Exception as e:return e
        with patch.object(AccountingService,'source',new=pause):
            task=asyncio.create_task(work());await asyncio.wait_for(entered.wait(),10)
            async with AsyncSession(self.engine) as db:row=await db.get(BusinessSession,mid);row.revoked_at=datetime.now(timezone.utc);await db.commit()
            release.set();denied=await asyncio.wait_for(task,15)
        self.assertEqual(denied.status_code,401,str(denied));self.assertIsNone(await self.db.get(WorkflowCommand,UUID(body['request_id'])))
        await self.call('/intents',body) # A separate current original-user credential may post.
        result=await work();self.assertEqual(result.status_code,401,str(result)) # Old managed credential cannot recover it.
