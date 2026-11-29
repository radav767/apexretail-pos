"""Tenant warning configuration and read-only advisory; never grants a lease.

No commercial dates, trial/grace periods, feature flags or renewal state change.
Unconfigured advance reminders default to empty; blocking notices stay mandatory.
"""
from datetime import datetime, timezone
from math import ceil
from typing import Annotated, Literal
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, text

from app.auth.dependencies import get_auth_actor
from app.db.session import get_db
from app.models import CompanySubscription, WorkflowRecord
from app.workflows.core import WorkflowService, atomic

UTC = timezone.utc
CONTRACT = 'subscription-warning-policy-v1'
KIND = 'subscription_warning'


class WarningPolicyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contract_version: Literal['subscription-warning-policy-v1']
    company_id: UUID
    request_id: UUID
    version: int = Field(strict=True, ge=0, le=2147483646)
    reminder_days: list[Annotated[int, Field(strict=True, ge=1, le=90)]] = Field(max_length=12)

    @field_validator('reminder_days')
    @classmethod
    def ordered_days(cls, value):
        if value != sorted(set(value), reverse=True):
            raise ValueError('Reminder days must be unique and descending')
        return value


def policy_id(company_id):
    return uuid5(NAMESPACE_URL, f'apexretail:{CONTRACT}:{company_id}')


def project_notice(subscription, reminder_days, now):
    """UTC server-time windows, not a client clock or commercial write decision."""
    if now.tzinfo is None:
        raise ValueError('An aware server time is required')
    status = subscription.status if subscription else 'unconfigured'
    boundary = None
    if subscription:
        boundary = (subscription.trial_ends_at if status == 'trial' else
                    subscription.grace_ends_at if status == 'grace_period' else
                    subscription.current_period_ends_at)
        if status in {'trial', 'active'} and boundary and now > boundary:
            if subscription.grace_ends_at and now <= subscription.grace_ends_at:
                status, boundary = 'grace_period', subscription.grace_ends_at
            else:
                status = 'expired'
        elif status == 'grace_period' and (not boundary or now > boundary):
            status = 'expired'
    days = max(0, ceil((boundary - now).total_seconds() / 86400)) if boundary else None
    threshold = min((day for day in reminder_days if days is not None and days <= day), default=None)
    notice = None
    if status not in {'trial', 'active', 'grace_period'}:
        notice = {'code': 'subscription_attention_required', 'severity': 'error',
                  'message': 'Subscription requires attention. New transactions remain subject to current subscription restrictions. Retain pending transactions and contact your business administrator.'}
    elif status == 'grace_period':
        notice = {'code': 'subscription_grace_period', 'severity': 'warning',
                  'message': 'Subscription is in its existing grace period. Contact your business administrator for renewal information; retain pending transactions.'}
    elif threshold is not None:
        notice = {'code': 'subscription_expiry_approaching', 'severity': 'warning',
                  'message': f'Subscription renewal is due within {days} day(s). Contact your business administrator for renewal information.'}
    return {'evaluated_at': now.isoformat(), 'status': status,
            'boundary_at': boundary.isoformat() if boundary else None,
            'days_remaining': days, 'threshold_days': threshold, 'notice': notice}


class WarningService(WorkflowService):
    def manager(self, company_id):
        self.authorize(company_id, 'business_settings_manage', owner=True)
        if self.actor.actor_type != 'user':
            raise HTTPException(403, 'Business owner or administrator account required')

    async def read(self, company_id, *, now=None):
        await self.current_context(company_id)
        row = (await self.db.execute(select(WorkflowRecord).where(
            WorkflowRecord.company_id == company_id, WorkflowRecord.id == policy_id(company_id),
            WorkflowRecord.kind == KIND).execution_options(populate_existing=True))).scalar_one_or_none()
        days = row.payload['reminder_days'] if row else []
        subscription = (await self.db.execute(select(CompanySubscription).where(
            CompanySubscription.company_id == company_id).execution_options(populate_existing=True))).scalar_one_or_none()
        return {'contract_version': CONTRACT, 'company_id': str(company_id),
                'version': row.version if row else 0, 'reminder_days': days,
                'advisory_only': True, 'can_manage': self.actor.actor_type == 'user' and self.actor.role in {'owner', 'administrator'}, **project_notice(subscription, days, now or datetime.now(UTC))}

    @atomic
    async def save(self, data):
        await self.current_context(data.company_id)
        self.manager(data.company_id)
        record_id = policy_id(data.company_id)
        old, proof = await self.begin(data, KIND, record_id=record_id)
        if old:
            return old
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),
                              {'key': 'phase11-subscription-warning:' + str(record_id)})
        row = (await self.db.execute(select(WorkflowRecord).where(
            WorkflowRecord.company_id == data.company_id, WorkflowRecord.id == record_id)
            .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
        if (row.version if row else 0) != data.version:
            raise HTTPException(409, 'Warning policy changed; review the current version')
        payload = {'contract_version': CONTRACT, 'reminder_days': data.reminder_days}
        if row:
            row.payload = payload
            row.version += 1
        else:
            row = WorkflowRecord(id=record_id, company_id=data.company_id, kind=KIND,
                                 state='active', version=1, payload=payload)
            self.db.add(row)
        return await self.finish(data, KIND, row, proof)


router = APIRouter(prefix='/subscriptions', tags=['Subscription warning policy'])


@router.get('/{company_id}/warning-policy')
async def read_warning_policy(company_id: UUID, response: Response, db=Depends(get_db), actor=Depends(get_auth_actor)):
    response.headers['Cache-Control'] = 'private, no-store'
    return await WarningService(db, actor).read(company_id)


@router.put('/{company_id}/warning-policy')
async def save_warning_policy(company_id: UUID, data: WarningPolicyInput,
                              db=Depends(get_db), actor=Depends(get_auth_actor)):
    if company_id != data.company_id:
        raise HTTPException(422, 'Warning policy tenant differs')
    return await WarningService(db, actor).save(data)
