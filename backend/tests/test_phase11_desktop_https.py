"""Actual isolated TLS loopback boundary; fake cloud/OS, no workstation trust changes."""
import contextlib,hashlib,http.client,io,ipaddress,json,os,socket,ssl,tempfile,threading,unittest,urllib.request,urllib.error
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path
from uuid import uuid4
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from desktop_bridge.security import Profile,initialize,load_profile,Denied
from desktop_bridge.journal import Journal
from desktop_bridge.service import Bridge
from desktop_bridge.__main__ import server
from test_phase11_desktop_bridge import CloudFixture,SpoolFixture,ORIGIN,PAIR,TOKEN

class HTTPSBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='phase11-desktop-https-');self.addCleanup(self.temp.cleanup);root=Path(self.temp.name);state=root/'state';state.mkdir(mode=0o700)
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048);subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Synthetic loopback boundary')]);now=datetime.now(timezone.utc)
        cert=x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(days=1)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True).sign(key,hashes.SHA256())
        certificate=root/'localhost.crt';private=root/'localhost.key';certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM));private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));certificate.chmod(0o600);private.chmod(0o600)
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        self.profile=Profile(root,*(str(uuid4()) for _ in range(3)),1,str(uuid4()),hashlib.sha256(PAIR.encode()).hexdigest(),(ORIGIN,),ORIGIN,('Synthetic_80',),port,certificate,private,state)
        self.journal=Journal(state/'bridge.sqlite3');self.addCleanup(self.journal.close);self.cloud=CloudFixture(self.profile);self.cloud.purpose='enumerate';self.spool=SpoolFixture();self.bridge=Bridge(self.profile,self.journal,self.spool,self.cloud);self.service=server(self.profile,self.bridge);self.thread=threading.Thread(target=self.service.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.stop)
        self.context=ssl.create_default_context(cafile=str(certificate));self.body=json.dumps({'grant_id':str(uuid4()),'token':TOKEN}).encode();self.url=f'https://127.0.0.1:{port}'
    def stop(self):self.service.shutdown();self.service.server_close();self.thread.join(5)
    def request(self,path='/enumerate',method='POST',body=None,headers=None,context=None):
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context or self.context))
        request=urllib.request.Request(self.url+path,data=self.body if body is None else body,method=method,headers={'Origin':ORIGIN,'Authorization':'Bearer '+PAIR,'Content-Type':'application/json',**(headers or {})})
        try:
            with client.open(request,timeout=5) as response:return response.status,response.headers,response.read()
        except urllib.error.HTTPError as response:return response.code,response.headers,response.read()
    def test_actual_TLS_requires_trust_and_exact_origin_host_local_pairing(self):
        self.assertTrue(self.context.check_hostname);self.assertEqual(self.context.verify_mode,ssl.CERT_REQUIRED)
        with self.assertRaises(urllib.error.URLError):self.request(context=ssl.create_default_context())
        for headers in [{'Origin':'https://evil.invalid'},{'Host':'attacker.invalid'},{'Authorization':'Bearer '+'X'*43}]:
            status,_,body=self.request(headers=headers);self.assertEqual(status,403);self.assertNotIn(PAIR.encode(),body);self.assertNotIn(TOKEN.encode(),body)
        self.assertEqual(self.cloud.calls,[]);self.assertEqual(self.spool.calls,[])
        status,headers,body=self.request();self.assertEqual(status,200);self.assertEqual(headers['cache-control'],'no-store');self.assertEqual(headers['Access-Control-Allow-Origin'],ORIGIN);self.assertFalse(json.loads(body)['physical_output_confirmed']);self.assertEqual(len(self.cloud.calls),1);self.assertNotIn(PAIR,json.dumps(self.cloud.calls))
    def test_private_network_preflight_is_origin_limited_and_no_unbounded_or_ambiguous_body(self):
        status,headers,_=self.request(method='OPTIONS',body=b'',headers={'Access-Control-Request-Method':'POST'});self.assertEqual(status,200);self.assertEqual(headers['Access-Control-Allow-Private-Network'],'true');self.assertNotIn('*',headers['Access-Control-Allow-Origin']);self.assertNotIn('Access-Control-Allow-Credentials',headers)
        self.assertEqual(self.request(method='OPTIONS',body=b'',headers={'Origin':'https://evil.invalid','Access-Control-Request-Method':'POST'})[0],403)
        self.assertEqual(self.request(method='GET',body=b'')[0],405)
        self.assertEqual(self.request(body=b'{}',headers={'Content-Length':str(3*1024*1024+1)})[0],403)
        self.assertEqual(self.request(body=b'{"token":"A","token":"B"}')[0],403)
        self.assertEqual(self.request(body=b'NaN')[0],403)
        connection=http.client.HTTPSConnection('127.0.0.1',self.profile.port,context=self.context,timeout=5)
        try:
            connection.request('POST','/enumerate',body=b'{}',headers={'Origin':ORIGIN,'Authorization':'Bearer '+PAIR,'Content-Type':'application/json','Transfer-Encoding':'chunked'},encode_chunked=True);self.assertEqual(connection.getresponse().status,403)
        finally:connection.close()
        self.assertEqual(self.cloud.calls,[]);self.assertEqual(self.spool.calls,[])
