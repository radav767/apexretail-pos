"""Short, current-authorized abandonment transaction. Router remains unregistered.

Only an original legacy-online UUID can be abandoned here. Captures use their
existing complete-wrapper cancellation. No financial body/credential is stored.
"""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, model_validator
from sqlalchemy import select, text
from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import Sale, SaleCommandReceipt, RefundCommandReceipt, CommerceOrder
from app.models.checkout_admission import CheckoutAdmission
from app.models.checkout_abandonment import CheckoutAbandonment
from app.models.split_capture import SplitCaptureOrigin
from .checkout_admission_schema import Scope
from .split_capture_proof import canonical, digest


class Abandon(Scope):
    contract_version: Literal['checkout-abandonment-request-v1']
    client_sale_id: UUID
    declared_financial_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode='after')
    def exact_reason(self):
        if self.reason != self.reason.strip():
            raise ValueError('Exact trimmed reason required')
        return self


def owned(row, context, data):
    if (row.company_id, row.actor_type, row.actor_id, row.branch_id, row.device_id, row.assignment_revision) != (
        data.company_id, context['actor_type'], context['actor_id'], data.branch_id, data.device_id, data.assignment_revision
    ):
        raise HTTPException(403, 'Original transaction belongs to another actor/register')
    if row.declared_financial_sha256 != data.declared_financial_sha256:
        raise HTTPException(409, 'Original financial projection differs; retain original evidence')


def response(row):
    if not row.proof_json or digest(row.proof_json) != row.proof_sha256:
        raise HTTPException(409, 'Original abandonment proof requires review')
    return Response(row.proof_json, media_type='application/json', headers={'Cache-Control': 'no-store'})


async def abandon(db, actor, data):
    from .split_capture import current
    from .checkout_admission import LABELS
    try:
        before = await current(db, actor, data)
        await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),
                         {'key': 'phase11-sale:' + str(data.client_sale_id)})
        if await current(db, actor, data) != before:
            raise HTTPException(403, 'Original authority changed while waiting; request retained')
        old = await db.get(CheckoutAbandonment, data.client_sale_id, populate_existing=True)
        if old:
            owned(old, before, data)
            if old.reason != data.reason:
                raise HTTPException(409, 'Original abandonment reason differs')
            if await current(db, actor, data) != before:
                raise HTTPException(403, 'Original authority changed during recovery')
            result = response(old)
            await db.rollback()
            return result
        admission = (await db.execute(select(CheckoutAdmission).where(
            CheckoutAdmission.client_sale_id == data.client_sale_id
        ).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if admission:
            owned(admission, before, data)
            if admission.purpose != 'legacy-online-sale':
                raise HTTPException(409, 'Use the original complete capture cancellation workflow')
        native = await db.get(SaleCommandReceipt, data.client_sale_id, populate_existing=True)
        refund = await db.get(RefundCommandReceipt, data.client_sale_id)
        sale = (await db.execute(select(Sale).where(Sale.client_sale_id == data.client_sale_id))).scalar_one_or_none()
        capture = await db.get(SplitCaptureOrigin, data.client_sale_id)
        order = await db.get(CommerceOrder, data.client_sale_id)
        if refund or capture or order:
            raise HTTPException(409, 'Original identity belongs to another source workflow; retain its evidence')
        if native or sale:
            if not admission or not native or not sale or (
                native.company_id, native.actor_type, native.actor_id, native.branch_id, native.device_id,
                native.assignment_revision, native.payload_hash, native.sale_id, sale.company_id,
                sale.branch_id, sale.device_id, sale.employee_id
            ) != (
                admission.company_id, admission.actor_type, admission.actor_id, admission.branch_id, admission.device_id,
                admission.assignment_revision, admission.native_fingerprint, sale.id, admission.company_id,
                admission.branch_id, admission.device_id, admission.actor_id
            ):
                raise HTTPException(409, 'Committed original requires exact native proof lookup; no cancellation installed')
            if await current(db, actor, data) != before:
                raise HTTPException(403, 'Original authority changed during proof lookup')
            # Old native receipts do not retain an immutable full HTTP response.
            result = {'contract_version': 'checkout-abandonment-outcome-v1', 'status': 'committed',
                      'client_sale_id': str(data.client_sale_id), 'sale_id': str(sale.id),
                      'native_fingerprint': native.payload_hash, 'permanent_fence': False,
                      'financial_posting': False, 'original_response_bytes_available': False}
            await db.rollback()
            return Response(canonical(result), media_type='application/json', headers={'Cache-Control': 'no-store'})
        if admission and admission.state == 'acknowledged':
            raise HTTPException(409, 'Acknowledged original native evidence requires review')
        fingerprint = admission.native_fingerprint if admission else None
        proof = {'contract_version': 'checkout-abandonment-v1', 'status': 'cancelled',
                 'permanent_fence': True, 'financial_posting': False, 'provider_invoked': False,
                 'release_enabled': False, 'client_sale_id': str(data.client_sale_id),
                 'company_id': str(data.company_id), 'actor_type': before['actor_type'],
                 'actor_id': str(before['actor_id']), 'branch_id': str(data.branch_id),
                 'device_id': str(data.device_id), 'assignment_revision': data.assignment_revision,
                 'declared_financial_sha256': data.declared_financial_sha256,
                 'native_fingerprint': fingerprint, 'reason': data.reason}
        encoded = canonical(proof)
        row = CheckoutAbandonment(client_sale_id=data.client_sale_id, company_id=data.company_id,
            actor_type=before['actor_type'], actor_id=before['actor_id'], branch_id=data.branch_id,
            device_id=data.device_id, assignment_revision=data.assignment_revision,
            declared_financial_sha256=data.declared_financial_sha256, native_fingerprint=fingerprint,
            reason=data.reason, proof_json=encoded, proof_sha256=digest(encoded))
        db.add(row)
        if admission and admission.state == 'admitted':
            # Retain AX's exact historical metadata meaning. The distinct AY
            # proof above, never a rewritten AX result, owns the permanent fence.
            admission.state = 'metadata-abandoned'
            admission.outcome_json = canonical({**LABELS, 'action': 'abandon-metadata', 'reason': data.reason,
                                               'original_sale_id': None, 'permanent_fence': False})
            admission.outcome_sha256 = digest(admission.outcome_json)
        await db.flush()
        if await current(db, actor, data) != before:
            raise HTTPException(403, 'Original authority changed before abandonment commit')
        result = response(row)
        await db.commit()
        return result
    except Exception:
        await db.rollback()
        raise


router = APIRouter(prefix='/sales/checkout-admission', tags=['Unregistered original checkout recovery'])


@router.post('/abandon')
async def abandon_route(data: Abandon, db=Depends(get_db), actor=Depends(get_auth_actor)):
    return await abandon(db, actor, data)
