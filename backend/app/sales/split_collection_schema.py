"""Separate original C10/C11 input; every existing refund DTO remains unchanged."""
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .schema import RefundCreate,RefundItemCreate

class SplitCollectionAllocation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source_kind:Literal['tender','collection']
    source_id:UUID
    source_command_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    payment_currency_code:str=Field(pattern=r'^[A-Z0-9]{1,8}$')
    payment_places_snapshot:int=Field(ge=0,le=4)
    exchange_rate_id:UUID|None
    exchange_rate_snapshot:Decimal=Field(gt=0,max_digits=20,decimal_places=10)
    amount_base:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
    amount_original:Decimal=Field(gt=0,max_digits=18,decimal_places=4)
    @model_validator(mode='after')
    def original_precision(self):
        if self.amount_original!=self.amount_original.quantize(Decimal(1).scaleb(-self.payment_places_snapshot)):
            raise ValueError('Use the saved original source currency precision')
        return self

class SplitCollectionReview(RefundCreate):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['split-collection-refund-v1']
    request_id:UUID
    branch_id:UUID
    device_id:UUID
    assignment_revision:int=Field(ge=1)
    shift_id:UUID
    items:list[RefundItemCreate]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def current_original_only(self):
        if any(value is not None for value in [self.refund_method,self.payment_currency_code,self.employee_id,self.device_key]):
            raise ValueError('Use only current opaque cashier/register and original source currencies')
        if len({row.sale_item_id for row in self.items})!=len(self.items):raise ValueError('Original item positions must be distinct')
        return self

class SplitCollectionCreate(SplitCollectionReview):
    expected_total:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
    expected_debt_reduction:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    expected_original_cash_base:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    expected_collected_cash_base:Decimal=Field(ge=0,max_digits=12,decimal_places=2)
    allocations:list[SplitCollectionAllocation]=Field(max_length=520)
    @model_validator(mode='after')
    def three_components(self):
        if len({(r.source_kind,r.source_id) for r in self.allocations})!=len(self.allocations):raise ValueError('Original paid sources must be distinct')
        tender=sum((r.amount_base for r in self.allocations if r.source_kind=='tender'),Decimal(0))
        collected=sum((r.amount_base for r in self.allocations if r.source_kind=='collection'),Decimal(0))
        if tender!=self.expected_original_cash_base or collected!=self.expected_collected_cash_base or self.expected_debt_reduction+tender+collected!=self.expected_total:
            raise ValueError('Debt and the two original cash-source base components must equal expected total')
        return self
