"""Coordinator selects ONLY before AW against the accepted old AV capture source.
Private synthetic credential/body/response custody never enters Git or stdout.
"""
import base64,json,os,unittest
from pathlib import Path
import test_phase11_split_capture_api as fixtures
class OldCaptureSeedTests(unittest.IsolatedAsyncioTestCase):
    cleanup=fixtures.SplitCaptureTests.cleanup
    open_shift=fixtures.SplitCaptureTests.open_shift
    request=fixtures.SplitCaptureTests.request
    reviewed=fixtures.SplitCaptureTests.reviewed
    stock=fixtures.SplitCaptureTests.stock
    asyncSetUp=fixtures.SplitCaptureTests.asyncSetUp
    async def test_retain_one_actual_old_native_style_capture_before_AW(self):
        from sqlalchemy import text
        self.assertEqual((await self.db.execute(text('SELECT version_num FROM alembic_version'))).scalar_one(),'p11av_split_capture')
        body,_=await self.reviewed();response=await self.request('',body);self.assertNotIn('capture_receipt',response.json());self.assertEqual(await self.stock(),99)
        await self.db.commit();await self.transaction.commit()
        path=Path(os.environ['APEX_CAPTURE_OLD_SEED_PATH']);self.assertTrue(str(path).startswith('/tmp/'));self.assertFalse(path.exists())
        payload={'synthetic_only':True,'company_id':str(self.c),'body':body,'authorization':self.cashier_headers['Authorization'],'response_b64':base64.b64encode(response.content).decode(),'sale_id':response.json()['sale']['id'],'pin_login':{'company_id':str(self.c),'branch_id':str(self.b),'device_id':self.body['device_id'],'device_key':self.body['device_key'],'pin':'1234'}}
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as handle:json.dump(payload,handle)
        print('Retained one genuine old native-style synthetic capture; private custody saved without printing credentials/body/customer data')
