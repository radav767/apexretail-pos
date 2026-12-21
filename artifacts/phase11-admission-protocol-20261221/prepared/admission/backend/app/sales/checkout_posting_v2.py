"""Stage only the verified original attempt; never commit/free an actor slot."""
from fastapi import HTTPException
from app.models.checkout_attempt_posting import CheckoutAttemptPosting
from app.models.checkout_admission_v2 import CheckoutAdmissionV2
from .commands import fingerprint
async def stage_posting(db,sale,native):
    from .checkout_writer_binding import _active
    from .checkout_admission_registry import current_policy
    policy=await current_policy(db)
    if not policy.admission_required:return
    binding=_active.get()
    if binding is None or binding.database is not db or binding.client_sale_id!=native.client_sale_id or binding.native_fingerprint!=fingerprint(native) or sale.client_sale_id!=native.client_sale_id:raise HTTPException(409,'Exact original admitted financial binding required')
    row=await db.get(CheckoutAdmissionV2,binding.attempt_id,populate_existing=True)
    if row is None or row.state!='admitted' or row.profile_sha256!=policy.profile_sha256 or row.native_fingerprint!=fingerprint(native):raise HTTPException(409,'Original admitted posting requires review')
    source=binding.source
    command_hash=source.source_command_sha256
    if source.kind in {'commerce-order','offline-manager'}:
        import re
        if not isinstance(command_hash,str) or not re.fullmatch('[a-f0-9]{64}',command_hash):raise HTTPException(409,'Exact original source command digest required')
    values=dict(attempt_id=row.attempt_id,client_sale_id=row.client_sale_id,sale_id=sale.id,native_fingerprint=row.native_fingerprint,source_kind=row.purpose,source_id=row.source_id,source_version=row.source_version,source_sha256=row.source_sha256,profile_sha256=row.profile_sha256,original_queue_payload_sha256=row.original_queue_payload_sha256,original_queue_sha256=row.original_queue_sha256,source_command_sha256=command_hash)
    existing=next((v for v in db.new if isinstance(v,CheckoutAttemptPosting) and v.attempt_id==row.attempt_id),None)
    if existing is None:existing=await db.get(CheckoutAttemptPosting,row.attempt_id)
    if existing:
        if any(getattr(existing,k)!=v for k,v in values.items()):raise HTTPException(409,'Original attempt posting linkage differs')
        return
    db.add(CheckoutAttemptPosting(**values))
