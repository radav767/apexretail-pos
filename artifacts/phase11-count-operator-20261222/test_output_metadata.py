"""Functional route/DTO checks only; no database or credential service is used."""
import copy,unittest
from types import SimpleNamespace
from uuid import UUID
import httpx
from fastapi import FastAPI
from app.workflows.core import WorkflowService
from app.workflows.router import router,service
C=UUID('11111111-1111-4111-8111-111111111111');B=UUID('22222222-2222-4222-8222-222222222222');R=UUID('44444444-4444-4444-8444-444444444444')
class FakeDB:
    def __init__(self,row):self.row=row;self.statements=[]
    async def execute(self,query):
        self.statements.append(query)
        return SimpleNamespace(scalars=lambda:[self.row])
class Listing(WorkflowService):
    def __init__(self,row):super().__init__(FakeDB(row),SimpleNamespace(employee=None,role='owner'));self.row=row
    def authorize(self,*args,**kwargs):pass # Dependency fixture: this is not an authority test.
    async def branch(self,company,branch):return None
    async def record(self,company,id,kind=None,lock=False):return self.row
class OutputMetadataTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.row=SimpleNamespace(id=R,kind='document_output',state='generated',version=1,company_id=C,branch_id=B,payload={'document_id':str(R),'source_kind':'count_sheet','format':'pdf','data_base64':'JVBERi1zeW50aGV0aWM=','content_digest':'0'*64,'size_bytes':14})
        self.original=copy.deepcopy(self.row.payload);self.svc=Listing(self.row)
        async def fixture_service():return self.svc
        app=FastAPI();app.include_router(router);app.dependency_overrides[service]=fixture_service
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://ordinary.invalid');self.addAsyncCleanup(self.client.aclose)
    async def test_list_accepts_output_kind_and_preserves_stored_binary(self):
        result=await self.client.get(f'/inventory/workflows/{C}',params={'kind':'document_output','branch_id':str(B),'limit':50,'offset':100})
        self.assertEqual(result.status_code,200,result.text);value=result.json()[0]
        self.assertEqual(value['payload']['source_kind'],'count_sheet');self.assertNotIn('data_base64',value['payload']);self.assertEqual(self.row.payload,self.original)
        query=self.svc.db.statements[0];self.assertEqual(query._limit_clause.value,50);self.assertEqual(query._offset_clause.value,100)
    async def test_direct_output_record_has_same_metadata_without_rewriting_payload(self):
        result=await self.client.get(f'/inventory/workflows/{C}/{R}');self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['payload']['document_id'],str(R));self.assertNotIn('data_base64',result.json()['payload']);self.assertEqual(self.row.payload,self.original)
    async def test_existing_count_summary_is_unchanged(self):
        self.row.kind='count';self.row.payload={'scope':'partial','rows':[{'measured':None},{'measured':'0'}]}
        result=await self.client.get(f'/inventory/workflows/{C}',params={'kind':'count','branch_id':str(B)})
        self.assertEqual(result.status_code,200,result.text);self.assertEqual(result.json()[0]['payload'],{'scope':'partial','positions':2,'entered':1})
if __name__=='__main__':unittest.main(verbosity=2)
