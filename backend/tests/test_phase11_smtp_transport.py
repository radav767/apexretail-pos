"""TLS/uncertainty/PII contracts; fake protocol peer, no socket/provider sends."""
import dataclasses
from datetime import datetime,timezone
import smtplib,ssl,unittest
from uuid import UUID
from app.communications.smtp_transport import SMTPConfig,Envelope,SMTPTransport,render

class Peer:
    def __init__(self):
        self.events=[];self.closed=False;self.fail_at=None;self.failure=TimeoutError('fixture secret recipient');self.rcpt_code=250;self.data_code=250;self.starttls_available=True
    def event(self,name):
        self.events.append(name)
        if self.fail_at==name:raise self.failure
    def ehlo(self):self.event('ehlo');return 250,b'fixture'
    def has_extn(self,name):return self.starttls_available
    def starttls(self,*,context):self.event('starttls');assert context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname;return 220,b'fixture'
    def login(self,user,password):self.event('login')
    def mail(self,sender):self.event('mail');return 250,b'fixture'
    def rcpt(self,recipient):self.event('rcpt');return self.rcpt_code,b'private recipient detail'
    def data(self,raw):self.event('data');self.raw=raw;return self.data_code,b'private server queue detail'
    def close(self):self.closed=True

class SMTPTransportTests(unittest.TestCase):
    def setUp(self):
        self.config=SMTPConfig('smtp.example.invalid',465,'implicit_tls','sender@example.invalid','fixture-user','fixture-password')
        self.envelope=Envelope(UUID('00000000-0000-4000-8000-000000000001'),datetime(2026,11,29,tzinfo=timezone.utc),'recipient@example.invalid','Synthetic recovery','Synthetic link; no real delivery')
        self.peer=Peer();self.calls=[]
    def factory(self,*args,**kwargs):
        self.calls.append((args,kwargs))
        if 'context' in kwargs:self.assertEqual(kwargs['context'].verify_mode,ssl.CERT_REQUIRED);self.assertTrue(kwargs['context'].check_hostname)
        return self.peer
    def submit(self,config=None):return SMTPTransport(config or self.config,smtp_factory=self.factory,smtps_factory=self.factory).submit(self.envelope,provider_delivery_authorized=True)
    def test_no_authorization_no_network(self):
        transport=SMTPTransport(self.config,smtps_factory=self.factory)
        for value in [False,None,1,'approved']:
            with self.subTest(value=value),self.assertRaises(PermissionError):transport.submit(self.envelope,provider_delivery_authorized=value)
        self.assertEqual(self.calls,[])
    def test_stable_original_bytes_and_message_id_no_delivery_claim(self):
        self.assertEqual(render(self.config,self.envelope),render(self.config,self.envelope))
        result=self.submit();self.assertEqual(result.state,'submitted');self.assertFalse(result.delivered);self.assertIsNone(result.provider_message_id)
        self.assertEqual(self.peer.events,['ehlo','login','mail','rcpt','data']);self.assertTrue(self.peer.closed)
        self.assertIn(result.message_id.encode(),self.peer.raw)
        self.assertNotIn('recipient@example.invalid',repr(result));self.assertNotIn('fixture-password',repr(self.config))
    def test_starttls_precedes_auth_and_is_verified(self):
        result=self.submit(dataclasses.replace(self.config,port=587,security='starttls'))
        self.assertEqual(result.state,'submitted');self.assertEqual(self.peer.events,['ehlo','starttls','ehlo','login','mail','rcpt','data'])
    def test_starttls_required_no_auth_plaintext_fallback(self):
        self.peer.starttls_available=False;result=self.submit(dataclasses.replace(self.config,security='starttls'))
        self.assertEqual(result.reason,'starttls_required');self.assertNotIn('login',self.peer.events);self.assertTrue(self.peer.closed)
    def test_bad_certificate_no_fallback_no_auth(self):
        self.peer.fail_at='starttls';self.peer.failure=ssl.SSLCertVerificationError('fixture cert detail')
        result=self.submit(dataclasses.replace(self.config,security='starttls'));self.assertEqual(result.state,'rejected');self.assertEqual(result.reason,'tls_verification_failed');self.assertNotIn('login',self.peer.events)
    def test_auth_failure_redacted(self):
        self.peer.fail_at='login';self.peer.failure=smtplib.SMTPAuthenticationError(535,b'private password response')
        result=self.submit();self.assertEqual(result.reason,'authentication_failed');self.assertNotIn('private',repr(result));self.assertNotIn('data',self.peer.events)
    def test_temporary_auth_failure_is_not_permanent(self):
        self.peer.fail_at='login';self.peer.failure=smtplib.SMTPAuthenticationError(454,b'fixture temporary failure')
        result=self.submit();self.assertEqual(result.state,'deferred');self.assertEqual(result.smtp_code,454)
    def test_recipient_rejection_never_sends_data(self):
        for code,state in [(450,'deferred'),(550,'rejected')]:
            self.peer=Peer();self.peer.rcpt_code=code;result=self.submit();self.assertEqual(result.state,state);self.assertNotIn('data',self.peer.events)
    def test_before_data_timeout_is_deferred_after_data_is_uncertain(self):
        for point,state in [('mail','deferred'),('rcpt','deferred'),('data','uncertain')]:
            self.peer=Peer();self.peer.fail_at=point;result=self.submit();self.assertEqual(result.state,state);self.assertEqual(len(self.peer.events),len(set(self.peer.events)))
            self.assertNotIn('fixture secret',repr(result));self.assertTrue(self.peer.closed)
    def test_explicit_data_rejection_and_lost_ack_remain_distinct(self):
        for code,state in [(451,'deferred'),(554,'rejected'),(354,'uncertain')]:
            self.peer=Peer();self.peer.data_code=code;self.assertEqual(self.submit().state,state)
        self.peer=Peer();self.peer.fail_at='data';self.peer.failure=smtplib.SMTPServerDisconnected('private response');self.assertEqual(self.submit().state,'uncertain')
    def test_close_error_does_not_erase_positive_submission_ack(self):
        self.peer.close=lambda:(_ for _ in ()).throw(OSError('fixture close'))
        self.assertEqual(self.submit().state,'submitted')
    def test_injection_resources_and_naive_dates_rejected_before_connect(self):
        for name,value in [('recipient','x@example.invalid\r\nBcc: other@example.invalid'),('recipient','a@example.invalid,b@example.invalid'),('subject','ok\nBcc: bad'),('text','x'*1048577),('created_at',datetime(2026,11,29))]:
            with self.subTest(name=name),self.assertRaises(ValueError):
                SMTPTransport(self.config,smtps_factory=self.factory).submit(dataclasses.replace(self.envelope,**{name:value}),provider_delivery_authorized=True)
        self.assertEqual(self.calls,[])
    def test_config_never_permits_plaintext_or_unbounded_time(self):
        for values in [{'security':'plain'},{'timeout_seconds':11},{'port':True},{'host':'smtp://private@example.invalid'},{'sender':'x@example.invalid\nmalicious'},{'password':''}]:
            with self.subTest(values=list(values)),self.assertRaises(ValueError):dataclasses.replace(self.config,**values)
    def test_malformed_address_errors_remain_generic(self):
        for value in ['private-recipient','private@@example.invalid','@example.invalid']:
            with self.subTest(value=value),self.assertRaises(ValueError) as caught:render(self.config,dataclasses.replace(self.envelope,recipient=value))
            self.assertNotIn(value,str(caught.exception))

if __name__=='__main__':unittest.main()
