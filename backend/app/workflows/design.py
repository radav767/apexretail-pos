"""Bounded, locally packaged typography for new immutable template snapshots."""
import base64,hashlib,unicodedata
from pathlib import Path
from fastapi import HTTPException
from .design_schema import DocumentStyle
FONT_SHA256='690243adfefe0ce154b547db6205794bd30ac4277275179517a90994f4980648'
LAYOUT_VERSION=3

def font_bytes():
    try:raw=(Path(__file__).parent/'fonts/DejaVuSans.ttf').read_bytes()
    except OSError as exc:raise HTTPException(503,'Pinned document font unavailable; preserve existing output and review') from exc
    if hashlib.sha256(raw).hexdigest()!=FONT_SHA256:raise HTTPException(503,'Pinned document font differs; preserve existing output and review')
    return raw

def style_snapshot(style):
    font_bytes()
    return {'contract_version':'bounded-document-design-v1',**style.model_dump(),'font_sha256':FONT_SHA256}

def validated_style(template):
    style=template.get('style',{})
    if style.get('contract_version')!='bounded-document-design-v1' or style.get('font_sha256')!=FONT_SHA256:raise HTTPException(409,'Frozen document style identity differs')
    try:result=DocumentStyle.model_validate({k:v for k,v in style.items() if k not in {'contract_version','font_sha256'}})
    except ValueError as exc:raise HTTPException(409,'Frozen document style requires review') from exc
    maximum={'58mm':58,'80mm':80,'A4':210}[template['paper']]-2*result.margin_mm
    if any(block['width_mm']>maximum for block in template['blocks'] if block['kind']=='logo'):raise HTTPException(422,'Logo width exceeds selected document margins')
    return result

def validate_source(template,snapshot):
    from .documents import canonical
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if len(canonical(snapshot))+len(canonical(template))>600000:raise HTTPException(413,'Document input exceeds bounded layout size')
    font_bytes();name='Phase11DejaVuV2'
    if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(Path(__file__).parent/'fonts/DejaVuSans.ttf')))
    mapping=pdfmetrics.getFont(name).face.charToGlyph
    strings=[str(snapshot[k]) for k in ('title','identity','notice','source_id')]
    strings += [str(v) for row in snapshot['rows'] for v in row.values() if v is not None]
    strings += [str(k)+str(v) for k,v in snapshot.get('totals',{}).items()]
    strings += [str(k)+str(v) for k,v in snapshot.get('payment_rows',[])]
    strings += [block.get('text','') for block in template['blocks']]
    if any(ord(c) not in mapping or unicodedata.bidirectional(c) in {'R','AL','AN','RLE','RLO','LRE','LRO','PDF','RLI','LRI','FSI','PDI'} or unicodedata.category(c).startswith('M') for value in strings for c in unicodedata.normalize('NFC',value) if c not in '\n\r\t'):raise HTTPException(422,'Document font or shaping does not cover source text; retain original evidence and review')

def render_design(template,snapshot):
    from .layout import render_layout
    style=validated_style(template);validate_source(template,snapshot)
    rendered=render_layout(template,snapshot)
    rendered=rendered.replace("img-src data:; style-src", "img-src data:; font-src data:; style-src",1)
    css='@font-face{font-family:Phase11Document;src:url(data:font/ttf;base64,'+base64.b64encode(font_bytes()).decode('ascii')+') format("truetype")}body{font-family:Phase11Document;font-size:'+str(style.font_size_pt)+'pt;line-height:'+str(style.line_height_percent/100)+';max-width:'+str({'58mm':58,'80mm':80,'A4':210}[template['paper']]-2*style.margin_mm)+'mm;margin:0 auto;padding:0;text-align:'+style.alignment+'}td,th{text-align:'+style.alignment+'}h1,h2{font-size:1em}@page{margin:'+str(style.margin_mm)+'mm}'
    rendered=rendered.replace('</style>',css+'</style>',1)
    if len(rendered.encode('utf8'))>2_000_000:raise HTTPException(413,'Document exceeds safe rendering size')
    return rendered
