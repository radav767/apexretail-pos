from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class Command(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contract_version:Literal['dispatch-v1']
    company_id:UUID
    request_id:UUID

class Enable(Command):
    version:int=Field(ge=0,le=2147483646)
    enabled:bool

class Position(BaseModel):
    model_config=ConfigDict(extra='forbid')
    line_id:UUID
    quantity:Decimal=Field(gt=0,max_digits=12,decimal_places=3)

class Create(Command):
    branch_id:UUID
    source_kind:Literal['sale','transfer']
    source_id:UUID
    lines:list[Position]=Field(min_length=1,max_length=200)
    notes:str=Field(default='',max_length=1000)
    @model_validator(mode='after')
    def unique(self):
        if len({line.line_id for line in self.lines})!=len(self.lines):raise ValueError('One allocation per original position')
        return self

class Transition(Command):
    version:int=Field(ge=1,le=2147483646)
    action:Literal['pick','pack','assign','dispatch','deliver','cancel']
    driver:str=Field(default='',max_length=120)
    vehicle:str=Field(default='',max_length=80)
    notes:str=Field(default='',max_length=1000)
    receiver:str=Field(default='',max_length=120)
    proof_note:str=Field(default='',max_length=1000)
    @field_validator('driver','vehicle','notes','receiver','proof_note')
    @classmethod
    def safe_text(cls,value):
        if any(ord(c)<32 and c not in '\n\t' for c in value):raise ValueError('Control characters are not accepted')
        return value.strip()
