"""L02 explicit tenant-media derivative; never reads the platform SYSTEM asset."""
import base64,binascii,hashlib,io,warnings
from typing import Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select,func
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord
from .schema import Command
from .core import atomic
from .media import MediaService
from .documents import canonical
MAX_BYTES=256*1024
MAX_WIDTH=600
MAX_HEIGHT=300
ARCHIVE_LIMIT=64
CONTRACT='private-logo-monochrome-v1'
class MonochromeInput(Command):
    contract_version:Literal['private-logo-monochrome-v1']
    source_media_id:UUID
    branch_id:UUID|None

def monochrome(payload):
    """Fixed white-alpha/luma128/bilevel transform of a verified private PNG."""
    from PIL import Image,UnidentifiedImageError,__version__
    encoded=payload.get('data_base64')
    if payload.get('content_type')!='image/png' or type(payload.get('validation_version')) is not int or payload.get('validation_version')!=1 or payload.get('monochrome_version'):raise HTTPException(409,'Choose an original validated tenant logo, not a derivative or platform asset')
    if not isinstance(encoded,str) or len(encoded)>4*((MAX_BYTES+2)//3):raise HTTPException(413,'Original normalized logo exceeds derivative byte bound')
    width,height=payload.get('width'),payload.get('height')
    if type(width) is not int or type(height) is not int or not 1<=width<=MAX_WIDTH or not 1<=height<=MAX_HEIGHT:raise HTTPException(413,'Original normalized logo exceeds600 by300pixels')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise HTTPException(409,'Original logo encoding requires review') from None
    if not raw or len(raw)>MAX_BYTES:raise HTTPException(413,'Original normalized logo exceeds256KiB')
    if hashlib.sha256(raw).hexdigest()!=payload.get('sha256') or len(raw)!=payload.get('size_bytes'):raise HTTPException(409,'Original logo digest/size requires review')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw),formats=['PNG']) as image:
                if image.size!=(width,height) or getattr(image,'n_frames',1)!=1:raise HTTPException(415,'Original logo must match single-frame normalized dimensions')
                image.verify()
            with Image.open(io.BytesIO(raw),formats=['PNG']) as image:
                image.load();opaque=Image.alpha_composite(Image.new('RGBA',image.size,(255,255,255,255)),image.convert('RGBA'));result=opaque.convert('L').point(lambda value:255 if value>=128 else 0,mode='1');out=io.BytesIO();result.save(out,format='PNG',compress_level=9);png=out.getvalue()
    except HTTPException:raise
    except (UnidentifiedImageError,OSError,ValueError,SyntaxError,Image.DecompressionBombError,Image.DecompressionBombWarning):raise HTTPException(415,'Original logo must remain a complete validated PNG') from None
    if not png or len(png)>MAX_BYTES:raise HTTPException(413,'Monochrome PNG exceeds256KiB')
    return {'content_type':'image/png','data_base64':base64.b64encode(png).decode('ascii'),'sha256':hashlib.sha256(png).hexdigest(),'size_bytes':len(png),'width':width,'height':height,'validation_version':1,'monochrome_version':CONTRACT,'monochrome_engine':'Pillow-'+__version__+';white-alpha;luma128;no-dither;1bit','source_sha256':payload['sha256']}

class MonochromeService(MediaService):
    async def authority(self,company,source_id,expected_branch=None,check_branch=False):
        await self.current_context(company);self.authorize(company,'business_settings_manage',owner=True)
        source=await self.record(company,source_id,'document_media')
        if check_branch and source.branch_id!=expected_branch:raise HTTPException(409,'Original logo branch differs from reviewed source scope')
        proof=await self.current_context(company,source.branch_id);self.authorize(company,'business_settings_manage',owner=True)
        return source,proof
    async def source(self,company,source_id):
        source,proof=await self.authority(company,source_id)
        from .retention import policy
        retained=await policy(self.db,company,source.id);p=source.payload
        return {'id':str(source.id),'company_id':str(company),'branch_id':str(source.branch_id) if source.branch_id else None,'sha256':p.get('sha256'),'width':p.get('width'),'height':p.get('height'),'size_bytes':p.get('size_bytes'),'eligible_original':p.get('content_type')=='image/png' and type(p.get('validation_version')) is int and p.get('validation_version')==1 and not p.get('monochrome_version'),'archived':bool(retained and retained.state=='archived')}
    @atomic
    async def derive(self,data):
        source,initial=await self.authority(data.company_id,data.source_media_id,data.branch_id,True)
        old,proof=await self.begin(data,'media_monochrome',source.branch_id)
        source,current=await self.authority(data.company_id,data.source_media_id,data.branch_id,True)
        if old:return old
        if current!=proof:raise HTTPException(409,'Original logo derivative actor/register changed')
        from .retention import quota_lock,ensure_active
        await quota_lock(self.db,data.company_id)
        source,current=await self.authority(data.company_id,data.source_media_id,data.branch_id,True)
        if current!=proof:raise HTTPException(409,'Original logo derivative actor/register changed')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(self.db,data.company_id)
        payload=await self.asset(data.company_id,source.id,source.branch_id)
        if payload.get('monochrome_version'):raise HTTPException(409,'Choose the original validated logo; recursive derivatives are unavailable')
        existing=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='document_media',WorkflowRecord.payload['source_media_id'].as_string()==str(source.id),WorkflowRecord.payload['monochrome_version'].as_string()==CONTRACT).limit(1))).scalar_one_or_none()
        if existing:
            await ensure_active(self.db,data.company_id,existing.id)
            return await self.finish(data,'media_monochrome',existing,proof)
        count=(await self.db.execute(select(func.count()).select_from(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.kind=='document_media'))).scalar_one()
        if count>=ARCHIVE_LIMIT:raise HTTPException(409,'Tenant logo archive reached64assets; derivatives cannot bypass retained-media quota')
        derived={**monochrome(payload),'source_media_id':str(source.id)}
        source,current=await self.authority(data.company_id,data.source_media_id,data.branch_id,True)
        if current!=proof:raise HTTPException(409,'Original logo derivative actor/register changed')
        await require_new_write(self.db,data.company_id)
        row=WorkflowRecord(id=uuid4(),company_id=data.company_id,branch_id=source.branch_id,kind='document_media',state='validated',payload=derived);self.db.add(row)
        return await self.finish(data,'media_monochrome',row,proof)

router=APIRouter(prefix='/inventory/workflows/media-monochrome',tags=['Private tenant monochrome logo'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return MonochromeService(db,actor)
@router.post('')
async def derive(data:MonochromeInput,svc=Depends(service)):return Response(canonical(await svc.derive(data)),media_type='application/json',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

@router.get('/source/{company_id}/{source_id}')
async def source(company_id:UUID,source_id:UUID,svc=Depends(service)):return Response(canonical(await svc.source(company_id,source_id)),media_type='application/json',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
