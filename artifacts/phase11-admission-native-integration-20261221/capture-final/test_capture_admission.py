"""Changed complete-wrapper writer/receipt/rollback API boundaries only."""
import asyncio
import unittest
from uuid import UUID,uuid4
from unittest.mock import patch
from sqlalchemy import select,func
from app.models import CompanySubscription,Sale,InventoryMovement,SaleCommandReceipt,SaleTender
from app.models.split_capture import SplitCaptureOrigin
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.sales import split_capture
import test_native_admission as fixtures
import test_phase11_split_capture_saved_read as saved


class CaptureAdmissionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.NativeAdmissionTests.asyncSetUp
    cleanup=fixtures.NativeAdmissionTests.cleanup
    request=fixtures.NativeAdmissionTests.request
    reviewed=fixtures.NativeAdmissionTests.reviewed
    stock=fixtures.NativeAdmissionTests.stock
    counts=fixtures.NativeAdmissionTests.counts
    open_shift=fixtures.NativeAdmissionTests.open_shift
    params=saved.SavedCaptureReadTests.params
    get_saved=saved.SavedCaptureReadTests.get_saved

    async def admit(self):
        body,_=await self.reviewed()
        attempt=str(uuid4())
        response=await self.client.post('/api/sales/checkout-attempts-v2/capture/admit',
            headers=self.cashier_headers,json={'contract_version':'checkout-attempt-v2','attempt_id':attempt,'original':body})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(await self.stock(),100)
        return body,attempt,{**self.cashier_headers,'X-Apex-Checkout-Attempt':attempt}

    async def test_concurrent_complete_capture_has_one_posting_and_exact_original_receipt_after_expiry(self):
        body,attempt,headers=await self.admit()
        denied=await self.client.post('/api/sales/v2/split/capture',headers=self.cashier_headers,json=body)
        self.assertEqual(denied.status_code,409,denied.text)
        self.assertEqual(await self.stock(),100)
        responses=await asyncio.gather(*[self.client.post('/api/sales/v2/split/capture',headers=headers,json=body) for _ in range(2)])
        for response in responses:self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(responses[0].content,responses[1].content)
        await self.db.rollback()
        self.assertEqual(await self.stock(),99)
        sale_id=UUID(responses[0].json()['sale']['id'])
        link=await self.db.get(CheckoutAttemptPosting,UUID(attempt))
        self.assertEqual(link.sale_id,sale_id)
        origin=await self.db.get(SplitCaptureOrigin,UUID(body['original_v2']['client_sale_id']))
        self.assertEqual(origin.result_json.encode(),responses[0].content)
        subscription=(await self.db.execute(select(CompanySubscription).where(CompanySubscription.company_id==self.c))).scalar_one()
        subscription.status='expired';await self.db.commit();self.settings.split_checkout_mode='disabled'
        retry=await self.client.post('/api/sales/v2/split/capture',headers={**self.cashier_headers,'X-Apex-Checkout-Attempt':'malformed-after-commit'},json=body)
        self.assertEqual(retry.status_code,200,retry.text);self.assertEqual(retry.content,responses[0].content)
        fetched=await self.get_saved(body)
        self.assertEqual(fetched.status_code,200,fetched.text);self.assertEqual(fetched.content,responses[0].content)
        ack=await self.client.post('/api/sales/checkout-attempts-v2/capture/acknowledge',headers=self.cashier_headers,
            json={'contract_version':'checkout-attempt-recovery-v2','attempt_id':attempt,'original':body})
        self.assertEqual(ack.status_code,200,ack.text)
        self.assertTrue(ack.json()['original_response_bytes_available'])
        self.assertEqual(ack.json()['original_response_sha256'],origin.result_sha256)
        await self.db.rollback()
        self.assertEqual((await self.db.get(CheckoutAdmissionV2,UUID(attempt))).state,'acknowledged')
        for model,expected in [(Sale,1),(InventoryMovement,1),(SaleTender,2)]:
            self.assertEqual((await self.db.execute(select(func.count()).select_from(model).where(model.company_id==self.c))).scalar_one(),expected)

    async def test_capture_finalization_failure_preserves_admission_and_exact_retry_owns_stock_once(self):
        body,attempt,headers=await self.admit()
        calls=[]
        def fail(*args,**kwargs):
            calls.append(str(kwargs['sale_id']))
            raise RuntimeError('Synthetic after native/link flush before immutable origin commit')
        with patch.object(split_capture,'make_origin',fail):
            response=await self.client.post('/api/sales/v2/split/capture',headers=headers,json=body)
        self.assertEqual(response.status_code,500,response.text);self.assertEqual(len(calls),1)
        await self.db.rollback()
        self.assertEqual(await self.stock(),100)
        self.assertIsNone(await self.db.get(SaleCommandReceipt,UUID(body['original_v2']['client_sale_id'])))
        self.assertIsNone(await self.db.get(SplitCaptureOrigin,UUID(body['original_v2']['client_sale_id'])))
        self.assertIsNone(await self.db.get(CheckoutAttemptPosting,UUID(attempt)))
        self.assertEqual((await self.db.get(CheckoutAdmissionV2,UUID(attempt))).state,'admitted')
        response=await self.client.post('/api/sales/v2/split/capture',headers=headers,json=body)
        self.assertEqual(response.status_code,200,response.text)
        await self.db.rollback();self.assertEqual(await self.stock(),99)
        self.assertIsNotNone(await self.db.get(CheckoutAttemptPosting,UUID(attempt)))
