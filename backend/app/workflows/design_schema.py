"""Additive designer contract; legacy TemplateInput serialization is untouched."""
from typing import Literal
from uuid import UUID
from pydantic import Field
from .schema import Command,Strict,TemplateBlock,LogoBlock,SourceBlock

class DocumentStyle(Strict):
    font:Literal['dejavu-sans']='dejavu-sans'
    font_size_pt:int=Field(default=10,ge=8,le=14,strict=True)
    line_height_percent:int=Field(default=140,ge=100,le=180,strict=True)
    margin_mm:int=Field(default=4,ge=2,le=6,strict=True)
    alignment:Literal['left','center','right']='left'

class DesignInput(Command):
    contract_version:Literal['bounded-document-design-v1']
    branch_id:UUID|None
    previous_id:UUID|None
    paper:Literal['58mm','80mm','A4']
    blocks:list[TemplateBlock|LogoBlock|SourceBlock]=Field(min_length=1,max_length=20)
    style:DocumentStyle
