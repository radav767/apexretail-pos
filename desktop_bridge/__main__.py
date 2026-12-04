"""Explicit local HTTPS server; does not install/start any system service."""
import argparse,json,os,ssl,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .security import load_profile,initialize,Denied
from .journal import Journal,Conflict
from .spoolers import CupsSpooler,WindowsSpooler,Unavailable,Uncertain
from .service import Bridge,HTTPSCloud,MAX_BODY

def handler_for(bridge):
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*args):pass # Never log credentials, payloads or URLs.
        def write(self,status,body):
            raw=json.dumps(body,separators=(',',':')).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Connection','close')
            origin=self.headers.get('Origin','')
            if origin in bridge.profile.origins:
                self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin');self.send_header('Access-Control-Allow-Methods','POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Authorization, Content-Type');self.send_header('Access-Control-Allow-Private-Network','true')
            self.end_headers();self.wfile.write(raw);self.close_connection=True
        def do_OPTIONS(self):
            if self.headers.get('Host')!='127.0.0.1:'+str(bridge.profile.port) or self.headers.get('Origin') not in bridge.profile.origins or self.headers.get('Access-Control-Request-Method')!='POST':self.write(403,{'error':'First-party loopback preflight required'});return
            self.write(200,{'allowed':True})
        def do_GET(self):self.write(405,{'error':'Use an authenticated bounded POST envelope'})
        def setup(self):
            self.request.do_handshake()
            super().setup()
        def do_POST(self):
            try:
                if any(len(self.headers.get_all(key) or [])!=1 for key in ['Host','Origin','Authorization']):raise Denied('Ambiguous local authority headers')
                bridge.authenticate(self.headers.get('Origin',''),self.headers.get('Host',''),self.headers.get('Authorization',''))
                lengths=self.headers.get_all('Content-Length') or []
                if self.headers.get('Transfer-Encoding') or len(lengths)!=1 or not lengths[0].isdigit() or not 1<=int(lengths[0])<=MAX_BODY:raise Denied('A bounded content length is required')
                if self.headers.get_content_type()!='application/json':raise Denied('JSON envelope required')
                raw=self.rfile.read(int(lengths[0]))
                if len(raw)!=int(lengths[0]):raise Denied('Truncated original envelope')
                def unique(pairs):
                    result={}
                    for key,value in pairs:
                        if key in result:raise Denied('Ambiguous original envelope')
                        result[key]=value
                    return result
                def invalid_constant(value):raise Denied('Non-finite envelope value')
                body=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
                self.write(200,bridge.execute(self.path,body,self.headers['Origin']))
            except (Denied,ValueError,UnicodeError):self.write(403,{'error':'Local pairing, original context or current cloud authority was rejected'})
            except Conflict:self.write(409,{'error':'Original attempt differs or needs review; no automatic resubmission'})
            except Uncertain:self.write(409,{'error':'OS submission is unconfirmed; inspect original job before authorized retry','status':'uncertain','physical_output_confirmed':False})
            except Unavailable:self.write(503,{'error':'Current cloud/local spooler unavailable; original job retained'})
            except Exception:self.write(503,{'error':'Bridge could not confirm the original request; retain it for review'})
    return Handler

def server(profile,bridge):
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2
    def no_prompt():raise Denied('Use the approved local key-store/credential setup; no passphrase is read from logs or arguments')
    context.load_cert_chain(profile.cert,profile.key,password=no_prompt)
    class BoundedTLS(ThreadingHTTPServer):
        daemon_threads=True
        def __init__(self,*args):self.slots=threading.BoundedSemaphore(8);super().__init__(*args)
        def get_request(self):
            connection,address=self.socket.accept();connection.settimeout(5)
            return context.wrap_socket(connection,server_side=True,do_handshake_on_connect=False),address
        def process_request(self,request,address):
            if not self.slots.acquire(blocking=False):self.shutdown_request(request);return
            try:super().process_request(request,address)
            except BaseException:self.slots.release();raise
        def process_request_thread(self,request,address):
            try:super().process_request_thread(request,address)
            finally:self.slots.release()
        def handle_error(self,request,address):pass # No request/payload/credential logging.
    return BoundedTLS(('127.0.0.1',profile.port),handler_for(bridge))

def main():
    os.umask(0o077);parser=argparse.ArgumentParser();parser.add_argument('--config');parser.add_argument('--initialize');parser.add_argument('--company');parser.add_argument('--branch');parser.add_argument('--device');parser.add_argument('--assignment',type=int)
    args=parser.parse_args()
    if args.initialize:
        if args.config or not all([args.company,args.branch,args.device,args.assignment]):parser.error('Initialize needs explicit public company/branch/device/revision metadata')
        initialize(args.initialize,args.company,args.branch,args.device,args.assignment);print('Created a disabled protected local profile. Review it and the private pairing file locally; no credential is printed.');return
    if not args.config:parser.error('Use the explicit protected local profile')
    profile=load_profile(args.config);journal=Journal(profile.state/'bridge.sqlite3');spooler=WindowsSpooler(profile.state) if os.name=='nt' else CupsSpooler(profile.state);bridge=Bridge(profile,journal,spooler,HTTPSCloud(profile.backend_origin));service=None
    try:service=server(profile,bridge);print('ApexPOS local HTTPS bridge running on loopback. Hardware output/status is not certified.');service.serve_forever()
    finally:
        if service is not None:service.server_close()
        journal.close()
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception:print('Bridge unavailable. Preserve the protected profile/journal and review local commissioning; no payload or credential is logged.',file=sys.stderr);sys.exit(1)
