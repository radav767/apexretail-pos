"""New version only; existing sink/reset/document DTO defaults remain unchanged."""
from typing import Literal
from uuid import UUID
from pydantic import EmailStr,Field,StrictBool
from app.workflows.schema import Strict,Command,VersionCommand

class MailConsentInput(Command):
    contract_version:Literal['document-email-v1']
    branch_id:UUID|None
    recipient:EmailStr=Field(max_length=254)
    purpose:Literal['document_copy']
    confirmed:StrictBool

class MailEnqueueInput(Command):
    contract_version:Literal['document-email-v1']
    branch_id:UUID|None
    consent_id:UUID
    output_id:UUID
    resend_of_job_id:UUID|None=None
    resend_reason:str=Field(default='',max_length=500)

class MailVersionInput(VersionCommand):
    contract_version:Literal['document-email-v1']

class MailCancelInput(MailVersionInput):
    reason:str=Field(min_length=1,max_length=500)
