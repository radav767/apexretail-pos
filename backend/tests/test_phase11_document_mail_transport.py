"""New deterministic PDF MIME and unchanged SMTP phase/uncertainty boundary."""
import unittest,hashlib
from dataclasses import replace
from datetime import datetime,timezone
from email import policy
from email.parser import BytesParser
from uuid import UUID
from app.communications.smtp_transport import SMTPConfig,SMTPTransport,Envelope,render
from app.communications.document_transport import DocumentEnvelope,SMTPDocumentTransport,render_document,endpoint_fingerprint
import test_phase11_smtp_transport as fixtures

class DocumentMailTransportTests(unittest.TestCase):
    def setUp(self):
        self.config=SMTPConfig('smtp.example.invalid',465,'implicit_tls','sender@example.invalid','fixture-user','fixture-password')
        self.pdf=b'%PDF-1.4\nSynthetic immutable original\n%%EOF';self.envelope=DocumentEnvelope(UUID('11111111-1111-4111-8111-111111111111'),datetime(2026,11,30,tzinfo=timezone.utc),UUID('22222222-2222-4222-8222-222222222222'),'recipient@example.invalid','Original business document','Synthetic original copy; not payment or fiscal confirmation.',self.pdf,hashlib.sha256(self.pdf).hexdigest());self.peer=fixtures.Peer();self.calls=[]
    def factory(self,*args,**kwargs):self.calls.append((args,kwargs));return self.peer
    def submit(self,config=None):return SMTPDocumentTransport(config or self.config,smtp_factory=self.factory,smtps_factory=self.factory).submit(self.envelope,provider_delivery_authorized=True)
    def test_exact_original_MIME_attachment_bytes_and_stable_boundary(self):
        first=render_document(self.config,self.envelope);self.assertEqual(first,render_document(self.config,self.envelope));message=BytesParser(policy=policy.default).parsebytes(first[1]);parts=list(message.iter_attachments());self.assertEqual(len(parts),1);self.assertEqual(parts[0].get_payload(decode=True),self.pdf);self.assertEqual(parts[0].get_filename(),'apexpos-document-'+str(self.envelope.output_id)+'.pdf');self.assertEqual(message['Message-ID'],first[0]);self.assertEqual(message['To'],'recipient@example.invalid');self.assertNotIn(b'https://',first[1])
    def test_no_explicit_authorization_no_network(self):
        transport=SMTPDocumentTransport(self.config,smtps_factory=self.factory)
        for value in [False,None,1,'approved']:
            with self.assertRaises(PermissionError):transport.submit(self.envelope,provider_delivery_authorized=value)
        self.assertEqual(self.calls,[])
    def test_submission_is_only_relay_acknowledgement_and_same_payload_hash(self):
        outcome=self.submit();self.assertEqual(outcome.state,'submitted');self.assertEqual(outcome.smtp_code,250);self.assertFalse(outcome.delivered);self.assertIsNone(outcome.provider_message_id);self.assertEqual(outcome.payload_sha256,hashlib.sha256(render_document(self.config,self.envelope)[1]).hexdigest());self.assertEqual(self.peer.raw,render_document(self.config,self.envelope)[1]);self.assertTrue(self.peer.closed)
    def test_DATA_disconnect_is_uncertain_not_resend_success(self):
        self.peer.fail_at='data';result=self.submit();self.assertEqual(result.state,'uncertain');self.assertEqual(result.reason,'smtp_connection_outcome_unknown');self.assertFalse(result.delivered);self.assertEqual(self.peer.events.count('data'),1)
    def test_explicit_rejections_distinguish_temporary_and_permanent(self):
        self.peer.data_code=451;self.assertEqual(self.submit().state,'deferred');self.peer.data_code=554;self.assertEqual(self.submit().state,'rejected')
    def test_invalid_resource_hash_headers_and_identity_fail_before_network(self):
        for change in [{'pdf_sha256':'0'*64},{'pdf':b'not-a-pdf'},{'pdf':b'%PDF-'+b'x'*1_000_000},{'subject':'bad\r\nTo: attacker@example.invalid'},{'recipient':'recipient@example.invalid\nBcc: bad@example.invalid'},{'created_at':datetime(2026,11,30)},{'output_id':'../private'},{'text':'\x00'}]:
            with self.subTest(change=list(change)),self.assertRaises(ValueError):SMTPDocumentTransport(self.config,smtps_factory=self.factory).submit(replace(self.envelope,**change),provider_delivery_authorized=True)
        self.assertEqual(self.calls,[])
    def test_encoded_message_bound_after_base64_is_checked(self):
        with self.assertRaises(ValueError):render_document(replace(self.config,max_message_bytes=1024),replace(self.envelope,pdf=b'%PDF-'+b'x'*1000,pdf_sha256=hashlib.sha256(b'%PDF-'+b'x'*1000).hexdigest()))
    def test_sensitive_envelope_and_config_repr_is_redacted(self):
        self.assertNotIn('recipient@example.invalid',repr(self.envelope));self.assertNotIn('Original business document',repr(self.envelope));self.assertNotIn('Synthetic original',repr(self.envelope));self.assertNotIn('fixture-password',repr(self.config))
    def test_transport_endpoint_fingerprint_detects_rerouting_not_password_rotation(self):
        self.assertEqual(endpoint_fingerprint(self.config),endpoint_fingerprint(replace(self.config,password='fixture-other')));self.assertNotEqual(endpoint_fingerprint(self.config),endpoint_fingerprint(replace(self.config,host='other.example.invalid')))
    def test_existing_plain_reset_bytes_are_unchanged_by_attachment_transport(self):
        old=Envelope(self.envelope.job_id,self.envelope.created_at,self.envelope.recipient,'Synthetic recovery','Synthetic link');expected=render(self.config,old);outcome=SMTPTransport(self.config,smtps_factory=self.factory).submit(old,provider_delivery_authorized=True);self.assertEqual(self.peer.raw,expected[1]);self.assertEqual(outcome.message_id,expected[0]);self.assertEqual(outcome.payload_sha256,hashlib.sha256(expected[1]).hexdigest());self.assertNotIn(b'multipart',expected[1])

import test_phase11_smtp_tls as tls
from unittest.mock import patch
from uuid import uuid4
class DocumentMailLoopbackTests(unittest.TestCase):
    setUp=tls.LoopbackSMTPTests.setUp
    def original(self):
        raw=b'%PDF-1.4\nSynthetic local TLS attachment\n%%EOF'
        return DocumentEnvelope(self.envelope.job_id,self.envelope.created_at,uuid4(),self.envelope.recipient,'Synthetic original document','No real provider, recipient delivery, payment or fiscal confirmation.',raw,hashlib.sha256(raw).hexdigest())
    def test_actual_verified_loopback_TLS_preserves_original_MIME_attachment(self):
        original=self.original()
        with patch('app.communications.smtp_transport.ssl.create_default_context',self.context_factory):outcome=SMTPDocumentTransport(self.config).submit(original,provider_delivery_authorized=True)
        self.assertEqual(outcome.state,'submitted');self.assertFalse(outcome.delivered);self.assertTrue(self.server.authenticated);self.assertEqual(self.server.messages,[render_document(self.config,original)[1]]);parsed=BytesParser(policy=policy.default).parsebytes(self.server.messages[0]);self.assertEqual(next(parsed.iter_attachments()).get_payload(decode=True),original.pdf)
    def test_actual_lost_document_DATA_ack_is_uncertain_without_resend(self):
        original=self.original();self.server.drop_ack=True
        with patch('app.communications.smtp_transport.ssl.create_default_context',self.context_factory):outcome=SMTPDocumentTransport(self.config).submit(original,provider_delivery_authorized=True)
        self.assertEqual(outcome.state,'uncertain');self.assertEqual(len(self.server.messages),1);self.assertFalse(outcome.delivered)
