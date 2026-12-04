"""New bounded style rendering, preserving legacy deterministic output bytes."""
import ast,copy,hashlib,io,subprocess,unittest
from unittest.mock import patch
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.workflows import outputs
from app.workflows.design import style_snapshot,render_design,FONT_SHA256
from app.workflows.design_schema import DesignInput,DocumentStyle
from app.workflows.schema import TemplateInput
from app.workflows.documents import render

class DesignTests(unittest.TestCase):
    def setUp(self):
        self.template={'paper':'80mm','blocks':[{'kind':'title','text':'Synthetic é document'},{'kind':'items'},{'kind':'totals'}],'layout_version':2}
        self.snapshot={'title':'Sale document','identity':'Synthetic original','notice':'Not payment confirmation','source_id':str(uuid4()),'rows':[{'name':'Café Ω','quantity':'2','amount':'10.00'}],'totals':{'Tax':'1.00','Total':'10.00'},'payment_rows':[['Cash tender','12.00'],['Cash change','2.00']]}
    def designed(self,**style):return {**self.template,'layout_version':3,'style':style_snapshot(DocumentStyle(**style))}
    def test_legacy_PDF_bytes_and_engine_remain_identical_to_frozen_programme_base(self):
        from pathlib import Path
        frozen=(Path(__file__).parent/'fixtures/phase11_legacy_outputs_f9242b1.py').read_bytes()
        self.assertEqual(hashlib.sha256(frozen).hexdigest(),'3a87a5d9d38ce5cc2c8f32a8a5741f14e4a5cc161c78fc45e7e68699ee85aa01')
        old=frozen.decode('utf-8')
        tree=ast.parse(old);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='pdf_bytes');namespace=outputs.__dict__.copy();exec(compile(ast.Module(body=[fn],type_ignores=[]),'<frozen-original>','exec'),namespace)
        for paper in ['58mm','80mm','A4']:
            for payment in [True,False]:
                with self.subTest(paper=paper,payment=payment):
                    t={**self.template,'paper':paper};s=copy.deepcopy(self.snapshot)
                    if not payment:s.pop('payment_rows')
                    self.assertEqual(outputs.pdf_bytes(t,s),namespace['pdf_bytes'](t,s))
    def test_new_contract_does_not_change_legacy_default_fingerprint(self):
        body={'company_id':str(uuid4()),'request_id':str(uuid4()),'blocks':[{'kind':'text','text':'Original'}]}
        legacy=TemplateInput(**body).model_dump(mode='json');self.assertNotIn('style',legacy);self.assertNotIn('contract_version',legacy);self.assertEqual(legacy['paper'],'80mm')
        with self.assertRaises(ValidationError):TemplateInput(**body,style={})
        with self.assertRaises(ValidationError):DesignInput(**body)
    def test_bounds_strict_types_and_arbitrary_CSS_font_URL_rejected(self):
        for invalid in [{'font_size_pt':7},{'font_size_pt':15},{'font_size_pt':True},{'line_height_percent':99},{'line_height_percent':181},{'margin_mm':1},{'margin_mm':7},{'alignment':'justify'},{'font':'https://bad.invalid/font'},{'css':'body{}'}]:
            with self.subTest(invalid=invalid),self.assertRaises(ValidationError):DocumentStyle(**invalid)
    def test_frozen_font_and_deterministic_HTML_PDF_controls(self):
        t=self.designed(font_size_pt=14,line_height_percent=180,margin_mm=6,alignment='right');s=copy.deepcopy(self.snapshot);before=copy.deepcopy(t)
        html=render_design(t,s);pdf,engine=outputs.pdf_bytes(t,s)
        self.assertEqual(t,before);self.assertEqual(s,self.snapshot);self.assertEqual(render_design(t,s),html);self.assertEqual(outputs.pdf_bytes(t,s),(pdf,engine));self.assertTrue(pdf.startswith(b'%PDF-'));self.assertIn(';design-v1;',engine)
        for text in ['font-src data:','font-size:14pt','line-height:1.8','max-width:68mm','text-align:right','@font-face','Café Ω','Cash change','2.00']:self.assertIn(text,html)
        self.assertNotIn('https://',html);self.assertNotEqual(pdf,outputs.pdf_bytes(self.designed(),s)[0]);self.assertNotEqual(html,render(self.template,s))
    def test_escaped_blocks_and_stored_originals_are_not_mutated(self):
        t=self.designed();t['blocks'][0]['text']='<script>bad</script>';old=render(self.template,self.snapshot);h=render_design(t,self.snapshot);self.assertIn('&lt;script&gt;bad&lt;/script&gt;',h);self.assertNotIn('<script>',h);self.assertEqual(render(self.template,self.snapshot),old)
    def test_frozen_digest_tamper_and_missing_font_fail_closed(self):
        t=self.designed();self.assertEqual(t['style']['font_sha256'],FONT_SHA256);t['style']['font_sha256']='0'*64
        with self.assertRaises(HTTPException) as e:render_design(t,self.snapshot)
        self.assertEqual(e.exception.status_code,409)
        with patch('app.workflows.design.Path.read_bytes',return_value=b'tampered'),self.assertRaises(HTTPException) as e:style_snapshot(DocumentStyle())
        self.assertEqual(e.exception.status_code,503)
    def test_unsupported_shaping_and_missing_glyphs_fail_for_both_previews(self):
        for value in ['مرحبا','漢字','x\u202ey','q\u0301']:
            for renderer in [render_design,outputs.pdf_bytes]:
                with self.subTest(value=value,renderer=renderer.__name__),self.assertRaises(HTTPException) as e:renderer(self.designed(),{**self.snapshot,'identity':value})
                self.assertEqual(e.exception.status_code,422)
    def test_resource_page_and_output_bounds(self):
        t=self.designed();s={**self.snapshot,'identity':'x'*600001}
        for fn in [render_design,outputs.pdf_bytes]:
            with self.assertRaises(HTTPException) as e:fn(t,s)
            self.assertEqual(e.exception.status_code,413)
        many={**self.snapshot,'rows':[{'name':'Position '*150,'quantity':'1','amount':'1.00'} for _ in range(200)]}
        with patch.object(outputs,'MAX_PAGES',1),self.assertRaises(HTTPException) as e:outputs.pdf_bytes(t,many)
        self.assertEqual(e.exception.status_code,413)
        with patch.object(outputs,'MAX_BYTES',10),self.assertRaises(HTTPException) as e:outputs.pdf_bytes(t,self.snapshot)
        self.assertEqual(e.exception.status_code,413)

    def test_logo_must_fit_selected_margins_and_missing_font_is_unavailable(self):
        t=self.designed(margin_mm=6);t['blocks'].append({'kind':'logo','width_mm':72,'media_id':'synthetic'})
        for fn in [render_design,outputs.pdf_bytes]:
            with self.assertRaises(HTTPException) as e:fn(t,self.snapshot)
            self.assertEqual(e.exception.status_code,422)
        with patch('app.workflows.design.Path.read_bytes',side_effect=FileNotFoundError()),self.assertRaises(HTTPException) as e:style_snapshot(DocumentStyle())
        self.assertEqual(e.exception.status_code,503)
