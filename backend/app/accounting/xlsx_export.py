"""Lossless, formula-free OOXML view of the existing single-statement export.

Money/rates are explicitly text, preserving Decimal precision. This is neither
an accounting adapter nor an external posting/settlement confirmation.
"""
import csv
import hashlib
import io
import json
import re
from xml.etree.ElementTree import Element,SubElement,tostring
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED,BadZipFile
from fastapi import APIRouter,Depends,HTTPException,Response
from datetime import datetime
from uuid import UUID
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.accounting.exports import export_bundle,MAX_BYTES,PAGE_SIZE
from app.workflows.core import WorkflowService

SHEET_NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL_NS='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE_NS='http://schemas.openxmlformats.org/package/2006/relationships'
CONTENT_NS='http://schemas.openxmlformats.org/package/2006/content-types'
MAX_XML_BYTES=48*1024*1024
MAX_CELL_UTF16=32767
MAX_PARTS=110
ESCAPE_PATTERN=re.compile(r'_x[0-9a-fA-F]{4}_')
FILE_PATTERN=re.compile(r'(?:events|receipts)-[0-9]{4}\.csv|(?:flow-totals|receipt-totals)\.csv|snapshot\.json')


def xml_string(value):
    value=str(value)
    if len(value.encode('utf-16-le'))//2>MAX_CELL_UTF16:
        raise HTTPException(422,'A historical text cell exceeds XLSX limits; use the original JSON export')
    value=ESCAPE_PATTERN.sub(lambda match:'_x005F_'+match.group()[1:],value)
    return ''.join(f'_x{ord(ch):04X}_' if ord(ch)<32 and ch not in '\t\n\r' or ord(ch) in {0xFFFE,0xFFFF} else ch for ch in value)


def xml_bytes(element):return b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'+tostring(element,encoding='utf-8')


def column(index):
    name=''
    while index:
        index,remainder=divmod(index-1,26);name=chr(65+remainder)+name
    return name


def worksheet(rows):
    root=Element('worksheet',xmlns=SHEET_NS);data=SubElement(root,'sheetData')
    count=0
    for count,values in enumerate(rows,1):
        if count>10001 or len(values)>100:raise HTTPException(422,'XLSX worksheet resource bound exceeded')
        row=SubElement(data,'row',r=str(count))
        for n,value in enumerate(values,1):
            # All values, including finite money/rates, are explicit text. Excel
            # cannot run a formula or round a >15-significant-digit amount.
            cell=SubElement(row,'c',r=column(n)+str(count),t='inlineStr')
            inline=SubElement(cell,'is');text=SubElement(inline,'t',{'xml:space':'preserve'});text.text=xml_string('' if value is None else value)
    return xml_bytes(root)


def from_bundle(content):
    """Deterministic workbook from one verified, already-authorized v1 bundle."""
    if len(content)>MAX_BYTES:raise HTTPException(422,'Reconciliation bundle exceeds XLSX input limit')
    try:
        with ZipFile(io.BytesIO(content)) as source:
            infos=source.infolist();names=[item.filename for item in infos]
            if len(names)>MAX_PARTS or len(set(names))!=len(names) or sum(item.file_size for item in infos)>MAX_BYTES:
                raise HTTPException(422,'Reconciliation bundle resource bound exceeded')
            if 'manifest.json' not in names or any(name!='manifest.json' and not FILE_PATTERN.fullmatch(name) for name in names):
                raise HTTPException(409,'Unsupported reconciliation source parts')
            manifest=json.loads(source.read('manifest.json'));files=manifest['files']
            if manifest['contract_version']!='reconciliation-export-v1' or manifest['page_size']!=PAGE_SIZE or set(files)!=(set(names)-{'manifest.json'}):
                raise HTTPException(409,'Reconciliation source manifest differs')
            raw={name:source.read(name) for name in files}
            if any(not isinstance(meta,dict) or len(raw[name])!=meta['bytes'] or hashlib.sha256(raw[name]).hexdigest()!=meta['sha256'] for name,meta in files.items()):
                raise HTTPException(409,'Reconciliation source digest differs')
            snapshot=json.loads(raw['snapshot.json'])
            if snapshot['contract_version']!='reconciliation-export-v1' or snapshot['read_consistency']!='single_statement' or snapshot['posting_enabled'] is not False or snapshot['provider_confirmed'] is not False:
                raise HTTPException(409,'Unsupported reconciliation snapshot contract')
            for kind in ['event','receipt']:
                count=snapshot[kind+'_count'];plural=kind+'s'
                if isinstance(count,bool) or not isinstance(count,int) or not 0<=count<=10000 or count!=manifest[kind+'_count'] or count!=len(snapshot[plural]):
                    raise HTTPException(409,'Reconciliation source row counts differ')
                expected={f'{plural}-{page:04d}.csv' for page in range(1,max(1,(count+PAGE_SIZE-1)//PAGE_SIZE)+1)}
                if {name for name in raw if name.startswith(plural+'-')}!=expected:raise HTTPException(409,'Reconciliation source pages differ')
    except (BadZipFile,KeyError,ValueError,TypeError,UnicodeError) as error:
        raise HTTPException(409,'Invalid reconciliation source bundle') from None
    sheets=[('Read me',[
        ['Contract','reconciliation-xlsx-v1'],['Source contract','reconciliation-export-v1'],
        ['Measure policy','Billed revenue/tax, payments, collections, debt deltas, refunds, cash change and FX residuals are separate. Never sum currencies.'],
        ['Cell policy','Every value is literal text, including money/rates/counts; exact decimal strings remain lossless. No spreadsheet formulas or recalculation.'],
        ['Unknown policy','Empty presentation cells remain unknown; the source JSON retains null versus empty text and stored provenance.'],
        ['Source JSON SHA256',hashlib.sha256(raw['snapshot.json']).hexdigest()],
        ['Source preservation','Rejoin Source JSON chunk values in order; SHA256 is over exact UTF-8 bytes. Raw JSON is data, not a spreadsheet import instruction.'],
        ['Authority','Read-only scoped ledger snapshot; not live integration, posting, fiscal/provider confirmation or proof money moved.'],
        ['Time','UTC half-open report bounds; original payments, collections and refunds retain their own event dates.'],
        ['Authenticity','Unsigned source hashes detect changes relative to the manifest, not authenticity. Keep the original downloaded files.'],
    ])]
    for name in sorted(raw):
        if name.endswith('.csv'):
            rows=list(csv.reader(io.StringIO(raw[name].decode('utf-8'),newline='')))
            if len(rows)>PAGE_SIZE+1 and name.startswith(('events-','receipts-')):raise HTTPException(409,'Reconciliation page exceeds its declared size')
            sheets.append((name[:-4].replace('events-','Events ').replace('receipts-','Receipts ').replace('flow-totals','Flow totals').replace('receipt-totals','Receipt totals'),rows))
    text=raw['snapshot.json'].decode('utf-8')
    # At most 24k UTF-16 code units/chunk, even with astral Unicode. JSON retains
    # its original signed Decimal text and every field absent from CSV summaries.
    sheets.append(('Source JSON',[['chunk','exact_json_text'],*[[str(i//12000+1),text[i:i+12000]] for i in range(0,len(text),12000)]]))
    sheets.append(('Source manifest',[['part','source_bytes','sha256'],*[[name,str(meta['bytes']),meta['sha256']] for name,meta in sorted(files.items())]]))
    types=Element('Types',xmlns=CONTENT_NS)
    SubElement(types,'Default',Extension='rels',ContentType='application/vnd.openxmlformats-package.relationships+xml')
    SubElement(types,'Default',Extension='xml',ContentType='application/xml')
    SubElement(types,'Override',PartName='/xl/workbook.xml',ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml')
    workbook=Element('workbook',{'xmlns':SHEET_NS,'xmlns:r':REL_NS});sheet_list=SubElement(workbook,'sheets')
    relationships=Element('Relationships',xmlns=PACKAGE_NS)
    root_rels=Element('Relationships',xmlns=PACKAGE_NS);SubElement(root_rels,'Relationship',Id='rId1',Type=REL_NS+'/officeDocument',Target='xl/workbook.xml')
    parts={'_rels/.rels':xml_bytes(root_rels)}
    for index,(name,rows) in enumerate(sheets,1):
        path=f'xl/worksheets/sheet{index}.xml';parts[path]=worksheet(rows)
        SubElement(sheet_list,'sheet',name=name,sheetId=str(index),**{'r:id':f'rId{index}'})
        SubElement(relationships,'Relationship',Id=f'rId{index}',Type=REL_NS+'/worksheet',Target=f'worksheets/sheet{index}.xml')
        SubElement(types,'Override',PartName='/'+path,ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml')
        if sum(map(len,parts.values()))>MAX_XML_BYTES:raise HTTPException(422,'XLSX exceeds its byte resource bound; narrow the interval')
    parts['xl/workbook.xml']=xml_bytes(workbook);parts['xl/_rels/workbook.xml.rels']=xml_bytes(relationships);parts['[Content_Types].xml']=xml_bytes(types)
    result=io.BytesIO()
    with ZipFile(result,'w') as archive:
        for name,data in sorted(parts.items()):
            info=ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=ZIP_DEFLATED;archive.writestr(info,data)
    return result.getvalue()


async def export_workbook(db,actor,company,start,end,branch=None,shift=None):
    original=await export_bundle(db,actor,company,start,end,branch,shift)
    content=from_bundle(original.body)
    with ZipFile(io.BytesIO(original.body)) as archive:
        original_scope=json.loads(archive.read('snapshot.json'))['scope']
    resolved_branch=UUID(original_scope['branch']) if original_scope.get('branch') else None
    await WorkflowService(db,actor).current_context(company,resolved_branch)
    return Response(content,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={
        'Content-Disposition':'attachment; filename="reconciliation-v1.xlsx"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Content-SHA256':hashlib.sha256(content).hexdigest()})

router=APIRouter(prefix='/reports',tags=['Read-only reconciliation XLSX'])
@router.get('/reconciliation/{company_id}/export.xlsx')
async def download(company_id:UUID,start:datetime,end:datetime,branch_id:UUID|None=None,shift_id:UUID|None=None,db=Depends(get_db),actor=Depends(get_auth_actor)):
    return await export_workbook(db,actor,company_id,start,end,branch_id,shift_id)
