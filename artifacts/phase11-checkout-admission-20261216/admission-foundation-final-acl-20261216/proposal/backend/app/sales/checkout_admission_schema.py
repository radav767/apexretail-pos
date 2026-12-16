"""Separate strict foundation DTO; legacy DTO/fingerprint remains untouched."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .schema import SaleCreate,SaleItemCreate
from .split_schema import SplitSaleCreate
from .commands import CREDENTIAL_FIELDS
class Scope(BaseModel):
    model_config=ConfigDict(extra='forbid')
    company_id:UUID
    branch_id:UUID
    device_id:UUID
    assignment_revision:int=Field(ge=1,le=2147483647)
class Admission(Scope):
    contract_version:Literal['checkout-admission-foundation-v1']
    purpose:Literal['legacy-online-sale','split-capture']
    declared_financial_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    wrapper_sha256:str|None=Field(default=None,pattern=r'^[a-f0-9]{64}$')
    native:dict
    @model_validator(mode='before')
    @classmethod
    def bounded(cls,value):
        from .split_capture_proof import canonical
        canonical(value)
        def walk(v):
            if isinstance(v,dict):
                if set(v)&CREDENTIAL_FIELDS:raise ValueError('Credentials are excluded from admission')
                for item in v.values():walk(item)
            elif isinstance(v,list):
                for item in v:walk(item)
        walk(value)
        return value
    @model_validator(mode='after')
    def original(self):
        from .split_capture_proof import canonical,digest
        if digest(canonical(self.native))!=self.declared_financial_sha256:raise ValueError('Original financial projection digest differs')
        if not 1<=len(self.native.get('items',[]))<=100:raise ValueError('Admission item bound exceeded')
        model=SaleCreate if self.purpose=='legacy-online-sale' else SplitSaleCreate
        if set(self.native)-set(model.model_fields):raise ValueError('Unknown native financial fields')
        for item in self.native.get('items',[]):
            if not isinstance(item,dict) or set(item)-set(SaleItemCreate.model_fields):raise ValueError('Unknown native item fields')
        native=model.model_validate(self.native)
        if any(getattr(native,key)!=getattr(self,key) for key in ['company_id','branch_id','device_id','assignment_revision']):raise ValueError('Original native scope differs')
        if native.client_sale_id is None or native.client_created_at is not None:raise ValueError('Only original online identities belong in this foundation')
        if (self.purpose=='split-capture')!=(self.wrapper_sha256 is not None):raise ValueError('Only capture has a complete wrapper hash')
        return self
    def native_model(self):return (SaleCreate if self.purpose=='legacy-online-sale' else SplitSaleCreate).model_validate(self.native)
class Resolve(Scope):
    contract_version:Literal['checkout-admission-resolution-foundation-v1']
    client_sale_id:UUID
    declared_financial_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    action:Literal['acknowledge','abandon-metadata']
    reason:str=Field(min_length=3,max_length=500)
    @model_validator(mode='after')
    def trimmed(self):
        if self.reason!=self.reason.strip():raise ValueError('Exact trimmed reason required')
        return self
