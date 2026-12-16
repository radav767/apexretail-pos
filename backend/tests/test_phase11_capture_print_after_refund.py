"""One actual debt-only partial refund before first captured job; no transport."""
from decimal import Decimal
from uuid import uuid4,UUID
from sqlalchemy import select,func
from app.models import Sale,SaleItem,InventoryMovement
from app.models.split_capture import SplitCaptureOrigin
import unittest
import test_phase11_capture_print_source as fixtures

class CapturePrintAfterRefundTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.CapturePrintSourceTests.asyncSetUp
    cleanup=fixtures.CapturePrintSourceTests.cleanup
    request=fixtures.CapturePrintSourceTests.request
    reviewed=fixtures.CapturePrintSourceTests.reviewed
    stock=fixtures.CapturePrintSourceTests.stock
    counts=fixtures.CapturePrintSourceTests.counts
    open_shift=fixtures.CapturePrintSourceTests.open_shift
    enqueue=fixtures.CapturePrintSourceTests.enqueue
    job_count=fixtures.CapturePrintSourceTests.job_count
    async def test_actual_partial_refund_before_first_enqueue_keeps_original_frozen_receipt(self):
        self.assertEqual(await self.job_count(),0)
        item=(await self.db.execute(select(SaleItem).where(SaleItem.sale_id==self.sale_id))).scalar_one()
        credit=next(row for row in self.original['tenders'] if row['method']=='credit')
        # Existing test-only native API, original cash untouched: debt reduction
        # only, never an external payout or provider action.
        body={'contract_version':'split-refund-v2','request_id':str(uuid4()),'company_id':str(self.c),'original_sale_id':str(self.sale_id),'branch_id':str(self.b),'device_id':self.body['device_id'],'device_key':self.body['device_key'],'assignment_revision':self.body['assignment_revision'],'reason':'Synthetic partial debt-only return before first original print','expected_total':'3.45','items':[{'sale_item_id':str(item.id),'quantity':'.25'}],'allocations':[{'tender_id':credit['id'],'kind':'debt_reduction','amount_base':'3.45','amount_original':'3.45'}]}
        refunded=await self.client.post('/api/sales/v2/split/refunds',json=body,headers={'Authorization':'Bearer '+self.owner_token})
        self.assertEqual(refunded.status_code,200,refunded.text);self.assertFalse(refunded.json()['provider_invoked'])
        sale=(await self.db.execute(select(Sale).where(Sale.id==self.sale_id).execution_options(populate_existing=True))).scalar_one()
        self.assertEqual(sale.status,'partially_refunded');self.assertEqual(await self.stock(),Decimal('99.25'))
        before=(await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one();self.assertEqual(before,2)
        origin=await self.db.get(SplitCaptureOrigin,UUID(self.input['client_sale_id']),populate_existing=True);self.assertEqual(origin.result_json.encode(),self.raw)
        job=await self.enqueue();self.assertEqual(job.status_code,200,job.text)
        frozen=job.json()['payload']['capture_receipt'];self.assertEqual(frozen,self.original['capture_receipt']);self.assertEqual(frozen['snapshot']['status'],'completed');self.assertEqual(Decimal(frozen['snapshot']['total_amount']),Decimal('13.80'))
        replay=await self.enqueue();self.assertEqual(replay.status_code,200,replay.text);self.assertEqual(replay.json(),job.json());self.assertEqual(await self.job_count(),1)
        again=await self.client.post('/api/sales/v2/split/refunds',json=body,headers={'Authorization':'Bearer '+self.owner_token});self.assertEqual(again.status_code,200,again.text);self.assertEqual(again.content,refunded.content)
        self.assertEqual(await self.stock(),Decimal('99.25'));self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.c))).scalar_one(),before)
        origin=await self.db.get(SplitCaptureOrigin,UUID(self.input['client_sale_id']),populate_existing=True);self.assertEqual(origin.result_json.encode(),self.raw)
