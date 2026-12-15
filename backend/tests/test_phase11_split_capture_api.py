"""Real new routes/persistence in guarded synthetic DB only, all providers disabled."""
import copy,unittest
from uuid import UUID,uuid4
from decimal import Decimal
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from sqlalchemy import select,func,text,insert
from sqlalchemy.exc import DBAPIError
from app.models import Product,Sale,SaleTender,SaleCommandReceipt,SaleItem,InventoryMovement,InventoryBalance,CreditReceivable,CompanySubscription,Employee,CompanyCurrency,CurrencyExchangeRate,CompanySetting,ProductBatch,BatchAllocation
from app.models.split_capture import SplitCaptureOrigin
import test_phase11_split_shifts as fixtures

class SplitCaptureTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.SplitShiftTests.cleanup
    stock=fixtures.SplitShiftTests.stock
    open_shift=fixtures.SplitShiftTests.open_shift
    async def asyncSetUp(self):
        await fixtures.SplitShiftTests.asyncSetUp(self)
        self.input={'contract_version':'split-capture-review-v1','request_id':str(uuid4()),'client_sale_id':str(uuid4()),'company_id':str(self.c),'branch_id':str(self.b),'device_id':self.body['device_id'],'assignment_revision':self.body['assignment_revision'],'currency_config_version':1,'customer_id':str(self.cid),'items':self.body['items'],'tenders':[{key:value for key,value in row.items() if key in {'id','method','currency_code','applied_original','tendered_original'}} for row in self.body['tenders']]}
        # Explicit synthetic configuration for final availability/AW boundaries.
        configured=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==self.c))).scalar_one();configured.payment_methods=['cash','credit','split'];await self.db.commit()
        self.availability_patch=patch('app.sales.split_capture_availability.get_settings',return_value=self.settings);self.availability_patch.start();self.addCleanup(self.availability_patch.stop)
        await self.open_shift()
    async def request(self,path,body,status=200,headers=None):
        r=await self.client.post('/api/sales/v2/split/capture'+path,json=body,headers=headers or self.cashier_headers);self.assertEqual(r.status_code,status,r.text[:1000]);return r
    async def counts(self):
        return tuple([(await self.db.execute(select(func.count()).select_from(model).where(model.company_id==self.c))).scalar_one() for model in (Sale,SaleTender,InventoryMovement,CreditReceivable,SplitCaptureOrigin)])
    async def reviewed(self,input=None):
        value=(await self.request('/review',input or self.input)).json()
        return {'contract_version':'split-capture-v1','original_v2':value['original_v2'],'review_input':value['review_input'],'expected_review_sha256':value['review_sha256'],'review_expires_at':value['expires_at']},value
    async def test_review_stock_neutral_atomic_post_exact_wrapper_recovery_after_expiry_mode_and_subscription(self):
        before=await self.counts();body,review=await self.reviewed();self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100);self.assertFalse(review['posting_enabled']);self.assertEqual(Decimal(review['summary']['total_amount']),12)
        posted=await self.request('',body);saved=posted.content;sid=UUID(posted.json()['sale']['id']);self.assertEqual(await self.stock(),99);self.assertEqual(await self.counts(),(before[0]+1,2,before[2]+1,1,1))
        row=await self.db.get(SplitCaptureOrigin,UUID(self.input['client_sale_id']));self.assertEqual(row.result_json.encode(),saved);self.assertEqual(row.sale_id,sid)
        self.settings.split_checkout_mode='disabled';subscription=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one();subscription.status='expired';await self.db.commit()
        with patch('app.sales.split_capture.datetime') as clock:
            clock.now.return_value=datetime.now(timezone.utc)+timedelta(hours=1)
            recovered=await self.request('',body)
        self.assertEqual(recovered.content,saved);self.assertEqual(await self.stock(),99)
        changed=copy.deepcopy(body);changed['review_input']['request_id']=str(uuid4());await self.request('',changed,409)
        cancelled=await self.request('/cancel',{'contract_version':'split-capture-cancel-v1','original':body,'reason':'Synthetic committed response recovery'});self.assertEqual(cancelled.json()['status'],'committed');self.assertEqual(cancelled.json()['result'],posted.json())
    async def test_cancel_is_stock_neutral_immutable_cross_route_fence_and_full_original_reason(self):
        body,_=await self.reviewed();before=await self.counts();cancel={'contract_version':'split-capture-cancel-v1','original':body,'reason':'Synthetic permanent reviewed cancellation'}
        first=await self.request('/cancel',cancel);self.assertEqual(first.content,(await self.request('/cancel',cancel)).content);self.assertEqual(await self.stock(),100);self.assertEqual(await self.counts(),(*before[:-1],before[-1]+1));await self.request('',body,409)
        direct=await self.client.post('/api/sales/v2/split',json=body['original_v2'],headers=self.cashier_headers);self.assertEqual(direct.status_code,409,direct.text)
        legacy={key:value for key,value in body['original_v2'].items() if key not in {'contract_version','tenders','expected_total'}};legacy.update(payment_method='cash',amount_received='12')
        old=await self.client.post('/api/sales',json=legacy,headers=self.cashier_headers);self.assertEqual(old.status_code,409,old.text)
        await self.request('/cancel',{**cancel,'reason':'Different reason'},409)
        with self.assertRaises(DBAPIError):
            async with self.db.begin_nested():await self.db.execute(text('DELETE FROM split_capture_origins WHERE client_sale_id=:id'),{'id':UUID(self.input['client_sale_id'])})
        self.assertEqual(await self.stock(),100)
    async def test_same_total_catalog_change_and_post_flush_failure_preserve_original_request_no_effects(self):
        body,_=await self.reviewed();product=await self.db.get(Product,self.p);product.name='Changed original source name, same total';await self.db.commit();await self.request('',body,409);self.assertEqual(await self.stock(),100)
        other=copy.deepcopy(self.input);other.update(request_id=str(uuid4()),client_sale_id=str(uuid4()));other['tenders']=[{**row,'id':str(uuid4())} for row in other['tenders']];fresh,_=await self.reviewed(other)
        from app.sales.split import SplitRepository
        original=SplitRepository.save_tenders
        async def fail(repo,sale):await original(repo,sale);raise RuntimeError('Synthetic capture failure after native flush')
        with patch.object(SplitRepository,'save_tenders',new=fail):await self.request('',fresh,500)
        self.assertEqual(await self.stock(),100);self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(other['client_sale_id'])));self.assertIsNone(await self.db.get(SaleCommandReceipt,UUID(other['client_sale_id'])))
        await self.request('',fresh);self.assertEqual(await self.stock(),99)
    async def test_current_authority_mode_and_unrelated_native_proof_fail_closed(self):
        body,_=await self.reviewed();self.settings.split_checkout_mode='disabled';await self.request('',body,503);self.settings.split_checkout_mode='test'
        wrong=copy.deepcopy(self.input);wrong['company_id']=str(uuid4());await self.request('/review',wrong,403)
        revision=copy.deepcopy(self.input);revision['assignment_revision']+=1;await self.request('/review',revision,403)
        await self.request('/review',self.input,403,headers={'Authorization':'Bearer '+self.owner_token})
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_process':False};await self.db.commit();await self.request('',body,403)
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'sales_process':True};await self.db.commit()
        direct=await self.client.post('/api/sales/v2/split',json=body['original_v2'],headers=self.cashier_headers);self.assertEqual(direct.status_code,200,direct.text);await self.request('',body,409)
        self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(self.input['client_sale_id'])));self.assertEqual(await self.stock(),99)

    async def test_actual_sql_native_canonicalizer_preserves_negative_zero_and_original_fingerprint(self):
        from app.sales.commands import fingerprint
        from app.sales.split_schema import SplitSaleCreate
        from app.sales.split_capture_proof import canonical,digest
        original,_=await self.reviewed();before=await self.counts()
        for zero in ('-0.00','-0E-4','0.00','0.0000'):
            with self.subTest(zero=zero):
                native=copy.deepcopy(original['original_v2']);native.update(discount_amount=zero,sale_discount_amount=zero)
                native['items'][0]['line_discount_amount']=zero
                data=SplitSaleCreate.model_validate(native)
                normalized=(await self.db.execute(text("SELECT split_capture_canonical(split_capture_native_value(CAST(:body AS jsonb)))"),{'body':canonical(data)})).scalar_one()
                self.assertEqual(digest(normalized),fingerprint(data))
                if zero.startswith('-'):self.assertIn('"discount_amount":"-0"',normalized)
        self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)

    async def test_direct_sql_missing_null_and_rehashed_outcome_proofs_cannot_commit(self):
        from types import SimpleNamespace
        from app.models import PosSession
        from app.sales.split_capture import make_origin
        from app.sales.split_capture_schema import SplitCapture
        from app.sales.split_capture_proof import canonical,digest
        body,_=await self.reviewed()
        # Use only the existing native writer to establish a real valid source;
        # no capture origin exists, so negative inserts cannot hide behind a PK
        # collision, missing source, fake result or wrong actor/register fixture.
        native=await self.client.post('/api/sales/v2/split',json=body['original_v2'],headers=self.cashier_headers)
        self.assertEqual(native.status_code,200,native.text)
        session=(await self.db.execute(select(PosSession).where(PosSession.company_id==self.c,PosSession.employee_id==self.e,PosSession.device_id==UUID(body['original_v2']['device_id'])))).scalar_one()
        actor=SimpleNamespace(pos_session=SimpleNamespace(id=session.id,session_version=session.session_version))
        context={'actor_type':'employee','actor_id':self.e,'device_id':UUID(body['original_v2']['device_id']),'assignment_revision':body['original_v2']['assignment_revision']}
        data=SplitCapture.model_validate(body);result_json=canonical(native.json())
        captured=make_origin(actor,data,context,'captured',sale_id=UUID(native.json()['sale']['id']),result_json=result_json,result_sha256=digest(result_json))
        def values(row):return {column.key:getattr(row,column.key) for column in SplitCaptureOrigin.__table__.columns if column.key!='created_at'}
        original=values(captured)
        cases=[]
        for mode in ('missing','null','wrong'):
            changed=copy.deepcopy(original)
            if mode=='missing':changed.pop('result_sha256')
            else:changed['result_sha256']=None if mode=='null' else '0'*64
            cases.append(('captured digest '+mode,changed,'ck_split_capture_outcome'))
        bad=copy.deepcopy(original);forged=copy.deepcopy(native.json());forged['sale']['total_amount']='999.00';bad['result_json']=canonical(forged);bad['result_sha256']=digest(bad['result_json'])
        cases.append(('captured total forged with matching hash',bad,'Original captured receipt amount differs'))
        # A distinct unposted identity is cancellable without a new price/credit
        # review. It shares the genuine original actor/register/source shape.
        cancelled_body=copy.deepcopy(body);cancelled_id=str(uuid4())
        for item in (cancelled_body['original_v2'],cancelled_body['review_input']):item['client_sale_id']=cancelled_id
        cancelled_body['review_input']['request_id']=str(uuid4())
        cancellation={'contract_version':'split-capture-cancel-v1','original':cancelled_body,'reason':'Synthetic reviewed original cancellation'}
        cancellation_json=canonical(cancellation)
        cancelled=make_origin(actor,SplitCapture.model_validate(cancelled_body),context,'cancelled',reason=cancellation['reason'],cancellation_json=cancellation_json,cancellation_sha256=digest(cancellation_json))
        cancelled_values=values(cancelled)
        for field in ('cancellation_sha256','reason'):
            for mode in ('missing','null'):
                changed=copy.deepcopy(cancelled_values)
                if mode=='missing':changed.pop(field)
                else:changed[field]=None
                cases.append(('cancelled '+field+' '+mode,changed,'ck_split_capture_outcome'))
        changed=copy.deepcopy(cancelled_values);changed['cancellation_sha256']='0'*64;cases.append(('cancelled wrong digest',changed,'ck_split_capture_outcome'))
        changed=copy.deepcopy(cancelled_values);forged=copy.deepcopy(cancellation);forged['reason']='Different reason with recomputed digest';changed['cancellation_json']=canonical(forged);changed['cancellation_sha256']=digest(changed['cancellation_json']);cases.append(('cancelled rehashed reason',changed,'Committed/native sale cannot be cancelled or cancellation body differs'))
        changed=copy.deepcopy(cancelled_values);forged=copy.deepcopy(cancellation);forged['original']['expected_review_sha256']='f'*64;changed['cancellation_json']=canonical(forged);changed['cancellation_sha256']=digest(changed['cancellation_json']);cases.append(('cancelled rehashed original wrapper',changed,'Committed/native sale cannot be cancelled or cancellation body differs'))
        baseline=await self.counts()
        self.assertEqual(baseline[-1],0)
        for label,changed,expected in cases:
            with self.subTest(label=label):
                with self.assertRaises(DBAPIError) as rejected:
                    async with self.db.begin_nested():
                        await self.db.execute(insert(SplitCaptureOrigin).values(**changed))
                        # Exercise the actual deferred source/result constraint,
                        # not an application precheck or unrelated old trigger.
                        await self.db.execute(text('SET CONSTRAINTS split_capture_origin_bound IMMEDIATE'))
                self.assertIn(expected,str(rejected.exception.orig))
                self.assertEqual(await self.counts(),baseline)
                self.assertEqual(await self.stock(),99)
        # Neither a bad response proof nor cancellation inserted an origin,
        # changed the real sale, or repeated its stock/tender/debt effects.
        self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(body['original_v2']['client_sale_id'])))
        self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(cancelled_id)))
