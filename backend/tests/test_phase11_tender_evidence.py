"""Original C08/C09 reporting never invents absent saved tax/cost evidence."""
from datetime import datetime, timedelta, timezone
import unittest
from app.accounting.tender_flows import report
import test_phase11_tax_credit_refunds as fixtures

class TenderEvidenceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.TaxCreditRefundTests.asyncSetUp
    cleanup=fixtures.TaxCreditRefundTests.cleanup
    async def test_missing_line_snapshots_are_unavailable_and_explicit_zero_is_distinct(self):
        start=datetime.now(timezone.utc)-timedelta(days=1);end=start+timedelta(days=2)
        value=await report(self.db,self.owner,self.company.id,start,end)
        self.assertEqual(value['valuation_evidence_contract'],'saved-tax-cost-evidence-v1')
        self.assertEqual(value['revenue'][0]['unknown_cost_receipts'],1)
        self.assertEqual(value['revenue'][0]['unknown_tax_receipts'],1)
        self.item.line_cost=0;self.item.cost_snapshot_available=True;self.item.tax_amount=0;self.item.tax_rate_snapshot=0;self.item.tax_exempt_snapshot=False
        await self.db.commit()
        known=await report(self.db,self.owner,self.company.id,start,end)
        self.assertEqual(known['revenue'][0]['unknown_cost_receipts'],0)
        self.assertEqual(known['revenue'][0]['unknown_tax_receipts'],0)
        self.assertEqual(known['event_count'],value['event_count'])
        self.assertEqual(known['cash_original_units'],value['cash_original_units'])
        # Explicit line/header disagreement is unknown, never catalog-backfilled.
        self.item.tax_amount=1;await self.db.commit()
        mismatch=await report(self.db,self.owner,self.company.id,start,end)
        self.assertEqual(mismatch['revenue'][0]['unknown_tax_receipts'],1)

    async def test_payment_authority_does_not_disclose_costs_without_profit_permission(self):
        start=datetime.now(timezone.utc)-timedelta(days=1);end=start+timedelta(days=2)
        self.employee.permissions={**(self.employee.permissions or {}),'revenue_view':True,'credit_settlements':True,'profits_view':False}
        await self.db.commit()
        restricted=await report(self.db,self.waiter,self.company.id,start,end)
        self.assertFalse(restricted['cost_visible'])
        self.assertIsNone(restricted['revenue'][0]['cost'])
        self.assertIsNone(restricted['revenue'][0]['unknown_cost_receipts'])
        self.employee.permissions={**self.employee.permissions,'profits_view':True};await self.db.commit()
        allowed=await report(self.db,self.waiter,self.company.id,start,end)
        self.assertTrue(allowed['cost_visible'])
        self.assertEqual(allowed['event_count'],restricted['event_count'])
        self.assertEqual(allowed['cash_original_units'],restricted['cash_original_units'])
