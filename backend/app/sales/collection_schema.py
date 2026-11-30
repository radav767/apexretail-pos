"""Online original-collection refunds; legacy fingerprint-bearing DTO is unchanged."""
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .schema import RefundCreate,RefundItemCreate

class CollectionAllocationInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    collection_id:UUID
    payment_currency_code:str=Field(min_length=1,max_length=8)
    payment_places_snapshot:int=Field(ge=0,le=4)
    exchange_rate_snapshot:Decimal=Field(gt=0,max_digits=20,decimal_places=10)
    amount_base:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
    amount_original:Decimal=Field(gt=0,max_digits=18,decimal_places=4)

class CollectionRefundReview(RefundCreate):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['collection-refund-v1']
    request_id:UUID
    branch_id:UUID
    device_id:UUID
    assignment_revision:int=Field(ge=1)
    shift_id:UUID
    items:list[RefundItemCreate]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def original_only(self):
        if self.refund_method is not None or self.payment_currency_code is not None or self.employee_id is not None or self.device_key is not None:
            raise ValueError('Use only the current opaque cashier/register and original collection currency')
        if len({r.sale_item_id for r in self.items})!=len(self.items):raise ValueError('Original positions must be distinct')
        return self

class CollectionRefundCreate(CollectionRefundReview):
    expected_total:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
    expected_debt_reduction:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    allocations:list[CollectionAllocationInput]=Field(max_length=500)
    @model_validator(mode='after')
    def distinct(self):
        if len({r.collection_id for r in self.allocations})!=len(self.allocations):raise ValueError('Original collection identities must be distinct')
        return self
