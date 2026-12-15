"""NEW saved-receipt GET cases only. Canonical auth untouched; business reads readonly."""
import asyncio,copy,json,os,unittest
from datetime import datetime,timezone
from pathlib import Path
from uuid import UUID,uuid4
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import select,text,update
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import resolve_auth_actor
from app.models import Employee,EmployeeRole,PosSession,Device,CompanySubscription,CompanySetting,Product,Sale,SaleCommandReceipt
from app.models.split_capture import SplitCaptureOrigin
from app.sales import split_capture as capture
from app.sales import split_capture_saved_read as subject
from app.sales.split_capture_schema import SplitCapture
from app.sales.split_capture_proof import canonical,digest
import test_phase11_split_capture_receipt as fixtures

class SavedCaptureReadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.CaptureReceiptTests.asyncSetUp(self)
        role=EmployeeRole(company_id=self.c,name='Synthetic archived receipt policy',permissions={'sales_process':True,'credit_sales':True,'shifts_open':True,'shifts_close':True,'sales_history_view':False,'sales_receipt_reprint':False,'product_costs_view':False,'profits_view':False});self.db.add(role);await self.db.flush();self.role_id=role.id
        employee=await self.db.get(Employee,self.e);employee.role='branch_manager';employee.role_id=self.role_id;employee.permissions={};employee.role_overrides={};await self.db.commit()
    cleanup=fixtures.CaptureReceiptTests.cleanup
    request=fixtures.CaptureReceiptTests.request
    reviewed=fixtures.CaptureReceiptTests.reviewed
    stock=fixtures.CaptureReceiptTests.stock
    counts=fixtures.CaptureReceiptTests.counts
    open_shift=fixtures.CaptureReceiptTests.open_shift
    async def params(self,body=None):
        if body is None:body=self.original_body
        native=body['original_v2'];return {key:str(native[key]) for key in ['company_id','branch_id','device_id','assignment_revision']}|{'wrapper_sha256':digest(canonical(SplitCapture.model_validate(body)))}
    async def get_saved(self,body=None,params=None,headers=None,client_id=None):
        body=body or self.original_body
        return await self.client.get('/api/sales/v2/split/capture/saved/'+(client_id or body['original_v2']['client_sale_id']),params=params if params is not None else await self.params(body),headers=headers or self.cashier_headers)
    async def seed(self):
        self.original_body,_=await self.reviewed();result=await self.request('',self.original_body);self.original_bytes=result.content;return result
    async def business(self):
        rows={}
        for table in ['sales','sale_items','sale_tenders','sale_command_receipts','split_capture_origins','inventory_movements','inventory_balances','credit_receivables','cashier_shifts','company_settings','company_subscriptions']:
            scope="sale_id IN (SELECT id FROM sales WHERE company_id=:company)" if table=='sale_items' else 'company_id=:company'
            rows[table]=(await self.db.execute(text('SELECT encode(sha256(convert_to(COALESCE(string_agg(to_jsonb(t)::text,\'\' ORDER BY to_jsonb(t)::text),\'\'),\'UTF8\')),\'hex\') FROM '+table+' t WHERE '+scope),{'company':self.c})).scalar_one()
        return rows
    async def test_real_route_exact_sales_only_receipt_separates_canonical_auth_touch_from_business(self):
        await self.seed();before=await self.business()
        session_id=(await self.db.execute(select(PosSession.id).where(PosSession.company_id==self.c,PosSession.employee_id==self.e,PosSession.device_id==UUID(self.input['device_id'])))).scalar_one()
        session_before=(await self.db.execute(text('SELECT to_jsonb(p) FROM pos_sessions p WHERE id=:id'),{'id':session_id})).scalar_one()
        readonly=[];original=subject.current
        async def inspect(db,actor,query):readonly.append((await db.execute(text('SHOW transaction_read_only'))).scalar_one());return await original(db,actor,query)
        with patch.object(subject,'current',inspect):response=await self.get_saved()
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.content,self.original_bytes);self.assertEqual(response.headers['cache-control'],'no-store');self.assertEqual(readonly,['on','on']);self.assertEqual(await self.business(),before)
        session_after=(await self.db.execute(text('SELECT to_jsonb(p) FROM pos_sessions p WHERE id=:id'),{'id':session_id})).scalar_one();changed={key for key in session_before if session_before[key]!=session_after[key]};self.assertLessEqual(changed,{'last_authenticated_at','expires_at'});self.assertIn('last_authenticated_at',changed)
        sub=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();sub.status='expired';product=await self.db.get(Product,self.p);product.name='Changed current catalog';await self.db.commit();self.settings.split_checkout_mode='disabled';before=await self.business();response=await self.get_saved();self.assertEqual(response.content,self.original_bytes);self.assertEqual(await self.business(),before)
        history=await self.client.get(f'/api/sales/receipt/{self.c}/{response.json()["sale"]["id"]}',params={'mark_reprint':'false'},headers=self.cashier_headers);self.assertEqual(history.status_code,403)
    async def test_duplicate_unknown_scope_hash_owner_fake_and_cancelled_reads_never_write(self):
        await self.seed();before=await self.business();params=await self.params()
        for bad in [list(params.items())+[('wrapper_sha256',params['wrapper_sha256'])],{**params,'permission':'true'},{**params,'assignment_revision':'0'}]:
            r=await self.get_saved(params=bad);self.assertEqual(r.status_code,422,r.text)
        for changes,status in [({'wrapper_sha256':'0'*64},409),({'device_id':str(uuid4())},403),({'branch_id':str(uuid4())},403),({'company_id':str(uuid4())},403),({'assignment_revision':'2'},403)]:
            r=await self.get_saved(params={**params,**changes});self.assertEqual(r.status_code,status,r.text)
        self.assertEqual((await self.get_saved(client_id=str(uuid4()))).status_code,404)
        self.assertEqual((await self.get_saved(headers={'Authorization':'Bearer '+self.owner_token})).status_code,403)
        self.assertEqual(await self.business(),before)
        pending=copy.deepcopy(self.input);pending.update(request_id=str(uuid4()),client_sale_id=str(uuid4()));pending['tenders']=[{**r,'id':str(uuid4())} for r in pending['tenders']];pending['customer_id']=None;pending['tenders'][1]={'id':str(uuid4()),'method':'cash','currency_code':'USD','applied_original':'4.00','tendered_original':'4.00'};body,_=await self.reviewed(pending);await self.request('/cancel',{'contract_version':'split-capture-cancel-v1','original':body,'reason':'Synthetic readonly cancelled proof'});before=await self.business();r=await self.get_saved(body);self.assertEqual(r.status_code,409,r.text);self.assertEqual(await self.business(),before)
    async def test_direct_service_actual_readonly_transaction_no_auth_touch_or_new_write_gate(self):
        await self.seed();before=await self.business();params=subject.SavedCaptureQuery.model_validate(await self.params());readonly=[];original=subject.current
        async with AsyncSession(self.engine,expire_on_commit=False) as db:
            actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)
            async def inspect(session,who,query):readonly.append((await session.execute(text('SHOW transaction_read_only'))).scalar_one());return await original(session,who,query)
            with patch.object(subject,'current',inspect):result=await subject.read_saved(db,actor,UUID(self.original_body['original_v2']['client_sale_id']),params)
            self.assertEqual(result.body,self.original_bytes);self.assertFalse(db.in_transaction());self.assertEqual(readonly,['on','on'])
        self.assertEqual(await self.business(),before)
    async def blocked_current_change(self,kind):
        await self.seed();params=subject.SavedCaptureQuery.model_validate(await self.params());sid=(await self.db.execute(select(PosSession.id).where(PosSession.company_id==self.c,PosSession.employee_id==self.e,PosSession.device_id==UUID(self.input['device_id'])))).scalar_one();await self.db.rollback();ready=asyncio.Event();observed={};original=subject.current
        async def inspect(db,actor,query):
            isolation=(await db.execute(text('SHOW transaction_isolation'))).scalar_one();readonly=(await db.execute(text('SHOW transaction_read_only'))).scalar_one();self.assertEqual(isolation,'read committed');self.assertEqual(readonly,'on');observed.update(isolation=isolation,readonly=readonly)
            if not ready.is_set():observed['reader']=(await db.execute(text('SELECT pg_backend_pid()'))).scalar_one();ready.set()
            return await original(db,actor,query)
        async with AsyncSession(self.engine,expire_on_commit=False) as holder,AsyncSession(self.engine,expire_on_commit=False) as reader:
            actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],reader)
            observed['holder']=(await holder.execute(text('SELECT pg_backend_pid()'))).scalar_one();await holder.execute(text('LOCK TABLE sales IN ACCESS EXCLUSIVE MODE'))
            with patch.object(subject,'current',inspect):
                task=asyncio.create_task(subject.read_saved(reader,actor,UUID(self.original_body['original_v2']['client_sale_id']),params))
                try:
                    await asyncio.wait_for(ready.wait(),10);blocked=[]
                    for _ in range(100):
                        blocked=(await self.db.execute(text('SELECT pg_blocking_pids(:pid)'),{'pid':observed['reader']})).scalar_one();await self.db.rollback()
                        if observed['holder'] in blocked:break
                        await asyncio.sleep(.02)
                    self.assertIn(observed['holder'],blocked);self.assertNotEqual(observed['reader'],observed['holder']);observed['blockers']=blocked
                    async with AsyncSession(self.engine,expire_on_commit=False) as writer:
                        observed['writer']=(await writer.execute(text('SELECT pg_backend_pid()'))).scalar_one()
                        if kind=='revocation':await writer.execute(update(PosSession).where(PosSession.id==sid).values(revoked_at=datetime.now(timezone.utc),revoke_reason='Synthetic blocked readonly test'))
                        elif kind=='register':await writer.execute(update(Device).where(Device.id==UUID(self.input['device_id'])).values(assignment_revision=2))
                        else:
                            role=await writer.get(EmployeeRole,self.role_id);role.permissions={**role.permissions,'sales_process':False}
                        await writer.commit()
                    self.assertEqual(len(set(observed[k] for k in ['reader','holder','writer'])),3);await holder.rollback()
                    with self.assertRaises(HTTPException) as denied:await asyncio.wait_for(task,10)
                    self.assertIn(denied.exception.status_code,{401,403});print('SYNTHETIC_SAVED_READ_BLOCKING '+json.dumps({'kind':kind,**observed},sort_keys=True))
                finally:
                    await holder.rollback()
                    if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
        self.assertEqual(await self.stock(),99)
    async def test_independent_blocked_read_observes_revocation(self):await self.blocked_current_change('revocation')
    async def test_independent_blocked_read_observes_register_revision(self):await self.blocked_current_change('register')
    async def test_independent_blocked_read_observes_current_permission(self):await self.blocked_current_change('permission')
    async def test_get_before_uncommitted_capture_never_reserves_then_reads_original_after_commit(self):
        body,_=await self.reviewed();self.original_body=body;params=await self.params();held=asyncio.Event();release=asyncio.Event();native_id=UUID(body['original_v2']['client_sale_id']);original=capture.current;paused=False
        async with AsyncSession(self.engine,expire_on_commit=False) as writer:
            actor=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],writer)
            async def inspect(db,who,query):
                nonlocal paused
                result=await original(db,who,query)
                if db is writer and not paused and await db.get(SaleCommandReceipt,native_id):paused=True;held.set();await release.wait()
                return result
            with patch.object(capture,'current',inspect):
                task=asyncio.create_task(capture.capture(writer,actor,SplitCapture.model_validate(body)))
                try:
                    await asyncio.wait_for(held.wait(),10);missing=await self.get_saved();self.assertEqual(missing.status_code,404,missing.text);release.set();posted=await asyncio.wait_for(task,10)
                finally:
                    release.set()
                    if not task.done():task.cancel();await asyncio.gather(task,return_exceptions=True)
        result=await self.get_saved();self.assertEqual(result.status_code,200,result.text);self.assertEqual(result.content,posted.body);self.assertEqual(await self.stock(),99)
    async def test_old_capture_read_preserves_missing_snapshot_without_backfill(self):
        path=Path(os.environ['APEX_CAPTURE_OLD_SEED_PATH']);seed=json.loads(path.read_text());body=seed['body'];login=await self.client.post('/api/employees/pin-login',json=seed['pin_login']);self.assertEqual(login.status_code,200,login.text);token=login.json()['access_token']
        import base64
        response=await self.get_saved(body,headers={'Authorization':'Bearer '+token});self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.content,base64.b64decode(seed['response_b64']));self.assertNotIn('capture_receipt',response.json())
