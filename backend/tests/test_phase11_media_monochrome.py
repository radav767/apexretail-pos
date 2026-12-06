"""Original L02 deterministic conversion/resource rules, without DB or network."""
import base64,hashlib,io,unittest
from fastapi import HTTPException
from PIL import Image,PngImagePlugin
from app.workflows.media_monochrome import monochrome

def payload(image):
    output=io.BytesIO();metadata=PngImagePlugin.PngInfo();metadata.add_text('private','never retain')
    image.save(output,format='PNG',pnginfo=metadata);raw=output.getvalue()
    return dict(content_type='image/png',data_base64=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),size_bytes=len(raw),width=image.width,height=image.height,validation_version=1)

class MonochromeTests(unittest.TestCase):
    def test_fixed_alpha_luminance_threshold_and_proportions(self):
        image=Image.new('RGBA',(6,1));image.putdata([(0,0,0,255),(255,255,255,255),(127,127,127,255),(128,128,128,255),(0,0,0,0),(0,0,0,127)])
        original=payload(image);before=original.copy();derived=monochrome(original)
        self.assertEqual(original,before);self.assertEqual(derived['source_sha256'],original['sha256']);self.assertEqual(monochrome(original),derived)
        with Image.open(io.BytesIO(base64.b64decode(derived['data_base64']))) as result:
            self.assertEqual(result.mode,'1');self.assertEqual(result.size,(6,1));self.assertEqual(list(result.getdata()),[0,255,0,255,255,255]);self.assertNotIn('private',result.info)
    def test_original_evidence_and_resource_bounds_fail_closed(self):
        original=payload(Image.new('RGBA',(20,10),'green'))
        for changed,status in [({'sha256':'0'*64},409),({'size_bytes':1},409),({'width':True},413),({'height':301},413),({'width':601},413),({'width':19},415),({'data_base64':'%%%bad'},409),({'data_base64':'A'*350000},413),({'monochrome_version':'private-logo-monochrome-v1'},409),({'validation_version':True},409),({'content_type':'image/jpeg'},409)]:
            with self.subTest(changed=changed),self.assertRaises(HTTPException) as caught:monochrome({**original,**changed})
            self.assertEqual(caught.exception.status_code,status)
    def test_corrupt_and_animated_originals_are_not_decoded_as_a_static_logo(self):
        original=payload(Image.new('RGBA',(2,2),'black'))
        animation=io.BytesIO();Image.new('RGB',(2,2),'red').save(animation,format='PNG',save_all=True,append_images=[Image.new('RGB',(2,2),'blue')],duration=20,loop=0)
        for raw in [b'not PNG',animation.getvalue()]:
            with self.assertRaises(HTTPException) as caught:monochrome({**original,'data_base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'size_bytes':len(raw)})
            self.assertEqual(caught.exception.status_code,415)
