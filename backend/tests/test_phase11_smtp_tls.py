"""Actual loopback TLS/protocol fixtures; no real recipients or provider actions."""
import base64,ipaddress,os,socketserver,ssl,threading,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from app.communications.smtp_transport import Envelope,SMTPConfig,SMTPTransport,render

class Peer(socketserver.StreamRequestHandler):
    def handle(self):
        server=self.server
        def send(value):self.wfile.write(value+b'\r\n');self.wfile.flush()
        send(b'220 synthetic loopback fixture')
        while True:
            line=self.rfile.readline()
            if not line:return
            verb=line.split(b' ',1)[0].strip().upper()
            if verb==b'EHLO':send(b'250-fixture');send(b'250 AUTH PLAIN')
            elif verb==b'AUTH':
                self.server.authenticated=base64.b64decode(line.split()[2])==b'\x00fixture-user\x00fixture-password'
                send(b'235 fixture authenticated' if server.authenticated else b'535 fixture failed')
            elif verb in (b'MAIL',b'RCPT'):send(b'250 fixture accepted')
            elif verb==b'DATA':
                send(b'354 fixture data');data=[]
                while True:
                    value=self.rfile.readline()
                    if value==b'.\r\n':break
                    if not value:return
                    data.append(value)
                server.messages.append(b''.join(data))
                if server.drop_ack:return
                send(b'250 fixture queued')
            else:send(b'500 fixture unsupported')

class Server(socketserver.TCPServer):
    allow_reuse_address=False
    def __init__(self,context):
        super().__init__(('127.0.0.1',0),Peer);self.context=context;self.messages=[];self.drop_ack=False;self.authenticated=False
    def get_request(self):
        raw,address=super().get_request()
        try:return self.context.wrap_socket(raw,server_side=True),address
        except BaseException:raw.close();raise
    def handle_error(self,request,address):pass  # Expected rejected synthetic TLS handshake.

class LoopbackSMTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(prefix='apex-phase11-smtp-tls-');self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        private=ec.generate_private_key(ec.SECP256R1());name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Synthetic loopback fixture')]);now=datetime.now(timezone.utc)
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(private.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False)
            .add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True).sign(private,hashes.SHA256()))
        self.ca=root/'fixture.pem';self.ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key=root/'fixture-key.pem';key.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));key.chmod(0o600)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(self.ca,key)
        self.server=Server(context);thread=threading.Thread(target=self.server.serve_forever,daemon=True);thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.config=SMTPConfig('127.0.0.1',self.server.server_address[1],'implicit_tls','sender@example.invalid','fixture-user','fixture-password',timeout_seconds=2)
        self.envelope=Envelope(uuid4(),now,'recipient@example.invalid','Synthetic only','No real email or provider delivery')
        make=ssl.create_default_context;self.context_factory=lambda:make(cafile=str(self.ca))
    def test_verified_actual_tls_auth_and_original_message_bytes(self):
        with patch('app.communications.smtp_transport.ssl.create_default_context',self.context_factory):
            result=SMTPTransport(self.config).submit(self.envelope,provider_delivery_authorized=True)
        self.assertEqual(result.state,'submitted');self.assertFalse(result.delivered);self.assertTrue(self.server.authenticated)
        self.assertEqual(self.server.messages,[render(self.config,self.envelope)[1]])
    def test_actual_lost_data_ack_is_uncertain_and_not_retried(self):
        self.server.drop_ack=True
        with patch('app.communications.smtp_transport.ssl.create_default_context',self.context_factory):
            result=SMTPTransport(self.config).submit(self.envelope,provider_delivery_authorized=True)
        self.assertEqual(result.state,'uncertain');self.assertEqual(len(self.server.messages),1);self.assertFalse(result.delivered)
    def test_actual_untrusted_tls_certificate_rejected_without_auth_or_data(self):
        result=SMTPTransport(self.config).submit(self.envelope,provider_delivery_authorized=True)
        self.assertEqual(result.state,'rejected');self.assertEqual(result.reason,'tls_verification_failed')
        self.assertFalse(self.server.authenticated);self.assertEqual(self.server.messages,[])

if __name__=='__main__':unittest.main()
