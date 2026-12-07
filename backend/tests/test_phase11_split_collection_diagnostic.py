"""One failed new path only; raw trace goes to coordinator-private diagnostics."""
import json,os,traceback,unittest
from pathlib import Path
import test_phase11_split_collection_api as fixtures

class SplitCollectionDiagnostic(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=fixtures.SplitCollectionAPITests.asyncSetUp
 cleanup=fixtures.SplitCollectionAPITests.cleanup
 command=fixtures.SplitCollectionAPITests.command
 review_body=fixtures.SplitCollectionAPITests.review_body
 async def test_failed_new_post_reports_class_and_location_only(self):
  body=await self.command();self.client._transport.raise_app_exceptions=True
  try:
   r=await self.client.post(self.url,headers=self.headers,json=body)
   if r.status_code!=200:raise AssertionError('New post returned a non-200 response without a propagated exception')
  except BaseException as error:
   seen=set();rows=[]
   def walk(e):
    if e is None or id(e) in seen:return
    seen.add(id(e));rows.append({'class':type(e).__module__+'.'+type(e).__name__,'frames':[{'file':str(Path(f.filename).name),'line':f.lineno,'function':f.name} for f in traceback.extract_tb(e.__traceback__)]})
    for child in getattr(e,'exceptions',[]):walk(child)
    walk(e.__cause__);walk(e.__context__)
   walk(error);path=Path(os.environ['PHASE11_SAFE_DIAG']);path.write_text(json.dumps({'exception_chain':rows,'messages_and_values_omitted':True},indent=2)+'\n');path.chmod(0o600)
   raise
