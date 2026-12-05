from uuid import UUID
from typing import Literal
from fastapi import APIRouter,Depends,Query,HTTPException,Response
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from .schema import Create,Transition,Enable
from .service import DispatchService
from app.workflows.documents import canonical
def confirmed(value):return Response(content=canonical(value),media_type='application/json',headers={'Cache-Control':'no-store'})
router=APIRouter(prefix='/dispatch',tags=['Optional delivery fulfillment'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return DispatchService(db,actor)
@router.get('/{company}/availability')
async def availability(company:UUID,svc=Depends(service)):return await svc.availability(company)
@router.get('/{company}/policy')
async def policy(company:UUID,svc=Depends(service)):return await svc.policy(company)
@router.put('/{company}/policy')
async def configure(company:UUID,data:Enable,svc=Depends(service)):
    if data.company_id!=company:raise HTTPException(422,'Dispatch company differs')
    return confirmed(await svc.configure(data))
@router.get('/{company}/source/{kind}/{id}')
async def inspect(company:UUID,kind:Literal['sale','transfer'],id:UUID,branch_id:UUID,svc=Depends(service)):return await svc.inspect_source(company,branch_id,kind,id)
@router.get('/{company}')
async def records(company:UUID,branch_id:UUID,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),state:str|None=None,svc=Depends(service)):return await svc.records(company,branch_id,limit,offset,state)
@router.post('')
async def create(data:Create,svc=Depends(service)):return confirmed(await svc.create(data))
@router.get('/{company}/{id}')
async def record(company:UUID,id:UUID,svc=Depends(service)):return await svc.get(company,id)
@router.get('/{company}/{id}/history')
async def history(company:UUID,id:UUID,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),svc=Depends(service)):return await svc.history(company,id,limit,offset)
@router.post('/{id}/transition')
async def transition(id:UUID,data:Transition,svc=Depends(service)):return confirmed(await svc.transition(id,data))
