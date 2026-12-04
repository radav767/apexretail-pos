"""Deterministic bounded original PDF MIME; no public file URLs or send on import."""
from dataclasses import dataclass,field
from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
from uuid import UUID
import hashlib,json
from .smtp_transport import SMTPConfig,SMTPTransport,address

@dataclass(frozen=True)
class DocumentEnvelope:
    job_id:UUID
    created_at:datetime
    output_id:UUID
    recipient:str=field(repr=False)
    subject:str=field(repr=False)
    text:str=field(repr=False)
    pdf:bytes=field(repr=False)
    pdf_sha256:str

def endpoint_fingerprint(config):
    return hashlib.sha256(json.dumps([config.host,config.port,config.security,config.sender],separators=(',',':')).encode()).hexdigest()

def render_document(config:SMTPConfig,envelope:DocumentEnvelope):
    address(envelope.recipient)
    if not isinstance(envelope.job_id,UUID) or not isinstance(envelope.output_id,UUID) or not isinstance(envelope.created_at,datetime) or envelope.created_at.tzinfo is None:raise ValueError('Original job, output and aware creation time required')
    if not isinstance(envelope.subject,str) or not envelope.subject.strip() or len(envelope.subject)>200 or any(c in envelope.subject for c in '\r\n\x00'):raise ValueError('Invalid subject')
    if not isinstance(envelope.text,str) or '\x00' in envelope.text or len(envelope.text.encode())>4000:raise ValueError('Bounded original message required')
    if not isinstance(envelope.pdf,bytes) or not 5<=len(envelope.pdf)<=1000000 or not envelope.pdf.startswith(b'%PDF-') or hashlib.sha256(envelope.pdf).hexdigest()!=envelope.pdf_sha256:raise ValueError('Original bounded PDF digest differs')
    identity=f'<apexpos-{envelope.job_id}@{address(config.sender).domain}>'
    message=EmailMessage(policy=SMTP);message['From']=config.sender;message['To']=envelope.recipient;message['Subject']=envelope.subject;message['Date']=format_datetime(envelope.created_at);message['Message-ID']=identity
    message.set_content(envelope.text,charset='utf-8');message.add_attachment(envelope.pdf,maintype='application',subtype='pdf',filename=f'apexpos-document-{envelope.output_id}.pdf')
    # email's default randomized MIME boundary would change exact retry bytes.
    message.set_boundary('apexpos-original-'+envelope.job_id.hex)
    raw=message.as_bytes()
    if len(raw)>config.max_message_bytes:raise ValueError('Encoded original attachment exceeds configured message limit')
    return identity,raw

class SMTPDocumentTransport(SMTPTransport):
    def submit(self,envelope:DocumentEnvelope,*,provider_delivery_authorized=False):
        if provider_delivery_authorized is not True:raise PermissionError('Explicit provider-delivery authorization required')
        return self._submit_rendered(envelope,render_document(self.config,envelope),provider_delivery_authorized=True)
