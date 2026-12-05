"""Distinct saved precisions must never collapse before a target-shift check."""
import unittest
from uuid import UUID,uuid4
from decimal import Decimal
from unittest.mock import patch
from sqlalchemy import select,func
from app.models import Employee,SaleItem,InventoryBalance,InventoryMovement,CreditCollectionRefund,RefundCommandReceipt,CreditSettlement
from app.auth.security import hash_session_token
from app.sales import collection_refunds
import test_phase11_collection_precision as fixtures

class CollectionShiftPrecisionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.CollectionPrecisionTests.asyncSetUp
    cleanup=fixtures.CollectionPrecisionTests.cleanup
    sell=fixtures.CollectionPrecisionTests.sell
    debt=fixtures.CollectionPrecisionTests.debt
    foreign=fixtures.CollectionPrecisionTests.foreign
    async def test_same_code_distinct_original_precisions_cannot_hide_in_target_shift_map(self):
        foreign=await self.foreign(0);code=foreign.code;pid=self.product.id;collections=[]
        for places in [0,1]:
            foreign.decimal_places=places;await self.db.commit()
            r=await self.client.post('/api/credit/settlements',json={'company_id':str(self.company_id),'branch_id':str(self.branch_id),'receivable_id':str(self.receivable.id),'payment_method':'cash','payment_currency_code':code,'original_amount':'10','idempotency_key':str(uuid4())});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['payment_places_snapshot'],places);collections.append(r.json())
        employee=await self.db.get(Employee,self.employee.id);employee.permissions={**employee.permissions,'sales_refund':True,'shifts_open':True,'shifts_close':True};token='synthetic-mixed-precision-'+uuid4().hex;self.session.token_hash=hash_session_token(token);await self.db.commit();headers={'Authorization':'Bearer '+token}
        opened=await self.client.post('/api/shifts/open',headers=headers,json={'opening_balances':[{'currency_code':'USD','amount':'0'},{'currency_code':code,'amount':'0'}],'idempotency_key':str(uuid4())});self.assertEqual(opened.status_code,200,opened.text);shift=opened.json();self.assertEqual(next(c for c in shift['currencies'] if c['currency_code']==code)['decimal_places'],1)
        item=(await self.db.execute(select(SaleItem.id).where(SaleItem.sale_id==self.original.id))).scalar_one()
        body={'contract_version':'collection-refund-v1','request_id':str(uuid4()),'company_id':str(self.company_id),'branch_id':str(self.branch_id),'device_id':str(self.device.id),'assignment_revision':1,'shift_id':shift['id'],'original_sale_id':str(self.original.id),'reason':'Synthetic original precision mismatch review','items':[{'sale_item_id':str(item),'quantity':'3'}]}
        quantity=lambda: self.db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==self.company_id,InventoryBalance.product_id==pid))
        before=(await quantity()).scalar_one();count=(await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.company_id))).scalar_one()
        with patch.object(collection_refunds.settings,'collection_refund_mode','test'):
            review=await self.client.post('/api/sales/v3/collection-refunds/review',headers=headers,json=body);self.assertEqual(review.status_code,409,review.text)
            proposed={**body,'expected_total':'30','expected_debt_reduction':'10','allocations':[{'collection_id':c['id'],'payment_currency_code':code,'payment_places_snapshot':p,'exchange_rate_snapshot':'1','amount_base':'10','amount_original':'10'} for p,c in zip([0,1],collections)]}
            denied=await self.client.post('/api/sales/v3/collection-refunds',headers=headers,json=proposed);self.assertEqual(denied.status_code,409,denied.text)
            self.assertEqual((await quantity()).scalar_one(),before);self.assertEqual((await self.db.execute(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.company_id==self.company_id))).scalar_one(),count);self.assertIsNone(await self.db.get(RefundCommandReceipt,UUID(body['request_id'])))
            self.assertEqual((await self.db.execute(select(func.count()).select_from(CreditCollectionRefund).where(CreditCollectionRefund.company_id==self.company_id))).scalar_one(),0)
            # Original debt-only return stays available; it pays no native source.
            debt={**body,'request_id':str(uuid4()),'items':[{'sale_item_id':str(item),'quantity':'1'}]};r=await self.client.post('/api/sales/v3/collection-refunds/review',headers=headers,json=debt);self.assertEqual(r.status_code,200,r.text);plan=r.json();self.assertEqual(plan['allocations'],[])
            posted=await self.client.post('/api/sales/v3/collection-refunds',headers=headers,json={**debt,'expected_total':plan['requested_base'],'expected_debt_reduction':plan['debt_reduction_base'],'allocations':[]});self.assertEqual(posted.status_code,200,posted.text);self.assertEqual((await quantity()).scalar_one(),before+1)
        saved=(await self.db.execute(select(CreditSettlement).where(CreditSettlement.company_id==self.company_id).order_by(CreditSettlement.created_at,CreditSettlement.id))).scalars().all();self.assertEqual([r.payment_places_snapshot for r in saved],[0,1]);self.assertEqual([r.original_amount for r in saved],[Decimal('10'),Decimal('10')])
