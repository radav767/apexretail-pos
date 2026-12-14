"""NEW AW/original receipt/availability cases, actual isolated endpoints/proofs.
Never substitutes preview/tests for physical output, settlement or production.
"""
import base64,copy,json,os,unittest
from pathlib import Path
from uuid import UUID,uuid4
from decimal import Decimal
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from sqlalchemy import select,text,event
from app.models import Company,CompanySetting,CompanySubscription,CompanyCurrency,CurrencyExchangeRate,Product,Customer,Employee,Sale,SaleItem,SaleCommandReceipt
from app.models.split_capture import SplitCaptureOrigin
from app.sales import split_capture as subject
from app.sales.split_capture_proof import canonical,digest
import test_phase11_split_capture_api as fixtures

class CaptureReceiptTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.SplitCaptureTests.cleanup
    request=fixtures.SplitCaptureTests.request
    reviewed=fixtures.SplitCaptureTests.reviewed
    stock=fixtures.SplitCaptureTests.stock
    counts=fixtures.SplitCaptureTests.counts
    open_shift=fixtures.SplitCaptureTests.open_shift
    async def asyncSetUp(self):
        await fixtures.SplitCaptureTests.asyncSetUp(self)
        self.availability_patch=patch('app.sales.split_capture_availability.get_settings',return_value=self.settings);self.availability_patch.start();self.addCleanup(self.availability_patch.stop)
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.payment_methods=['cash','credit','split'];setting.tax_rate=15;setting.tax_inclusive=False;setting.receipt_header='Original header';setting.receipt_footer='Original footer'
        product=await self.db.get(Product,self.p);product.name='Frozen <product> α';product.cost_price=Decimal('3.25')
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_history_view':False,'sales_refund':False,'sales_receipt_reprint':False,'product_costs_view':False,'profits_view':False}
        self.input['tenders'][0].update(applied_original='9.80',tendered_original='10.00')
        await self.db.commit();await self.transaction.commit() # actual deferred AW commit is required, never a rollback-only savepoint claim
    async def availability(self,**changes):
        params={'branch_id':str(self.b),'device_id':self.input['device_id'],'assignment_revision':1,**changes}
        response=await self.client.get('/api/sales/v2/split/capture/availability/'+str(self.c),params=params,headers=self.cashier_headers);return response
    def assert_receipt(self,result):
        receipt=result['capture_receipt'];self.assertEqual(receipt['contract_version'],'capture-receipt-v1');self.assertFalse(receipt['provider_confirmed'])
        snap=receipt['snapshot'];self.assertEqual(snap['id'],result['sale']['id']);self.assertEqual(snap['company_id'],str(self.c));self.assertEqual(snap['receipt_footer'],'Original footer');self.assertEqual(snap['receipt_header'],'Original header');self.assertEqual(snap['items'][0]['product_name'],'Frozen <product> α');self.assertEqual(snap['items'][0]['name'],'Frozen <product> α');self.assertEqual(snap['items'][0]['quantity'],'1.000');self.assertEqual(snap['tax_amount'],'1.80');self.assertEqual(snap['total_amount'],'13.80');self.assertEqual(snap['change_due'],'0.20');self.assertFalse(snap['split_accounting']['provider_confirmed'])
        def keys(value):
            if isinstance(value,dict):return set(value)|set().union(*(keys(v) for v in value.values()))
            if isinstance(value,list):return set().union(*(keys(v) for v in value))
            return set()
        forbidden={'unit_cost','line_cost','cost_snapshot_available','cost_price','profit','profit_amount','stock_sources','device_key','offline_shift_token','refundable_quantity','credit_outstanding_balance'}
        self.assertTrue(forbidden.isdisjoint(keys(receipt)),forbidden&keys(receipt));return snap
    async def test_actual_schema_support_availability_is_nonpersisting_before_and_after_AW(self):
        before=await self.counts();request=await self.availability();self.assertEqual(request.status_code,200,request.text);value=request.json();expected=os.environ['APEX_CAPTURE_EXPECT_SCHEMA'];self.assertIn(expected,{'AV','AW'});self.assertEqual(value['receipt_contract'],'capture-receipt-v1' if expected=='AW' else None);self.assertEqual(value['posting_available'],expected=='AW');self.assertFalse(value['release_enabled']);self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        if expected=='AV':await self.request('/review',self.input,503)
    async def test_sales_only_original_snapshot_exact_replay_after_catalog_display_license_mode_changes(self):
        body,_=await self.reviewed();response=await self.request('',body);self.assert_receipt(response.json());self.assertEqual(await self.stock(),99)
        generic=await self.client.get(f'/api/sales/receipt/{self.c}/{response.json()["sale"]["id"]}',params={'mark_reprint':'false'},headers=self.cashier_headers);self.assertEqual(generic.status_code,403,generic.text)
        product=await self.db.get(Product,self.p);product.name='Changed current catalog';product.selling_price=99
        company=await self.db.get(Company,self.c);company.name='Changed company display'
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.receipt_header='Changed header';setting.receipt_footer='Changed footer'
        subscription=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();subscription.status='expired';await self.db.commit();self.settings.split_checkout_mode='disabled'
        replay=await self.request('',body);self.assertEqual(replay.content,response.content);self.assert_receipt(replay.json());self.assertEqual(await self.stock(),99)
        cancelled=await self.request('/cancel',{'contract_version':'split-capture-cancel-v1','original':body,'reason':'Recover original committed receipt, never reverse it'});self.assertEqual(cancelled.json()['result'],response.json())
        row=await self.db.get(SplitCaptureOrigin,UUID(body['original_v2']['client_sale_id']));self.assertEqual(row.result_json.encode(),response.content)
    async def test_native_foreign_places_zero_through_four_freeze_original_tender_change_and_rate(self):
        current=await self.client.get('/api/shifts/current',headers=self.cashier_headers);self.assertEqual(current.status_code,200,current.text)
        closed=await self.client.post('/api/shifts/'+current.json()['id']+'/close',headers=self.cashier_headers,json={'counted_balances':[{'currency_code':'USD','amount':'20'}],'confirmed':True,'idempotency_key':str(uuid4())});self.assertEqual(closed.status_code,200,closed.text)
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.multi_currency_enabled=True
        customer=await self.db.get(Customer,self.cid);customer.credit_limit=100;currencies=[]
        for places in range(5):
            currency=CompanyCurrency(company_id=self.c,code='FX'+chr(65+places),display_name='Synthetic original precision '+str(places),symbol='F',decimal_places=places,cash_accepted=True,active=True,is_base=False);self.db.add(currency);await self.db.flush();self.db.add(CurrencyExchangeRate(company_id=self.c,currency_id=currency.id,currency_code=currency.code,foreign_units_per_base=10,effective_at=datetime.now(timezone.utc)-timedelta(days=1)));currencies.append(currency)
        await self.db.commit();await self.open_shift();originals=[]
        for places in range(5):
            source=copy.deepcopy(self.input);source.update(request_id=str(uuid4()),client_sale_id=str(uuid4()));source['tenders']=[{**row,'id':str(uuid4())} for row in source['tenders']];source['tenders'][0].update(currency_code='FX'+chr(65+places),applied_original=format(Decimal(98),f'.{places}f'),tendered_original=format(Decimal(100),f'.{places}f'))
            body,_=await self.reviewed(source);posted=await self.request('',body);snap=self.assert_receipt(posted.json());cash=next(row for row in snap['split_accounting']['legs'] if row['method']=='cash');self.assertEqual(cash['currency_places'],places);self.assertEqual(Decimal(cash['applied_original']),98);self.assertEqual(Decimal(cash['change_original']),2);self.assertEqual(Decimal(cash['rate']),10)
            self.assertIn(['Cash payment',format(Decimal(98),f'.{places}f')+' FX'+chr(65+places)],snap['split_accounting']['rows']);originals.append((body,posted.content))
        self.assertEqual(await self.stock(),95)
        for currency in currencies:
            await self.db.refresh(currency)
            currency.decimal_places=(currency.decimal_places+1)%5;currency.active=False
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.multi_currency_enabled=False;await self.db.commit()
        for body,original in originals:self.assertEqual((await self.request('',body)).content,original)
        self.assertEqual(await self.stock(),95)
    async def test_rehashed_missing_null_private_or_forged_snapshot_fails_actual_AW_then_exact_retry(self):
        body,_=await self.reviewed();before=await self.counts();original=subject.make_origin;failures=[]
        def observed(context):failures.append(str(context.original_exception))
        event.listen(self.engine.sync_engine,'handle_error',observed)
        mutations=[lambda r:r.pop('capture_receipt'),lambda r:r.update(capture_receipt=None),lambda r:r['capture_receipt']['snapshot']['items'][0].update(unit_cost='999'),lambda r:r['capture_receipt']['snapshot']['items'][0].update(name='Forged current catalog name'),lambda r:r['capture_receipt']['snapshot'].update(total_amount='999'),lambda r:r['capture_receipt']['snapshot'].update(change_due='999'),lambda r:r['capture_receipt']['snapshot']['split_accounting']['legs'][0].update(rate='999'),lambda r:r['capture_receipt']['snapshot']['split_accounting']['rows'][1].__setitem__(1,'Provider confirmed'),lambda r:r.update(profit='999')]
        try:
            for index,mutate in enumerate(mutations):
                with self.subTest(index=index):
                    failures.clear()
                    def corrupt(*args,**kwargs):
                        row=original(*args,**kwargs);value=json.loads(row.result_json);mutate(value);row.result_json=canonical(value);row.result_sha256=digest(row.result_json);return row
                    with patch.object(subject,'make_origin',new=corrupt):await self.request('',body,500)
                    self.assertTrue(any('capture receipt' in error.lower() or 'capture result has unexpected' in error.lower() for error in failures),failures)
                    self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100);self.assertIsNone(await self.db.get(SaleCommandReceipt,UUID(body['original_v2']['client_sale_id'])))
        finally:event.remove(self.engine.sync_engine,'handle_error',observed)
        await self.request('',body);self.assertEqual(await self.stock(),99)
    async def test_post_flush_failure_resource_limit_and_current_availability_scopes_keep_original_proof(self):
        body,_=await self.reviewed();before=await self.counts()
        with patch.object(subject,'make_origin',side_effect=RuntimeError('Synthetic after native snapshot failure')):await self.request('',body,500)
        self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.receipt_header='x'*524288;await self.db.commit();await self.request('',body,422);self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        setting=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();setting.receipt_header='Original header';await self.db.commit()
        self.assertEqual((await self.availability(assignment_revision=2)).status_code,403)
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'credit_sales':False};await self.db.commit();available=await self.availability();self.assertEqual(available.status_code,200,available.text);self.assertTrue(available.json()['posting_available']);self.assertFalse(available.json()['credit_available']);await self.request('',body,403)
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'credit_sales':True};await self.db.commit();self.settings.split_checkout_mode='disabled';available=await self.availability();self.assertFalse(available.json()['posting_available']);await self.request('',body,503);self.settings.split_checkout_mode='test'
        await self.request('',body);self.assertEqual(await self.stock(),99)
    async def test_old_prototype_native_response_is_exact_without_snapshot_or_backfill_after_AW(self):
        path=Path(os.environ['APEX_CAPTURE_OLD_SEED_PATH']);seed=json.loads(path.read_text());self.assertTrue(seed['synthetic_only']);headers={'Authorization':seed['authorization']};expected=base64.b64decode(seed['response_b64']);self.assertNotIn('capture_receipt',json.loads(expected))
        before=(await self.db.get(SplitCaptureOrigin,UUID(seed['body']['original_v2']['client_sale_id']))).result_sha256
        # Qualification may wait between commands. Use genuine PIN login on the
        # original synthetic register rather than assuming an old opaque token
        # is unexpired or changing session expiry directly in the database.
        login=await self.client.post('/api/employees/pin-login',json=seed['pin_login']);self.assertEqual(login.status_code,200,login.text)
        token=login.json()['access_token'];headers={'Authorization':'Bearer '+token}
        self.assertEqual(login.json()['id'],seed['body']['original_v2']['employee_id']);self.assertEqual(login.json()['device_id'],seed['body']['original_v2']['device_id']);self.assertEqual(login.json()['assignment_revision'],seed['body']['original_v2']['assignment_revision'])
        response=await self.client.post('/api/sales/v2/split/capture',headers=headers,json=seed['body']);self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.content,expected);self.assertNotIn('capture_receipt',response.json())
        cancel=await self.client.post('/api/sales/v2/split/capture/cancel',headers=headers,json={'contract_version':'split-capture-cancel-v1','original':seed['body'],'reason':'Recover historical prototype without generating a receipt'});self.assertEqual(cancel.status_code,200,cancel.text);self.assertEqual(cancel.json()['result'],json.loads(expected))
        self.assertEqual((await self.db.get(SplitCaptureOrigin,UUID(seed['body']['original_v2']['client_sale_id']),populate_existing=True)).result_sha256,before)
        logged_out=await self.client.post('/api/employees/session/logout',headers=headers,json={});self.assertEqual(logged_out.status_code,200,logged_out.text)
        retired=await self.client.post('/api/sales/v2/split/capture',headers=headers,json=seed['body']);self.assertEqual(retired.status_code,401,retired.text)
        fresh=await self.client.post('/api/employees/pin-login',json=seed['pin_login']);self.assertEqual(fresh.status_code,200,fresh.text);self.assertNotEqual(fresh.json()['access_token'],token)
        recovered=await self.client.post('/api/sales/v2/split/capture',headers={'Authorization':'Bearer '+fresh.json()['access_token']},json=seed['body']);self.assertEqual(recovered.status_code,200,recovered.text);self.assertEqual(recovered.content,expected)
        denied=await self.client.post('/api/sales/v2/split/capture',headers=headers,json=seed['body']);self.assertEqual(denied.status_code,401,denied.text)

    async def test_current_custom_role_denial_cost_visibility_and_grant_never_fall_back_to_preset(self):
        from app.models import EmployeeRole
        role=EmployeeRole(company_id=self.c,name='Synthetic capture custom policy',permissions={'sales_process':True,'credit_sales':True,'shifts_open':True,'shifts_close':True,'product_costs_view':False,'profits_view':False});self.db.add(role);await self.db.flush();role_id=role.id
        employee=await self.db.get(Employee,self.e);employee.role='branch_manager';employee.role_id=role_id;employee.permissions={};employee.role_overrides={};await self.db.commit()
        # Branch-manager presets grant costs, but this real custom role does not.
        # Every shared context refresh must retain the actual role-id policy.
        available=await self.availability();self.assertEqual(available.status_code,200,available.text);self.assertTrue(available.json()['posting_available'])
        body,review=await self.reviewed();self.assertNotIn('unit_cost',review['items'][0]);self.assertNotIn('line_cost',review['items'][0]);self.assertNotIn('cost_snapshot_available',review['items'][0]);before=await self.counts()
        role=await self.db.get(EmployeeRole,role_id);role.permissions={**role.permissions,'sales_process':False};await self.db.commit()
        available=await self.availability();self.assertEqual(available.status_code,403,available.text);await self.request('/review',self.input,403);await self.request('',body,403);self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        role=await self.db.get(EmployeeRole,role_id);role.permissions={**role.permissions,'sales_process':True,'product_costs_view':True};await self.db.commit()
        granted,view=await self.reviewed();self.assertEqual(Decimal(view['items'][0]['unit_cost']),Decimal('3.25'));self.assertEqual(view['review_sha256'],review['review_sha256']);self.assertEqual(granted['original_v2'],body['original_v2'])
        # A later role-id policy change is current authority, not an old preset.
        role=await self.db.get(EmployeeRole,role_id);role.active=False;await self.db.commit();self.assertEqual((await self.availability()).status_code,403);await self.request('',body,403);self.assertEqual(await self.stock(),100)
