"""Verified lease source facts only; never an admission/permission bypass."""
from uuid import UUID
import hashlib
import json
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import select
from app.models import CashierShift
from app.auth.security import decode_offline_shift_token
from app.sales.commands import fingerprint
from app.sales.split_capture_proof import canonical, digest


def queue_payload_sha256(sale):
    # Exactly the existing ShiftService journal encoding BEFORE attribution
    # overrides. This hash includes credential fields but persists no values.
    raw = json.dumps(sale.model_dump(mode='json'), sort_keys=True,
                     separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


async def lease_source(db, sale, actor, *, manager=False):
    if sale.client_sale_id is None or sale.client_created_at is None or not sale.offline_shift_token:
        raise HTTPException(409, 'Original verified offline evidence is required')
    try:
        claims = decode_offline_shift_token(sale.offline_shift_token, verify_expiration=False)
        key = UUID(str(claims.get('shift_id')))
    except Exception as exc:
        raise HTTPException(409, 'Original offline signature/identity requires review') from exc
    if sale.shift_id is not None and sale.shift_id != key:
        raise HTTPException(409, 'Original shift differs')
    values = (await db.execute(select(*CashierShift.__table__.c).where(CashierShift.id == key,
        CashierShift.company_id == actor.company_id))).mappings().one_or_none()
    shift = SimpleNamespace(**dict(values)) if values else None
    if not shift:
        raise HTTPException(409, 'Original shift requires review')
    identities = {'company_id': shift.company_id, 'branch_id': shift.branch_id,
                  'device_id': shift.device_id, 'employee_id': shift.employee_id}
    if any(str(value) != str(claims.get(name)) for name, value in identities.items()):
        raise HTTPException(409, 'Signed original shift identity differs')
    for name in ['branch_id', 'device_id', 'employee_id']:
        value = getattr(sale, name)
        if value is not None and value != identities[name]:
            raise HTTPException(409, 'Original offline attribution differs')
    if sale.company_id != shift.company_id or sale.client_created_at < shift.opened_at:
        raise HTTPException(409, 'Original offline company/time differs')
    if manager:
        if shift.status != 'closed' or not shift.closed_at or sale.client_created_at > shift.closed_at:
            raise HTTPException(409, 'Manager resolution requires the original closed shift interval')
        native = sale.model_copy(update={**identities, 'device_key': None, 'assignment_revision': None})
    else:
        session = actor.pos_session
        if actor.actor_type != 'employee' or not session or session.company_id != shift.company_id or session.branch_id != shift.branch_id or session.device_id != shift.device_id or session.shop_id != shift.shop_id or actor.employee.id != shift.employee_id or shift.status != 'open':
            raise HTTPException(409, 'Current original cashier/register/open shift is required')
        native = sale.model_copy(update={'employee_id': actor.employee.id})
    command = native.model_copy(deep=True)
    if actor.actor_type == 'employee':
        command.employee_id = actor.employee.id
    projection = {**{name: str(value) for name, value in identities.items()},
                  'shift_id': str(shift.id), 'opened_at': shift.opened_at.isoformat(),
                  'closed_at': shift.closed_at.isoformat() if shift.closed_at else None,
                  'original_financial_fingerprint': fingerprint(sale), 'native_fingerprint': fingerprint(command)}
    return native, {'kind': 'offline-manager' if manager else 'offline-auto',
                    'original_queue_sha256': fingerprint(sale),
                    'original_queue_payload_sha256': queue_payload_sha256(sale), 'source_id': shift.id,
                    'version': 1, 'source_sha256': digest(canonical(projection)),
                    'native_fingerprint': fingerprint(command)}
