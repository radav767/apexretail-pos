"""Changed E08 format only; original financial snapshot/SQL is reused unchanged."""
import csv,hashlib,io,json,re,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import AsyncMock,patch
from uuid import uuid4
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from xml.etree import ElementTree as ET
from fastapi import HTTPException,Response
from app.accounting.exports import package
from app.accounting.xlsx_export import from_bundle,xml_string,worksheet,export_workbook,SHEET_NS


def snapshot(events=1):
    event={'event_id':'=WEBSERVICE("https://example.invalid")','kind':'paid_refund','source_id':str(uuid4()),'branch_id':str(uuid4()),'shift_id':None,'occurred_at':'2004-03-01T00:00:00+00:00','receipt_number':' \t@SUM(A1)','base_code':'USD','method':'cash','currency_code':'FX','applied_base':'-9999999999.99','debt_delta':None,'original_net':'-12345678901234.5678','tender':None,'change':None,'rate':'9999999999.9999999999','converted_net':'-1.01','converted_tender':None,'converted_change':None,'allocation_variance':'-.01','tender_change_variance':'0','drawer_valuation':'-9999999999.98','unknown_provenance':True,'original_units_known':False}
    receipt={'source_id':str(uuid4()),'original_sale_id':str(uuid4()),'kind':'refund','branch_id':event['branch_id'],'shift_id':None,'occurred_at':event['occurred_at'],'receipt_number':'_x0041_ =cmd\x00😀','base_code':'USD','subtotal':'-12345678901234.5678','tax':'-.01','billed':'-9999999999.99','discount':None}
    return {'contract_version':'reconciliation-export-v1','generated_at':'2004-03-02T00:00:00+00:00','scope':{'branch':event['branch_id'],'company':str(uuid4())},'read_consistency':'single_statement','posting_enabled':False,'provider_confirmed':False,'event_count':events,'receipt_count':1,'events':[dict(event,event_id=event['event_id']+str(i)) for i in range(events)],'receipts':[receipt],'totals':[],'cash_original_units':[]}


def sheets(content):
    archive=ZipFile(io.BytesIO(content));workbook=ET.fromstring(archive.read('xl/workbook.xml'))
    result={}
    for n,sheet in enumerate(workbook.find('{'+SHEET_NS+'}sheets'),1):
        root=ET.fromstring(archive.read(f'xl/worksheets/sheet{n}.xml'))
        rows=[[re.sub(r'_x([0-9a-fA-F]{4})_',lambda m:chr(int(m[1],16)),cell.find('{'+SHEET_NS+'}is/{'+SHEET_NS+'}t').text or '') for cell in row] for row in root.find('{'+SHEET_NS+'}sheetData')]
        result[sheet.attrib['name']]=rows
    return archive,result


class XlsxEncodingTests(unittest.TestCase):
    def test_true_workbook_pages_formula_free_literal_precision_and_lossless_source(self):
        original=snapshot(201);bundle=package(original);content=from_bundle(bundle);self.assertEqual(content,from_bundle(bundle));archive,data=sheets(content)
        self.assertIn('[Content_Types].xml',archive.namelist());self.assertIn('Events 0002',data);self.assertEqual(len(data['Events 0001']),201);self.assertEqual(len(data['Events 0002']),2)
        json_bytes=''.join(row[1] for row in data['Source JSON'][1:]).encode('utf-8');self.assertEqual(json.loads(json_bytes),original)
        source=ZipFile(io.BytesIO(bundle));self.assertEqual(json_bytes,source.read('snapshot.json'))
        self.assertEqual(dict(data['Read me'])['Source JSON SHA256'],hashlib.sha256(json_bytes).hexdigest())
        header=data['Events 0001'][0];row=dict(zip(header,data['Events 0001'][1]));self.assertEqual(row['applied_base'],'-9999999999.99');self.assertEqual(row['original_net'],'-12345678901234.5678');self.assertEqual(row['rate'],'9999999999.9999999999');self.assertEqual(row['debt_delta'],'');self.assertTrue(row['event_id'].startswith("'="));self.assertTrue(row['receipt_number'].startswith("'"))
        for name in archive.namelist():
            self.assertFalse(any(part in name.lower() for part in ['vba','external','calcchain']))
            root=ET.fromstring(archive.read(name))
            self.assertFalse(any(e.tag.split('}')[-1] in ['f','hyperlink','externalLink'] for e in root.iter()))
            for e in root.iter():
                if e.tag.split('}')[-1]=='c':self.assertEqual(e.attrib['t'],'inlineStr')
        self.assertTrue(any('_x005F_x0041_' in archive.read(n).decode() and '_x0000_' in archive.read(n).decode() for n in archive.namelist() if 'worksheets' in n))

    def test_cell_unicode_and_xml_resource_limits_fail_without_silent_truncation(self):
        self.assertEqual(xml_string(' _x003D_\x00\uffff😀'),' _x005F_x003D__x0000__xFFFF_😀')
        self.assertEqual(xml_string('a'*32767),'a'*32767)
        for value in ['a'*32768,'😀'*16384]:
            with self.assertRaises(HTTPException) as error:xml_string(value)
            self.assertEqual(error.exception.status_code,422)
        with self.assertRaises(HTTPException):worksheet([['a']]*10002)

    def test_rejects_changed_parts_duplicate_members_bad_scope_contract_or_mismatched_rows(self):
        original=package(snapshot());z=ZipFile(io.BytesIO(original));raw={n:z.read(n) for n in z.namelist()}
        for change in ['digest','extra','contract','counts','pages']:
            parts=dict(raw)
            if change=='digest':parts['snapshot.json']+=b' '
            elif change=='extra':parts['../escape.xml']=b'x'
            elif change=='pages':parts['events-0999.csv']=parts.pop('events-0001.csv')
            else:
                value=json.loads(parts['snapshot.json'])
                if change=='contract':value['posting_enabled']=True
                else:value['event_count']=2
                parts['snapshot.json']=json.dumps(value).encode();manifest=json.loads(parts['manifest.json']);manifest['files']['snapshot.json']={'sha256':hashlib.sha256(parts['snapshot.json']).hexdigest(),'bytes':len(parts['snapshot.json'])};parts['manifest.json']=json.dumps(manifest).encode()
            out=io.BytesIO()
            with ZipFile(out,'w',ZIP_DEFLATED) as archive:
                for n,v in parts.items():archive.writestr(n,v)
            with self.assertRaises(HTTPException):from_bundle(out.getvalue())
        with self.assertRaises(HTTPException):from_bundle(b'not an OOXML source')


class XlsxContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_rechecks_current_authority_after_workbook_generation_and_no_store_hash(self):
        value=snapshot();company=uuid4();branch=uuid4();value['scope']['branch']=str(branch);bundle=package(value);start=datetime.now(timezone.utc);end=start+timedelta(days=1);db=object();actor=object();check=AsyncMock()
        with patch('app.accounting.xlsx_export.export_bundle',new=AsyncMock(return_value=Response(bundle))) as source,patch('app.accounting.xlsx_export.WorkflowService.current_context',new=check):
            response=await export_workbook(db,actor,company,start,end,branch)
            source.assert_awaited_once_with(db,actor,company,start,end,branch,None);check.assert_awaited_once_with(company,branch)
            self.assertEqual(response.headers['cache-control'],'no-store');self.assertEqual(response.headers['x-content-sha256'],hashlib.sha256(response.body).hexdigest());self.assertEqual(response.media_type,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        with patch('app.accounting.xlsx_export.export_bundle',new=AsyncMock(return_value=Response(bundle))),patch('app.accounting.xlsx_export.WorkflowService.current_context',new=AsyncMock()) as implicit:
            await export_workbook(db,actor,company,start,end)
            implicit.assert_awaited_once_with(company,branch) # resolved original scope, not nullable request filter
        with patch('app.accounting.xlsx_export.export_bundle',new=AsyncMock(return_value=Response(bundle))),patch('app.accounting.xlsx_export.WorkflowService.current_context',new=AsyncMock(side_effect=HTTPException(401,'revoked'))):
            with self.assertRaises(HTTPException) as error:await export_workbook(db,actor,company,start,end,branch)
            self.assertEqual(error.exception.status_code,401)
