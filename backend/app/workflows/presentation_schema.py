"""Separate immutable business-copy purposes; no legacy renderer DTO changes."""
from typing import Literal
from uuid import UUID
from pydantic import model_validator
from .schema import Command
class PresentationInput(Command):
    contract_version:Literal['business-document-copy-v1']
    purpose:Literal['customer_invoice_copy','customer_credit_note','delivery_note']
    source_kind:Literal['sale','refund','dispatch_transition']
    source_id:UUID
    template_id:UUID
    @model_validator(mode='after')
    def paired_source(self):
        expected={'customer_invoice_copy':'sale','customer_credit_note':'refund','delivery_note':'dispatch_transition'}[self.purpose]
        if self.source_kind!=expected:raise ValueError('Document purpose requires its original committed source')
        return self
