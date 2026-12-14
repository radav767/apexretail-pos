"""Strict additive review/capture contracts; native split-v2 is unchanged."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from .schema import SaleItemCreate
from .split_schema import SplitSaleCreate

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')
    @model_validator(mode='before')
    @classmethod
    def exact_values(cls, value):
        def walk(item, depth=0):
            if depth > 16: raise ValueError('Bounded review nesting required')
            if isinstance(item, float): raise ValueError('Use exact decimal strings')
            if isinstance(item, dict):
                for child in item.values(): walk(child, depth + 1)
            if isinstance(item, list):
                if len(item) > 100: raise ValueError('Review list exceeds resource bound')
                for child in item: walk(child, depth + 1)
        walk(value)
        return value

class ReviewItem(SaleItemCreate):
    model_config = ConfigDict(extra='forbid')
    selling_unit: Literal['each','kg','g','litre','ml'] | None = None

class ReviewTender(Strict):
    id: UUID
    method: Literal['cash','credit']
    currency_code: str = Field(pattern=r'^[A-Z]{3,8}$')
    applied_original: Decimal = Field(gt=0,max_digits=18,decimal_places=4)
    tendered_original: Decimal | None = Field(default=None,ge=0,max_digits=18,decimal_places=4)
    @model_validator(mode='after')
    def money(self):
        if self.method=='cash' and (self.tendered_original is None or self.tendered_original<self.applied_original): raise ValueError('Cash needs original tender sufficient for applied amount')
        if self.method=='credit' and self.tendered_original is not None: raise ValueError('Debt is not received money')
        return self

class SplitCaptureReview(Strict):
    contract_version: Literal['split-capture-review-v1']
    request_id: UUID
    client_sale_id: UUID
    company_id: UUID
    branch_id: UUID
    device_id: UUID
    assignment_revision: int = Field(ge=1)
    currency_config_version: int = Field(ge=1)
    customer_id: UUID | None = None
    shift_id: UUID | None = None
    discount_amount: Decimal | None = Field(default=None,ge=0,max_digits=12,decimal_places=2)
    sale_discount_amount: Decimal | None = Field(default=None,ge=0,max_digits=12,decimal_places=2)
    items: list[ReviewItem] = Field(min_length=1,max_length=100)
    tenders: list[ReviewTender] = Field(min_length=2,max_length=20)
    @model_validator(mode='after')
    def positions(self):
        if len({(r.product_id,r.variant_id) for r in self.items})!=len(self.items): raise ValueError('Repeated effective positions are unavailable')
        if len({r.id for r in self.tenders})!=len(self.tenders) or sum(r.method=='credit' for r in self.tenders)>1 or not any(r.method=='cash' for r in self.tenders): raise ValueError('Distinct legs, cash and at most one credit are required')
        if any(r.method=='credit' for r in self.tenders) and not self.customer_id: raise ValueError('Credit needs an identified customer')
        return self

class SplitCapture(Strict):
    @model_validator(mode='before')
    @classmethod
    def complete_raw_native(cls,value):
        # Legacy SaleItemCreate intentionally ignores unknown fields. Preserve
        # that compatibility there, but never silently discard part of this new
        # complete original wrapper before its canonical evidence is hashed.
        if isinstance(value,dict) and isinstance(value.get('original_v2'),dict):
            rows=value['original_v2'].get('items',[])
            if isinstance(rows,list):
                for row in rows:
                    if isinstance(row,dict) and set(row)-set(SaleItemCreate.model_fields):raise ValueError('Unknown original native item fields cannot be dropped from capture evidence')
        return value
    contract_version: Literal['split-capture-v1']
    original_v2: SplitSaleCreate
    review_input: SplitCaptureReview
    expected_review_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    review_expires_at: datetime
    @field_validator('review_expires_at')
    @classmethod
    def zoned(cls,value):
        if value.tzinfo is None: raise ValueError('Review expiry needs an explicit timezone')
        return value.astimezone(timezone.utc)
    @model_validator(mode='after')
    def original(self):
        a,b=self.original_v2,self.review_input
        if any(getattr(a,key)!=getattr(b,key) for key in ('client_sale_id','company_id','branch_id','device_id','assignment_revision','currency_config_version','customer_id','shift_id','discount_amount','sale_discount_amount')): raise ValueError('Capture source scope differs from original review')
        if any(getattr(a,key) is not None for key in ('device_key','discount_authorization_token','price_override_authorization_token','offline_shift_token','client_created_at')): raise ValueError('Credentials/offline/manager authority do not belong in capture evidence')
        return self

class SplitCaptureCancel(Strict):
    contract_version: Literal['split-capture-cancel-v1']
    original: SplitCapture
    reason: str = Field(min_length=3,max_length=500)
    @field_validator('reason')
    @classmethod
    def reason_text(cls,value):
        if value!=value.strip() or len(value.strip())<3: raise ValueError('Provide an exact trimmed review reason')
        return value
