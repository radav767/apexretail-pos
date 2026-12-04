"""Coordinated main-application wiring/current-scope recovery; no provider actions."""
import unittest
from datetime import datetime,timedelta,timezone
from uuid import uuid4,UUID
from unittest.mock import patch
from sqlalchemy import select,update
from app.main import app
from app.models import BusinessSession,Employee,WorkflowCommand,WorkflowRecord
from app.auth.security import create_access_token,create_employee_access_token
from app.core.config import get_settings
from app.accounting.foundation import settings
import test_phase11_procurement as fixtures

class ProgrammeIntegrationTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.ProcurementTests.cleanup
    post=fixtures.ProcurementTests.post
    stock=fixtures.ProcurementTests.stock
    async def asyncSetUp(self):
        await fixtures.ProcurementTests.asyncSetUp(self)
        self.sid=uuid4();self.db.add(BusinessSession(id=self.sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));await self.db.commit()
        self.client.headers['Authorization']='Bearer '+create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(self.sid))
    async def recover(self,kind,body,record=None,status=200):
        data={'company_id':str(self.c),'request_id':body['request_id'],'original_kind':kind,'original_payload':body,'record_id':record,'reason':'Synthetic original response recovery'}
        r=await self.client.post('/api/inventory/workflows/commands/'+body['request_id']+'/cancel',json=data);self.assertEqual(r.status_code,status,r.text);return r.json()
    async def test_main_scoped_preferences_and_committed_cancel_recovery_keep_original(self):
        body={'contract_version':'pos-selling-preferences-v1','company_id':str(self.c),'request_id':str(uuid4()),'scope':'company','version':0,'preferences':{'color_scheme':'dark','product_view':'list','customer_display':'cart'}}
        first=await self.client.put('/api/settings/pos-preferences/'+str(self.c),json=body);self.assertEqual(first.status_code,200,first.text)
        repeated=await self.client.put('/api/settings/pos-preferences/'+str(self.c),json=body);self.assertEqual(repeated.content,first.content)
        recovered=await self.recover('pos_selling_prefs',body,first.json()['id']);self.assertEqual(recovered['status'],'committed');self.assertEqual(recovered['result'],first.json())
        current=await self.client.get('/api/settings/pos-preferences/'+str(self.c),params={'branch_id':str(self.b),'device_id':str(self.device.id)});self.assertEqual(current.status_code,200,current.text);self.assertEqual(current.json()['effective']['color_scheme'],'dark');self.assertEqual(await self.stock(),100)
        await self.db.execute(update(BusinessSession).where(BusinessSession.id==self.sid).values(revoked_at=datetime.now(timezone.utc)));await self.db.commit();await self.recover('pos_selling_prefs',body,first.json()['id'],401)
    async def test_main_accounting_generic_record_and_recovery_require_financial_owner(self):
        body={'contract_version':'accounting-mapping-v1','company_id':str(self.c),'request_id':str(uuid4()),'branch_id':str(self.b),'target_key':'SYN-'+uuid4().hex,'target_label':'Synthetic uncommissioned mapping','mappings':[{'measure':'billed','account_id':'SYNTHETIC'}]}
        with patch.object(settings(),'preparation_mode','prepare'):
            first=await self.client.post('/api/accounting/preparation/mappings',json=body)
        self.assertEqual(first.status_code,200,first.text);id=first.json()['id'];recovered=await self.recover('accounting_mapping',body,id);self.assertEqual(recovered['result'],first.json())
        self.employee.permissions={**self.employee.permissions,'business_settings_manage':True,'revenue_view':False};await self.db.commit()
        token=create_employee_access_token(employee_id=str(self.e),company_id=str(self.c),role=self.employee.role,session_version=self.employee.session_version)
        r=await self.client.get(f'/api/inventory/workflows/{self.c}/{id}',headers={'Authorization':'Bearer '+token});self.assertEqual(r.status_code,403,r.text)
        with patch.object(settings(),'preparation_mode','disabled'):
            repeated=await self.client.post('/api/accounting/preparation/mappings',json=body);self.assertEqual(repeated.content,first.content)
        self.assertFalse(first.json()['payload']['vendor_verified']);self.assertEqual(await self.stock(),100)
    async def test_main_unconfigured_mail_sink_and_count_capabilities_are_truthful(self):
        self.assertEqual(get_settings().document_email_mode,'disabled')
        r=await self.client.get(f'/api/inventory/workflows/document-mail/capabilities/{self.c}');self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['smtp_configured']);self.assertFalse(r.json()['provider_delivery_accepted']);self.assertEqual(r.headers['cache-control'],'no-store')
        r=await self.client.get(f'/api/inventory/workflows/capabilities/{self.c}/current');self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['delivery_sink_available'])
        r=await self.client.get(f'/api/inventory/count-workspace/catalog/{self.c}',params={'branch_id':str(self.b),'search':'Synthetic'});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(await self.stock(),100)
