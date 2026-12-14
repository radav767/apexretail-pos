"""Canonical full wrapper custody and narrow native cancellation/adoption fence."""
import hashlib,json
from fastapi import HTTPException
from app.models.split_capture import SplitCaptureOrigin

def canonical(value):
    if hasattr(value,'model_dump'):value=value.model_dump(mode='json')
    result=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    if not 2<=len(result.encode())<=524288:raise HTTPException(422,'Capture evidence exceeds its bound')
    return result

def digest(text):return hashlib.sha256(text.encode()).hexdigest()

def original_matches(row,data,context):
    if row.company_id!=data.original_v2.company_id:raise HTTPException(409,'Original sale identity is already in use')
    if (row.actor_type,row.actor_id,row.branch_id,row.device_id,row.assignment_revision)!=(context['actor_type'],context['actor_id'],data.original_v2.branch_id,context['device_id'],context['assignment_revision']):raise HTTPException(403,'Original split capture belongs to another actor/register assignment')
    if row.wrapper_json!=canonical(data) or row.wrapper_sha256!=digest(row.wrapper_json):raise HTTPException(409,'Complete original capture wrapper differs; retain the original request')

async def native_new_command_fence(db,data,actor):
    """Root calls AFTER valid native committed replay and BEFORE any new write.

    Same sale mutex is already held by commands.begin. A committed native proof
    stays recoverable. A retained cancellation cannot be bypassed by another DTO
    generation or direct /v2/split. No caller flag or WorkflowCancellation reuse.
    """
    if data.client_sale_id is None:return
    old=await db.get(SplitCaptureOrigin,data.client_sale_id)
    if old is not None:raise HTTPException(409,'Original split capture is cancelled or requires original committed recovery; retain its complete request')
