"""One TLS SMTP submission attempt; no automatic retries or delivery claims.

This transport is not wired to production configuration or a running worker.
Callers must authorize sending, persist original payload/Message-ID, recheck
consent/session/reset validity and retain uncertain outcomes for reconciliation.
"""
from dataclasses import dataclass,field
from datetime import datetime
from email.headerregistry import Address
from email.errors import HeaderParseError
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
import hashlib
import smtplib
import ssl
from typing import Literal
from uuid import UUID


def address(value):
    if not isinstance(value,str) or not value or len(value)>254 or any(ord(c)<33 or ord(c)>126 for c in value):
        raise ValueError('A single ASCII mailbox is required')
    try:
        parsed=Address(addr_spec=value)
        if not parsed.username or not parsed.domain or parsed.addr_spec!=value:raise ValueError()
    except (ValueError,IndexError,HeaderParseError):
        raise ValueError('A single ASCII mailbox is required') from None
    return parsed


@dataclass(frozen=True)
class SMTPConfig:
    host:str
    port:int
    security:Literal['implicit_tls','starttls']
    sender:str
    username:str=field(repr=False)
    password:str=field(repr=False)
    timeout_seconds:float=5
    max_message_bytes:int=1024*1024

    def __post_init__(self):
        if (not isinstance(self.host,str) or not self.host or len(self.host)>253
                or any(ord(c)<33 or ord(c)>126 or c in '/\\@' for c in self.host)
                or type(self.port) is not int or not 1<=self.port<=65535):
            raise ValueError('Invalid SMTP endpoint')
        if self.security not in ('implicit_tls','starttls'):raise ValueError('Verified TLS is required')
        address(self.sender)
        if any(not isinstance(v,str) or not v or len(v)>4096 or any(c in v for c in '\r\n\x00') for v in [self.username,self.password]):
            raise ValueError('Explicit bounded SMTP authentication is required')
        if not 0<self.timeout_seconds<=10 or not 1024<=self.max_message_bytes<=2*1024*1024:
            raise ValueError('SMTP resource bounds exceeded')


@dataclass(frozen=True)
class Envelope:
    job_id:UUID
    created_at:datetime
    recipient:str=field(repr=False)
    subject:str=field(repr=False)
    text:str=field(repr=False)


@dataclass(frozen=True)
class Outcome:
    state:Literal['submitted','rejected','deferred','uncertain']
    reason:str
    message_id:str
    payload_sha256:str
    smtp_code:int|None=None
    # Our stable RFC Message-ID is not a provider-confirmed identifier.
    provider_message_id:None=None
    delivered:bool=False


def render(config:SMTPConfig,envelope:Envelope):
    address(envelope.recipient)
    if (not isinstance(envelope.job_id,UUID) or not isinstance(envelope.created_at,datetime)
            or envelope.created_at.tzinfo is None):raise ValueError('Stable job identity and UTC-aware creation time required')
    if (not isinstance(envelope.subject,str) or not envelope.subject.strip() or len(envelope.subject)>200
            or any(c in envelope.subject for c in '\r\n\x00')):raise ValueError('Invalid mail subject')
    if not isinstance(envelope.text,str) or '\x00' in envelope.text or len(envelope.text.encode('utf-8'))>config.max_message_bytes:
        raise ValueError('Mail body exceeds resource bounds')
    identity=f'<apexpos-{envelope.job_id}@{address(config.sender).domain}>'
    message=EmailMessage(policy=SMTP)
    message['From']=config.sender;message['To']=envelope.recipient
    message['Subject']=envelope.subject;message['Date']=format_datetime(envelope.created_at)
    message['Message-ID']=identity;message.set_content(envelope.text,charset='utf-8')
    raw=message.as_bytes()
    if len(raw)>config.max_message_bytes:raise ValueError('Encoded mail exceeds resource bounds')
    return identity,raw


class SMTPTransport:
    def __init__(self,config:SMTPConfig,*,smtp_factory=None,smtps_factory=None):
        self.config=config
        self.smtp_factory=smtp_factory or smtplib.SMTP
        self.smtps_factory=smtps_factory or smtplib.SMTP_SSL

    def submit(self,envelope:Envelope,*,provider_delivery_authorized=False):
        if provider_delivery_authorized is not True:
            raise PermissionError('Explicit provider-delivery authorization required')
        return self._submit_rendered(envelope,render(self.config,envelope),provider_delivery_authorized=True)

    def _submit_rendered(self,envelope,rendered,*,provider_delivery_authorized=False):
        if provider_delivery_authorized is not True:
            raise PermissionError('Explicit provider-delivery authorization required')
        config=self.config;message_id,raw=rendered
        checksum=hashlib.sha256(raw).hexdigest();client=None;data_started=False
        def result(state,reason,code=None):return Outcome(state,reason,message_id,checksum,code)
        def response(code):
            if 400<=code<500:return result('deferred','smtp_explicit_temporary_rejection',code)
            if 500<=code<600:return result('rejected','smtp_explicit_permanent_rejection',code)
            return result('uncertain' if data_started else 'rejected','unexpected_smtp_response',code)
        try:
            context=ssl.create_default_context()
            if config.security=='implicit_tls':
                client=self.smtps_factory(config.host,config.port,timeout=config.timeout_seconds,context=context)
            else:
                client=self.smtp_factory(config.host,config.port,timeout=config.timeout_seconds)
            code,_=client.ehlo()
            if code!=250:return response(code)
            if config.security=='starttls':
                if not client.has_extn('starttls'):return result('rejected','starttls_required')
                client.starttls(context=context)
                code,_=client.ehlo()
                if code!=250:return response(code)
            client.login(config.username,config.password)
            code,_=client.mail(config.sender)
            if code!=250:return response(code)
            code,_=client.rcpt(envelope.recipient)
            if code not in (250,251):return response(code)
            # Any disconnect/timeout once DATA starts is conservatively uncertain:
            # never resend automatically just because the final response was lost.
            data_started=True
            code,_=client.data(raw)
            if code==250:return result('submitted','smtp_submission_accepted',code)
            return response(code)
        except ssl.SSLCertVerificationError:
            return result('uncertain' if data_started else 'rejected','tls_verification_failed')
        except smtplib.SMTPAuthenticationError as error:
            return result('deferred' if 400<=error.smtp_code<500 else 'rejected','authentication_failed',error.smtp_code)
        except smtplib.SMTPResponseException as error:
            return response(error.smtp_code)
        except (OSError,smtplib.SMTPException):
            return result('uncertain' if data_started else 'deferred','smtp_connection_outcome_unknown' if data_started else 'smtp_connection_unavailable')
        except UnicodeError:
            return result('rejected','smtp_authentication_encoding_unsupported')
        finally:
            if client is not None:
                try:client.close()
                except (OSError,smtplib.SMTPException):pass
