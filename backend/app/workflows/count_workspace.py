"""Read-only count-specific scan/scope routing; original stock commands stay unchanged."""
from uuid import UUID
from fastapi import APIRouter,Depends,Query
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from .counts import CountService
router=APIRouter(prefix='/inventory/count-workspace',tags=['Durable count operator workspace'])
def service(db=Depends(get_db),actor=Depends(get_auth_actor)):return CountService(db,actor)
@router.get('/scan/{company_id}/{count_id}')
async def scan(company_id:UUID,count_id:UUID,code:str=Query(min_length=1,max_length=160),svc=Depends(service)):
    return await svc.scan_position(company_id,count_id,code)
@router.get('/catalog/{company_id}')
async def catalog(company_id:UUID,branch_id:UUID,category_id:UUID|None=None,search:str=Query(default='',max_length=160),page:int=Query(default=1,ge=1),page_size:int=Query(default=25,ge=1,le=100),svc=Depends(service)):
    return await svc.scope_products(company_id,branch_id,category_id,search,page,page_size)
