"""FIN06: advisory capabilities must not promise unsupported new base precision."""
import unittest
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch
from sqlalchemy import select, delete
from app.auth.security import hash_session_token
from app.models import CompanyCurrency, Company, CompanySetting
from app.core.config import get_settings
from app.currencies.financial_precision import financial_precision_profile
import test_phase11_tax_credit_refunds as fixtures

class FinancialPrecisionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.TaxCreditRefundTests.asyncSetUp
    cleanup=fixtures.TaxCreditRefundTests.cleanup

    async def test_current_api_capabilities_deny_zero_one_base_without_mutating_legacy(self):
        base=(await self.db.execute(select(CompanyCurrency).where(CompanyCurrency.company_id==self.company.id,CompanyCurrency.is_base.is_(True)))).scalar_one()
        config=get_settings();original=(self.sale.id,self.sale.total_amount,self.settings.currency_config_version)
        token='synthetic-precision-'+uuid4().hex;self.session.token_hash=hash_session_token(token);self.employee.permissions={**self.employee.permissions,'sales_refund':True};await self.db.commit()
        pos={'Authorization':'Bearer '+token}
        with patch.object(config,'purchase_terms_mode','test'),patch.object(config,'quotation_pricing_mode','test'),patch.object(config,'collection_refund_mode','test'):
            for places in (0,1,2,3,4):
                base.decimal_places=places;await self.db.commit()
                caps=await self.client.get('/api/inventory/workflows/capabilities/'+str(self.company.id)+'/current');self.assertEqual(caps.status_code,200,caps.text)
                profile=await self.client.get('/api/operations/profile');self.assertEqual(profile.status_code,200,profile.text)
                refund=await self.client.get('/api/sales/v3/collection-refunds/availability/'+str(self.company.id),headers=pos);self.assertEqual(refund.status_code,200,refund.text)
                supported=places==2
                for response in (caps,profile,refund):
                    value=response.json()['financial_precision'];self.assertEqual(value['supported'],supported);self.assertEqual(value['base_decimal_places'],places);self.assertEqual(value['required_base_decimal_places'],2)
                    self.assertEqual(value['reason'] is None,supported)
                self.assertEqual(caps.json()['purchase_terms_available'],supported)
                self.assertEqual(profile.json()['quotation_pricing_enabled'],supported)
                self.assertEqual(refund.json()['posting_available'],supported)
                self.assertTrue(caps.json()['manage_purchasing']);self.assertTrue(caps.json()['count'])
                self.assertEqual((self.sale.id,self.sale.total_amount,self.settings.currency_config_version),original)
            foreign=await self.client.get('/api/inventory/workflows/capabilities/'+str(uuid4())+'/current');self.assertEqual(foreign.status_code,403,foreign.text)
        # Disabling new modes remains effective even when precision is supported.
        base.decimal_places=2;await self.db.commit()
        denied=await self.client.get('/api/sales/v3/collection-refunds/availability/'+str(self.company.id),headers=pos);self.assertFalse(denied.json()['posting_available'])
        self.session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
        revoked=await self.client.get('/api/sales/v3/collection-refunds/availability/'+str(self.company.id),headers=pos);self.assertEqual(revoked.status_code,401,revoked.text)

    async def test_missing_base_is_unavailable_never_inferred_from_company_setting(self):
        # A genuine separate legacy-shaped synthetic tenant has a currency label,
        # but no configured currency row. Do not bypass the active-base DB guard.
        other=Company(name='Synthetic missing precision',owner_email=uuid4().hex+'@example.test')
        self.db.add(other);await self.db.flush();identifier=other.id
        self.db.add(CompanySetting(company_id=identifier,currency_code='USD',decimal_places=2));await self.db.commit()
        async def remove_fixture():
            await self.db.rollback();await self.db.execute(delete(Company).where(Company.id==identifier));await self.db.commit()
        self.addAsyncCleanup(remove_fixture)
        value=await financial_precision_profile(self.db,identifier)
        self.assertFalse(value['supported']);self.assertIsNone(value['base_decimal_places']);self.assertIsNone(value['base_currency_code'])
        saved=(await self.db.execute(select(CompanySetting).where(CompanySetting.company_id==identifier))).scalar_one()
        self.assertEqual(saved.currency_code,'USD');self.assertEqual(saved.decimal_places,2)
