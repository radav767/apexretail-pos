"""Loopback-only HTTPS asset/API gateway. No variable upstream or external fallback."""
import json,ssl,http.client,re,sys
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,unquote
root=Path(sys.argv[1]).resolve();identity=json.loads((root/'identity.json').read_text());assert root.name==identity['environment_id']
assets={}
for app in ['pos-web','backoffice']:
 dist=root/'source'/app/'dist'
 for path in dist.rglob('*'):
  if not path.is_file() or path.name=='index.html':continue
  key=('/pos/' if app=='pos-web' else '/')+str(path.relative_to(dist))
  assets[key]=path
blocked_prefixes=('/api/platform','/api/fiscal','/api/checkout-admission','/api/financial-activation')
allowed_write_prefixes=('/api/auth/','/api/devices/','/api/employees/','/api/settings/','/api/products','/api/customers')
workflow_writes=re.compile(r'^/api/inventory/workflows/(?:counts(?:/[0-9a-f-]{36}/(?:measure|submit|recount|reject|approve))?|templates|designs|media|media-monochrome|documents|outputs|commands/[0-9a-f-]{36}/cancel)$')
class Handler(BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def log_message(self,*args):pass
 def send(self,status,body=b'',mime='text/plain; charset=utf-8',headers=()):
  self.close_connection=True;self.send_response(status);self.send_header('Connection','close');self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Apex-Operator-Environment',root.name);self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Robots-Tag','noindex, nofollow');self.send_header('Referrer-Policy','no-referrer')
  self.send_header('Content-Security-Policy',"default-src 'self'; connect-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; worker-src 'self' blob:; frame-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'")
  for k,v in headers:self.send_header(k,v)
  self.end_headers()
  if self.command!='HEAD':self.wfile.write(body)
 def handle_request(self):
  if self.headers.get('Host')!='localhost:18443':return self.send(421,b'Staging host required')
  url=urlsplit(self.path)
  if url.scheme or url.netloc or any(part=='..' for part in unquote(url.path).split('/')):return self.send(400,b'Unsupported path')
  path=url.path
  if path.startswith('/api/'):
   if path.startswith(blocked_prefixes):return self.send(403,b'Operator scope excludes this endpoint')
   if self.command not in ['GET','HEAD','OPTIONS']:
    allowed=path.startswith(allowed_write_prefixes) or bool(workflow_writes.fullmatch(path)) or path=='/api/shifts/open' or bool(re.fullmatch(r'/api/shifts/[0-9a-f-]{36}/close',path))
    if not allowed or any(term in path for term in ['/forgot-password','/reset-password','/document-mail','/delivery/','/paynow','/fiscal']):return self.send(403,b'Financial/provider/unsupported operation blocked in operator environment')
   size=int(self.headers.get('Content-Length','0'))
   if size>3_000_000:return self.send(413,b'Bounded operator request required')
   body=self.rfile.read(size) if size else None
   headers={k:v for k,v in self.headers.items() if k.lower() not in ['host','connection','transfer-encoding','proxy-authorization','proxy-connection']};headers['Host']='localhost:18443';headers['X-Forwarded-Proto']='https'
   try:
    upstream=http.client.HTTPConnection('127.0.0.1',18445,timeout=30)
    upstream.request(self.command,self.path,body,headers);response=upstream.getresponse();data=response.read(16_000_001)
    if len(data)>16_000_000:return self.send(502,b'Operator response too large')
    forwarded=[]
    for k,v in response.getheaders():
     if k.lower() in ['content-type','content-length','connection','transfer-encoding','server','date','cache-control']:continue
     if k.lower()=='location' and (urlsplit(v).netloc and urlsplit(v).netloc!='localhost:18443' or v.startswith('//')):return self.send(502,b'External redirect blocked')
     forwarded.append((k,v))
    return self.send(response.status,data,response.getheader('Content-Type','application/json'),forwarded)
   except (OSError,http.client.HTTPException):return self.send(502,b'Private candidate API unavailable; no fallback')
   finally:
    if 'upstream' in locals():upstream.close()
  if self.command not in ['GET','HEAD']:return self.send(405,b'Static request only')
  if path=='/operator-status':return self.send(200,json.dumps({'environment':root.name,'source':identity['source_commit'],'staging_only':True,'financial_provider_modes':'disabled','pos':'/pos/','backoffice':'/'}).encode(),'application/json')
  if path in ['/pos','/pos/','/pos/index.html']:file=root/'source/pos-web/dist/index.html'
  elif path in ['/','/index.html']:file=root/'source/backoffice/dist/index.html'
  else:file=assets.get(path)
  if not file:return self.send(404,b'No external or SPA fallback for unknown paths')
  import mimetypes
  return self.send(200,file.read_bytes(),mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
 do_GET=do_HEAD=do_POST=do_PUT=do_PATCH=do_DELETE=do_OPTIONS=handle_request
server=ThreadingHTTPServer(('127.0.0.1',18443),Handler)
context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(root/'private/localhost.pem',root/'private/localhost.key');server.socket=context.wrap_socket(server.socket,server_side=True);server.serve_forever()
