"""Separate protocol envelope; embedded legacy financial DTOs remain unchanged."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .schema import SaleCreate
from .split_capture_schema import SplitCapture

class Envelope(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['checkout-attempt-v2']
    attempt_id:UUID
    predecessor_id:UUID|None=None
    @model_validator(mode='after')
    def distinct(self):
        if self.attempt_id==self.predecessor_id:raise ValueError('A successor requires a distinct original attempt')
        return self

class NativeAttempt(Envelope):
    original:SaleCreate

class CaptureAttempt(Envelope):
    original:SplitCapture

class NativeRecovery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['checkout-attempt-recovery-v2']
    attempt_id:UUID
    original:SaleCreate

class CaptureRecovery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['checkout-attempt-recovery-v2']
    attempt_id:UUID
    original:SplitCapture

class OfflineRetirement(NativeRecovery):
    reason:str=Field(min_length=3,max_length=500)
    @model_validator(mode='after')
    def trimmed(self):
        if self.reason!=self.reason.strip():raise ValueError('Exact trimmed review reason required')
        return self
