"""D07–D10: scoped selling presentation, separate from legacy preference contracts."""
from typing import Literal
from uuid import UUID,uuid5,NAMESPACE_URL
from pydantic import BaseModel,ConfigDict,Field,model_validator
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select,text
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import WorkflowRecord
from app.printing.service import permit
from app.workflows.core import WorkflowService,atomic
from .preferences import dimensions

CONTRACT='pos-selling-preferences-v1'
KIND='pos_selling_prefs'
MENU=('sales','business','activity','recovery','stock','device')
class SellingValues(BaseModel):
    model_config=ConfigDict(extra='forbid')
    color_scheme:Literal['light','dark','system']|None=None
    product_view:Literal['grid','list']|None=None
    density:Literal['comfortable','compact']|None=None
    checkout_layout:Literal['side_by_side','stacked']|None=None
    terminal_mode:Literal['standard','touch']|None=None
    button_style:Literal['labels','icons_and_labels']|None=None
    customer_display:Literal['off','cart']|None=None
    menu_order:list[Literal['sales','business','activity','recovery','stock','device']]|None=Field(default=None,min_length=6,max_length=6)
    @model_validator(mode='after')
    def exact_menu(self):
        if self.menu_order is not None and set(self.menu_order)!=set(MENU):raise ValueError('Reorder all existing daily actions exactly once; none may be hidden')
        return self
class SaveSelling(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['pos-selling-preferences-v1']
    company_id:UUID
    request_id:UUID
    scope:Literal['company','branch','device']
    branch_id:UUID|None=None
    device_id:UUID|None=None
    version:int=Field(ge=0,le=2147483646)
    preferences:SellingValues

def key(company,branch=None,device=None,revision=None):
    return uuid5(NAMESPACE_URL,f'apexretail:pos-selling-preferences:v1:{company}:{branch}:{device}:{revision}')
DEFAULTS={'color_scheme':'light','product_view':'grid','density':'comfortable','checkout_layout':'side_by_side','terminal_mode':'standard','button_style':'icons_and_labels','customer_display':'off','menu_order':list(MENU)}

class SellingPreferencesService(WorkflowService):
    def manager(self,company):
        self.authorize(company,owner=True);permit(self.actor,'business_settings_manage')
    async def effective(self,company,branch=None,device=None):
        await self.current_context(company)
        branch,revision=await dimensions(self,company,branch,device)
        ids=[('company',key(company))]
        if branch:ids.append(('branch',key(company,branch)))
        if device:ids.append(('device',key(company,branch,device,revision)))
        records={r.id:r for r in (await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==company,WorkflowRecord.kind==KIND,WorkflowRecord.id.in_([value for _,value in ids])))).scalars()}
        values={**DEFAULTS,'menu_order':list(MENU)};sources={name:'default' for name in DEFAULTS};scopes=[]
        for level,id in ids:
            row=records.get(id);preferences=row.payload['preferences'] if row else {}
            # Fail closed on malformed/newer saved values, rather than using them as authority.
            clean=SellingValues.model_validate(preferences).model_dump(exclude_none=True)
            values.update(clean);sources.update({name:level for name in clean})
            scopes.append({'scope':level,'version':row.version if row else 0,'preferences':clean})
        return {'contract_version':CONTRACT,'company_id':str(company),'branch_id':str(branch) if branch else None,'device_id':str(device) if device else None,'assignment_revision':revision,'effective':values,'sources':sources,'scopes':scopes}
    @atomic
    async def save(self,data):
        self.manager(data.company_id)
        if data.scope=='company':
            if data.branch_id or data.device_id:raise HTTPException(422,'Company preference has no branch/device')
        elif not data.branch_id or data.scope=='branch' and data.device_id or data.scope=='device' and not data.device_id:raise HTTPException(422,'Select the exact branch/device scope')
        branch,revision=await dimensions(self,data.company_id,data.branch_id,data.device_id)
        if data.scope=='company':branch=None
        id=key(data.company_id,branch,data.device_id,revision)
        old,proof=await self.begin(data,KIND,branch,id)
        self.manager(data.company_id)
        if old:return old
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-pos-preferences:'+str(id)})
        row=(await self.db.execute(select(WorkflowRecord).where(WorkflowRecord.company_id==data.company_id,WorkflowRecord.id==id).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if (row.version if row else 0)!=data.version:raise HTTPException(409,'POS preferences changed; review the retained original request before replacement')
        branch_now,revision_now=await dimensions(self,data.company_id,data.branch_id,data.device_id)
        fresh=await self.current_context(data.company_id,branch)
        self.manager(data.company_id)
        if fresh!=proof or revision_now!=revision:raise HTTPException(403,'Original preference actor/register assignment changed while waiting')
        from app.subscriptions.write_policy import require_new_write
        await require_new_write(self.db,data.company_id)
        preferences=data.preferences.model_dump(exclude_none=True)
        payload={'contract_version':CONTRACT,'scope':data.scope,'device_id':str(data.device_id) if data.device_id else None,'assignment_revision':revision,'preferences':preferences}
        if row:row.payload=payload;row.version+=1
        else:row=WorkflowRecord(id=id,company_id=data.company_id,branch_id=branch,kind=KIND,state='active',version=1,payload=payload);self.db.add(row)
        return await self.finish(data,KIND,row,proof)

router=APIRouter(prefix='/settings/pos-preferences',tags=['Scoped daily POS presentation'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return SellingPreferencesService(db,actor)
@router.get('/{company_id}')
async def read(company_id:UUID,branch_id:UUID|None=None,device_id:UUID|None=None,svc=Depends(service)):return await svc.effective(company_id,branch_id,device_id)
@router.put('/{company_id}')
async def save(company_id:UUID,data:SaveSelling,svc=Depends(service)):
    if company_id!=data.company_id:raise HTTPException(422,'Preference tenant differs')
    from app.workflows.documents import canonical
    return Response(content=canonical(await svc.save(data)),media_type='application/json',headers={'Cache-Control':'no-store'})
