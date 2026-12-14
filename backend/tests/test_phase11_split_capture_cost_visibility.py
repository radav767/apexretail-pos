"""NEW real review privacy/source-fence acceptance; no old six API cases repeated."""
import copy,unittest
from uuid import UUID,uuid4
from decimal import Decimal
from sqlalchemy import select
from app.models import Employee,Product,SaleItem
import test_phase11_split_capture_api as fixtures

class SplitCaptureCostVisibilityTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.SplitCaptureTests.cleanup
    request=fixtures.SplitCaptureTests.request
    reviewed=fixtures.SplitCaptureTests.reviewed
    stock=fixtures.SplitCaptureTests.stock
    counts=fixtures.SplitCaptureTests.counts
    open_shift=fixtures.SplitCaptureTests.open_shift
    async def asyncSetUp(self):
        await fixtures.SplitCaptureTests.asyncSetUp(self)
        product=await self.db.get(Product,self.p);product.cost_price=Decimal('3.25')
        employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'product_costs_view':False,'profits_view':False}
        await self.db.commit()
    async def test_restricted_review_cost_permissions_source_hash_and_posting_preserve_original_contract(self):
        sensitive={'unit_cost','line_cost','cost_snapshot_available','cost_price','profit','gross_profit','net_profit','profit_amount','margin','profit_margin'}
        def keys(value):
            if isinstance(value,dict):return set(value)|set().union(*(keys(v) for v in value.values()))
            if isinstance(value,list):return set().union(*(keys(v) for v in value))
            return set()
        first_body,first=await self.reviewed();before=await self.counts()
        self.assertTrue(sensitive.isdisjoint(keys(first)),sensitive&keys(first))
        self.assertNotIn('stock_sources',first);self.assertNotIn('batch_allocations',first);self.assertNotIn('customer_outstanding',first)
        self.assertEqual(Decimal(first['items'][0]['unit_price']),12);self.assertEqual(Decimal(first['items'][0]['line_total']),12)
        for cost,profit in [(False,True),(True,False),(True,True),(False,False)]:
            with self.subTest(cost=cost,profit=profit):
                employee=await self.db.get(Employee,self.e);employee.permissions={**employee.permissions,'product_costs_view':cost,'profits_view':profit};await self.db.commit()
                original,view=await self.reviewed()
                self.assertEqual(view['review_sha256'],first['review_sha256'],'Permission redaction must not rewrite internal source identity')
                self.assertEqual(original['original_v2'],first_body['original_v2']);self.assertEqual(original['review_input'],first_body['review_input'])
                if cost:
                    self.assertEqual(Decimal(view['items'][0]['unit_cost']),Decimal('3.25'));self.assertEqual(Decimal(view['items'][0]['line_cost']),Decimal('3.25'));self.assertTrue(view['items'][0]['cost_snapshot_available'])
                else:self.assertTrue(sensitive.isdisjoint(keys(view)),sensitive&keys(view))
                self.assertTrue({'profit','gross_profit','net_profit','profit_amount','margin','profit_margin'}.isdisjoint(keys(view)))
                self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        # Hidden saved cost still participates in the SAME original source hash.
        # A price-identical cost change cannot post a stale reviewed request.
        product=await self.db.get(Product,self.p);product.cost_price=Decimal('4.75');await self.db.commit()
        ignored,new_review=await self.reviewed();self.assertNotEqual(new_review['review_sha256'],first['review_sha256']);self.assertTrue(sensitive.isdisjoint(keys(new_review)))
        await self.request('',first_body,409);self.assertEqual(await self.counts(),before);self.assertEqual(await self.stock(),100)
        cancelled=await self.request('/cancel',{'contract_version':'split-capture-cancel-v1','original':first_body,'reason':'Synthetic original source changed; preserve old wrapper'})
        self.assertEqual(cancelled.json()['status'],'cancelled');self.assertEqual(await self.stock(),100)
        fresh=copy.deepcopy(self.input);fresh.update(request_id=str(uuid4()),client_sale_id=str(uuid4()));fresh['tenders']=[{**row,'id':str(uuid4())} for row in fresh['tenders']]
        final_body,final_review=await self.reviewed(fresh);self.assertTrue(sensitive.isdisjoint(keys(final_review)))
        posted=await self.request('',final_body);self.assertEqual(posted.content,(await self.request('',final_body)).content);self.assertEqual(await self.stock(),99)
        line=(await self.db.execute(select(SaleItem).where(SaleItem.sale_id==UUID(posted.json()['sale']['id'])))).scalar_one()
        self.assertEqual(line.unit_cost,Decimal('4.75'));self.assertEqual(line.line_cost,Decimal('4.75'))
        self.assertTrue(sensitive.isdisjoint(keys(posted.json())))
