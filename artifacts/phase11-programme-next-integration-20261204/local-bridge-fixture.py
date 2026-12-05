"""Synthetic HTTPS/local journal + REAL isolated API grants; no OS/provider calls."""
import sys,json,os,hashlib,ipaddress,urllib.request
from pathlib import Path
from datetime import datetime,timedelta,timezone
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from desktop_bridge.security import initialize,load_profile
from desktop_bridge.journal import Journal
from desktop_bridge.service import Bridge
from desktop_bridge.__main__ import server
root=Path(sys.argv[1]);assert str(root).startswith('/tmp/apex-phase11-unpriv-home-') and root.is_dir() and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077
target=json.loads((root/'target.json').read_text());profile_file=initialize(root/'profile',target['company'],target['branch'],target['device'],target['revision']);p=json.loads(profile_file.read_text());queue_id=hashlib.sha256(b'SYNTHETIC-OS-BOUNDARY-NO-HARDWARE').hexdigest();p.update(enabled=True,allowed_queues=['SYNTHETIC-NO-HARDWARE'],port=18443);profile_file.write_text(json.dumps(p));profile_file.chmod(0o600)
key=rsa.generate_private_key(public_exponent=65537,key_size=2048);name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Synthetic loopback fixture only')]);now=datetime.now(timezone.utc);cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).sign(key,hashes.SHA256())
for name,raw in [('localhost.key',key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())),('localhost.crt',cert.public_bytes(serialization.Encoding.PEM))]:
 f=root/'profile'/name;f.write_bytes(raw);f.chmod(0o600)
class RealIsolatedAuthority:
 def redeem(self,data):
  # Test-only transport adapter. Exact actual application redemption/state, no
  # fabricated grant result; no production DNS/TLS or provider contact.
  request=urllib.request.Request('http://127.0.0.1:18139/api/printing/desktop/redeem',data=json.dumps(data).encode(),headers={'Content-Type':'application/json'},method='POST')
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  with opener.open(request,timeout=5) as r:assert r.status==200;return json.load(r)
class RecordingOSBoundary:
 def __init__(self):self.calls=[]
 def enumerate(self):return [{'id':queue_id,'name':'SYNTHETIC-NO-HARDWARE','device_status':'unknown'}]
 def submit(self,name,raw,job):
  assert name=='SYNTHETIC-NO-HARDWARE';self.calls.append({'job':job,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)});(root/'os-boundary.json').write_text(json.dumps(self.calls));(root/'os-boundary.json').chmod(0o600);return 'synthetic-spool-'+str(len(self.calls))
profile=load_profile(profile_file);bridge=Bridge(profile,Journal(profile.state/'attempts.sqlite'),RecordingOSBoundary(),RealIsolatedAuthority());http=server(profile,bridge);(root/'ready').write_text('synthetic-only');print('Synthetic local HTTPS fixture ready',flush=True)
try:http.serve_forever(poll_interval=.1)
finally:http.server_close()
