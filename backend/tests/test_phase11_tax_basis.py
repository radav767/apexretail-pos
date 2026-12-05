"""FIN04: explicit saved basis agrees across canonical reporting populations."""
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo
import unittest
from sqlalchemy import select
from app.dashboard.accounting import build_tax_basis, utc_bounds
from app.dashboard.repository import DashboardRepository
from app.reports.repository import ReportsRepository
from app.reports.service import ReportsService
from app.models import Product, SaleItem
from app.sales.schema import SaleItemCreate
import test_phase11_tax_credit_refunds as fixtures

class TaxBasisTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.TaxCreditRefundTests.asyncSetUp
    cleanup = fixtures.TaxCreditRefundTests.cleanup
    sell = fixtures.TaxCreditRefundTests.sell
    refund = fixtures.TaxCreditRefundTests.refund

    async def summaries(self):
        today = datetime.now(ZoneInfo('Africa/Harare')).date()
        dashboard = await DashboardRepository(self.db).get_phase3_summary(self.company.id, range_key='custom', granularity='day', date_from=today, date_to=today, shop_id=self.shop.id)
        report = await ReportsService(ReportsRepository(self.db)).financial_summary(self.company.id, date_from=today, date_to=today, shop_id=self.shop.id)
        return dashboard, report

    async def test_real_inclusive_exclusive_exempt_discount_partial_final_and_unknown_evidence(self):
        # The original fixture explicitly represents known zero-tax/zero-cost.
        # This changes only new synthetic fixture evidence, never live history.
        self.item.tax_amount=0; self.item.tax_rate_snapshot=0; self.item.tax_exempt_snapshot=False; self.item.cost_snapshot_available=True
        self.item.line_cost=0; await self.db.commit()
        exempt=Product(company_id=self.company.id,name='Synthetic exempt cost',selling_price='.05',cost_price='.01',tax_exempt=True,track_inventory=False,product_type='service')
        self.db.add(exempt);await self.db.commit()
        for inclusive in (False,True):
            self.settings.tax_inclusive=inclusive;await self.db.commit()
            sale,items=await self.sell(items=[SaleItemCreate(product_id=self.product.id,quantity=3,discount_amount='.01'),SaleItemCreate(product_id=exempt.id,quantity=1)])
            await self.sales.create_refund(self.refund(sale,items[0],1),actor=self.owner)
            dash,report=await self.summaries();self.assertEqual(dash['tax_basis'],report['tax_basis'])
            basis=report['tax_basis'];self.assertTrue(basis['gross_profit_ex_tax']['available'])
            for old,new in [('tax_collected','tax_billed'),('net_sales_ex_tax','net_sales_ex_tax'),('gross_profit_ex_tax','gross_profit_ex_tax')]:
                self.assertEqual(report[old],basis[new]['value'])
            self.assertEqual(dash['metrics']['net_sales']['value'],report['net_sales'])
            for item in items:
                await self.sales.create_refund(self.refund(sale,item,2 if item.id==items[0].id else 1),actor=self.owner)
        dash,report=await self.summaries();self.assertEqual(report['net_sales'],Decimal('12'));self.assertEqual(report['tax_collected'],0)
        self.assertEqual(report['tax_basis']['net_sales_ex_tax']['value'],Decimal('12'))
        # Later catalogue prices/tax/cost cannot change saved financial basis.
        prior=report['tax_basis'];self.product.cost_price=99;self.product.selling_price=99;self.settings.tax_rate=99;await self.db.commit()
        self.assertEqual((await self.summaries())[1]['tax_basis'],prior)
        # Explicitly missing legacy cost prevents a fabricated numeric profit.
        self.item.cost_snapshot_available=None;await self.db.commit()
        dash,report=await self.summaries();self.assertEqual(dash['tax_basis'],report['tax_basis']);self.assertFalse(report['tax_basis']['gross_profit_ex_tax']['available']);self.assertIsNone(report['tax_basis']['gross_profit_ex_tax']['value']);self.assertTrue(report['tax_basis']['net_sales_ex_tax']['available'])
        self.item.tax_amount=None;await self.db.commit()
        dash,report=await self.summaries();self.assertFalse(dash['tax_basis']['net_sales_ex_tax']['available']);self.assertEqual(dash['tax_basis'],report['tax_basis'])

    async def test_tenant_shop_empty_range_and_current_http_role_scope(self):
        dash,report=await self.summaries();self.assertFalse(dash['tax_basis']['gross_profit_ex_tax']['available'])
        today=datetime.now(ZoneInfo('Africa/Harare')).date();start,end=utc_bounds(today,today)
        empty=await ReportsRepository(self.db).financial_summary(uuid4(),start,end)
        self.assertEqual(empty['tax_basis']['tax_billed']['value'],0);self.assertTrue(empty['tax_basis']['gross_profit_ex_tax']['available'])
        empty=await ReportsRepository(self.db).financial_summary(self.company.id,start,end,shop_id=uuid4());self.assertEqual(empty['tax_basis']['net_sales_ex_tax']['value'],0)
        future=today+timedelta(days=2);empty=await DashboardRepository(self.db).get_phase2_summary(self.company.id,range_key='custom',date_from=future,date_to=future);self.assertEqual(empty['tax_basis']['tax_billed']['value'],0)
        r=await self.client.get('/api/dashboard/summary-v2/'+str(uuid4()));self.assertEqual(r.status_code,403,r.text)
        r=await self.client.get('/api/dashboard/summary-v2/'+str(self.company.id));self.assertEqual(r.status_code,200,r.text);self.assertIn('tax_basis',r.json())
        self.user.role='cashier';await self.db.commit()
        r=await self.client.get('/api/dashboard/summary-v2/'+str(self.company.id));self.assertEqual(r.status_code,403,r.text)

    async def test_half_open_boundaries_do_not_count_refunds_or_other_periods_twice(self):
        stamp=self.sale.created_at
        repo=ReportsRepository(self.db)
        included=await repo.financial_summary(self.company.id,stamp,stamp+timedelta(microseconds=1))
        excluded=await repo.financial_summary(self.company.id,stamp-timedelta(days=1),stamp)
        self.assertEqual(included['net_sales'],Decimal('12'))
        self.assertEqual(excluded['net_sales'],0)
        self.assertEqual(excluded['tax_basis']['gross_profit_ex_tax']['value'],0)

    async def test_ranked_trend_breakdowns_pagination_and_csv_use_saved_basis(self):
        import csv, io
        from app.dashboard.service import DashboardService
        self.item.tax_amount=0;self.item.tax_rate_snapshot=0;self.item.tax_exempt_snapshot=False;self.item.cost_snapshot_available=True;self.item.line_cost=0
        self.product.name='=Synthetic source name';self.item.product_name='=Synthetic source name';await self.db.commit()
        sale,items=await self.sell(quantity=3)
        await self.sales.create_refund(self.refund(sale,items[0],1),actor=self.owner)
        today=datetime.now(ZoneInfo('Africa/Harare')).date()
        filters=dict(range_key='custom',date_from=today,date_to=today,shop_id=self.shop.id)
        repo=DashboardRepository(self.db);svc=DashboardService(repo)
        dash=await repo.get_phase3_summary(self.company.id,granularity='day',**filters)
        self.assertEqual(dash['trends'][0]['tax_basis'],dash['tax_basis'])
        for section in ['top_products','top_categories','payment_methods','shop_breakdown','cashier_breakdown']:
            values=dash[section]
            self.assertEqual(sum(row['tax_basis']['tax_billed']['value'] for row in values),dash['tax_basis']['tax_billed']['value'])
            content=await svc.export_phase3(self.company.id,section=section,granularity='day',**filters)
            exported=list(csv.DictReader(io.StringIO(content)))
            self.assertTrue(all(row['saved_basis_contract']=='saved-tax-cost-basis-v1' for row in exported))
            self.assertEqual(sum(Decimal(row['saved_net_sales_ex_tax']) for row in exported),dash['tax_basis']['net_sales_ex_tax']['value'])
        first=await repo.get_drilldown(self.company.id,limit=1,offset=0,**filters)
        second=await repo.get_drilldown(self.company.id,limit=1,offset=1,**filters)
        self.assertEqual(first['tax_basis'],second['tax_basis']);self.assertEqual(first['tax_basis'],dash['tax_basis']);self.assertNotEqual(first['rows'][0]['id'],second['rows'][0]['id'])
        totals=list(csv.DictReader(io.StringIO(await svc.export_drilldown(self.company.id,**filters))))[-1]
        self.assertEqual(Decimal(totals['saved_gross_profit_ex_tax']),dash['tax_basis']['gross_profit_ex_tax']['value'])
        self.assertEqual(totals['saved_gross_profit_ex_tax_available'],'True')
        product_csv=await svc.export_phase3(self.company.id,section='top_products',granularity='day',**filters);self.assertIn("'=Synthetic source name",product_csv)
        self.item.cost_snapshot_available=None;await self.db.commit()
        unknown=await repo.get_drilldown(self.company.id,limit=1,offset=0,**filters);self.assertIsNone(unknown['tax_basis']['gross_profit_ex_tax']['value'])
        totals=list(csv.DictReader(io.StringIO(await svc.export_drilldown(self.company.id,**filters))))[-1]
        self.assertEqual(totals['saved_gross_profit_ex_tax'],'');self.assertEqual(totals['saved_gross_profit_ex_tax_available'],'False')

    async def test_detail_inclusive_exclusive_exempt_multiple_positions_and_discount(self):
        self.item.tax_amount=0;self.item.tax_rate_snapshot=0;self.item.tax_exempt_snapshot=False;self.item.cost_snapshot_available=True;self.item.line_cost=0
        exempt=Product(company_id=self.company.id,name='Synthetic detail exempt',selling_price='.05',cost_price='.01',tax_exempt=True,track_inventory=False,product_type='service')
        self.db.add(exempt);await self.db.commit()
        for inclusive in (False,True):
            self.settings.tax_inclusive=inclusive;await self.db.commit()
            sale,items=await self.sell(items=[SaleItemCreate(product_id=self.product.id,quantity=3,discount_amount='.01'),SaleItemCreate(product_id=exempt.id,quantity=1)])
            await self.sales.create_refund(self.refund(sale,items[0],1),actor=self.owner)
            dash,report=await self.summaries()
            for section in ['top_products','top_categories','payment_methods','shop_breakdown','cashier_breakdown']:
                for metric in ('tax_billed','net_sales_ex_tax','gross_profit_ex_tax'):
                    self.assertTrue(all(row['tax_basis'][metric]['available'] for row in dash[section]))
                    self.assertEqual(sum(row['tax_basis'][metric]['value'] for row in dash[section]),report['tax_basis'][metric]['value'])

class BasisPolicyTests(unittest.TestCase):
    def test_zero_tax_requires_saved_evidence_and_empty_population_is_known_zero(self):
        empty=build_tax_basis({});self.assertEqual(empty['tax_billed']['value'],0)
        legacy=build_tax_basis({'transaction_count':1,'net_sales':10,'tax_collected':0,'known_cost_count':1})
        self.assertFalse(legacy['tax_billed']['available']);self.assertFalse(legacy['gross_profit_ex_tax']['available']);self.assertTrue(legacy['cost_of_sales']['available'])
