"""Original C11 business-copy/output parity; synthetic source services only."""
import unittest
from unittest.mock import patch
import inspect
from uuid import uuid4,UUID
from datetime import datetime,timedelta,timezone
from app.auth.security import create_access_token
from app.models import BusinessSession,Product
from app.core.config import get_settings
import test_phase11_split_collection_api as fixtures

class SplitCollectionOutputTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
    cleanup=fixtures.SplitCollectionAPITests.cleanup
    command=fixtures.SplitCollectionAPITests.command
    review_body=fixtures.SplitCollectionAPITests.review_body
    post=fixtures.SplitCollectionAPITests.post
    stock=fixtures.SplitCollectionAPITests.stock
    count=fixtures.SplitCollectionAPITests.count
    async def test_original_credit_note_and_pdf_bind_all_sources_without_new_stock_or_payment(self):
        posted=await self.post(await self.command());sale=posted.json()['sale']
        await self.db.refresh(self.user) # Review rollback expires unrelated ORM fixture rows.
        sid=uuid4();self.db.add(BusinessSession(id=sid,user_id=self.u,company_id=self.c,session_version=self.user.session_version,remembered=False,audience='backoffice',expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));await self.db.commit()
        headers={'Authorization':'Bearer '+create_access_token(str(self.u),self.user.email,session_version=self.user.session_version,session_id=str(sid))}
        async def request(path,body):
            response=await self.client.post('/api/inventory/workflows'+path,headers=headers,json={'company_id':str(self.c),'request_id':str(uuid4()),**body});self.assertEqual(response.status_code,200,response.text[:800]);return response
        template=(await request('/templates',{'branch_id':str(self.b),'paper':'A4','blocks':[{'kind':'title','text':'Synthetic original split-credit return'},{'kind':'items'},{'kind':'totals'}]})).json()
        body={'company_id':str(self.c),'request_id':str(uuid4()),'contract_version':'business-document-copy-v1','purpose':'customer_credit_note','source_kind':'refund','source_id':sale['id'],'template_id':template['id']}
        from app.workflows import presentation_sources
        original_unavailable=presentation_sources.unavailable;guard_sites=[]
        def diagnosed(*args,**kwargs):
            frame=inspect.currentframe().f_back;guard_sites.append(frame.f_code.co_name+':'+str(frame.f_lineno))
            return original_unavailable(*args,**kwargs)
        with patch.object(presentation_sources,'unavailable',diagnosed):
            first=await self.client.post('/api/inventory/workflows/business-documents',json=body,headers=headers)
        self.assertEqual(first.status_code,200,first.text[:1000]+' guard sites '+str(guard_sites));document=first.json();source=document['payload']['source_snapshot']['business_source']
        self.assertEqual(source['split_collection_allocations'],sale['split_collection_accounting'])
        components=source['original_sale']['discount_component_evidence'];self.assertFalse(components['all_components_retained']);self.assertIsNone(components['sale_discount_amount']);self.assertIn('Not separately retained',document['payload']['html'])
        old_invoice={**body,'request_id':str(uuid4()),'purpose':'customer_invoice_copy','source_kind':'sale','source_id':str(self.orig)}
        denied=await self.client.post('/api/inventory/workflows/business-documents',json=old_invoice,headers=headers);self.assertEqual(denied.status_code,409) # Generic original-invoice gate is unchanged.
        self.assertEqual({r['source_kind'] for r in source['original_cash_source_commands']},{'tender','collection'})
        self.assertEqual(source['split_collection_response_proof']['request_id'],posted.json()['request_id'])
        self.assertEqual(len(source['debt_reductions']),1);self.assertFalse(source['external_payment_confirmed'])
        output=(await request('/outputs',{'document_id':document['id'],'format':'pdf'})).json();path=f'/api/inventory/workflows/outputs/{self.c}/{output["id"]}/download';pdf=await self.client.get(path,headers=headers);self.assertEqual(pdf.status_code,200,pdf.text[:100] if pdf.status_code!=200 else '');self.assertTrue(pdf.content.startswith(b'%PDF-'))
        product=await self.db.get(Product,self.p);product.name='Later unrelated current catalog';product.selling_price=99;await self.db.commit()
        settings=get_settings();old=settings.split_collection_refund_mode;settings.split_collection_refund_mode='disabled'
        try:
            retry=await self.client.post('/api/inventory/workflows/business-documents',json=body,headers=headers);self.assertEqual(retry.status_code,200,retry.text[:400]);self.assertEqual(retry.content,first.content)
            self.assertEqual((await self.client.get(path,headers=headers)).content,pdf.content)
            original=await self.client.get('/api/inventory/workflows/documents/'+str(self.c)+'/'+document['id']+'/html',headers=headers);self.assertEqual(original.status_code,200);self.assertEqual(original.text,document['payload']['html'])
        finally:settings.split_collection_refund_mode=old
        original_response=await self.client.get(self.url+f'/receipt/{self.c}/{sale["id"]}',headers=self.headers);self.assertEqual(original_response.content,posted.content)
        self.assertEqual(await self.stock(),100)
        session=await self.db.get(BusinessSession,sid);session.revoked_at=datetime.now(timezone.utc);await self.db.commit()
        self.assertEqual((await self.client.get(path,headers=headers)).status_code,401)
