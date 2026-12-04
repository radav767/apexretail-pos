"""Dedicated generic-recovery authority, including a refresh after request-lock waits."""
from fastapi import HTTPException

async def authority(service,data,original):
    if data.original_kind=='dispatch_policy':
        await service.current_context(data.company_id)
        service.authorize(data.company_id,'business_settings_manage',owner=True)
        return
    service.authorize(data.company_id,'dispatch_manage')
    if data.original_kind=='dispatch_create':branch=original.branch_id
    else:
        if data.original_kind!='dispatch_'+original.action:raise HTTPException(422,'Original dispatch action differs')
        if not data.record_id:raise HTTPException(422,'Original dispatch record is required for transition recovery')
        row=await service.record(data.company_id,data.record_id,'dispatch');branch=row.branch_id
    await service.current_context(data.company_id,branch)
    service.authorize(data.company_id,'dispatch_manage')
