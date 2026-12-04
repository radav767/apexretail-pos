"""Current cloud authority + protected local state; never autonomous printing."""
import base64,binascii,hashlib,hmac,json,threading,urllib.request,urllib.error,ssl
from uuid import UUID,uuid5
from .journal import Conflict
from .security import Denied
from .spoolers import Unavailable,Uncertain
MAX_BODY=3*1024*1024
MAX_RAW=2*1024*1024
NAMESPACE=UUID('ac5fc01f-370e-4c92-a426-b39a7081db2a')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
class HTTPSCloud:
    def __init__(self,origin):
        self.url=origin+'/api/printing/desktop/redeem';self.client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    def redeem(self,data):
        request=urllib.request.Request(self.url,data=json.dumps(data,separators=(',',':')).encode(),headers={'Content-Type':'application/json','Accept':'application/json'},method='POST')
        try:
            with self.client.open(request,timeout=5) as response:
                if response.status!=200 or response.headers.get_content_type()!='application/json':raise Denied('Current cloud authority was not confirmed')
                raw=response.read(16385)
                if len(raw)>16384:raise Denied('Cloud authority response exceeds resource bound')
                return json.loads(raw)
        except urllib.error.HTTPError:raise Denied('Current cloud authority was rejected; retain the original print job') from None
        except (OSError,ValueError):raise Unavailable('Current cloud authority is unavailable; no local authorization is assumed') from None
class Bridge:
    def __init__(self,profile,journal,spooler,cloud):self.profile,self.journal,self.spooler,self.cloud=profile,journal,spooler,cloud;self.lock=threading.Lock()
    def authenticate(self,origin,host,authorization):
        if host!='127.0.0.1:'+str(self.profile.port) or origin not in self.profile.origins:raise Denied('Exact loopback host and first-party origin required')
        token=authorization.removeprefix('Bearer ') if isinstance(authorization,str) and authorization.startswith('Bearer ') else ''
        if not 43<=len(token)<=120 or not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(),self.profile.pairing_sha256):raise Denied('Local pairing is required')
    def execute(self,path,body,origin):
        if path not in ['/enumerate','/select','/print','/status','/recover-output']:raise Denied('Unknown local operation')
        fields={'grant_id','token'}|({'printer_id'} if path in ['/select','/print'] else set())|({'raw_data_base64'} if path=='/print' else set())
        if not isinstance(body,dict) or set(body)!=fields:raise Denied('Local operation requires its exact bounded v1 envelope')
        try:grant=str(UUID(body['grant_id']))
        except (ValueError,TypeError,AttributeError):raise Denied('Invalid grant identity') from None
        if not isinstance(body['token'],str) or len(body['token'])!=43 or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-' for c in body['token']):raise Denied('Only an opaque one-attempt grant belongs at the local service')
        if path in ['/select','/print'] and (not isinstance(body['printer_id'],str) or len(body['printer_id'])!=64 or any(c not in '0123456789abcdef' for c in body['printer_id'])):raise Denied('Invalid original local queue identity')
        raw=None
        if path=='/print':
            try:raw=base64.b64decode(body['raw_data_base64'],validate=True)
            except (ValueError,binascii.Error,TypeError):raise Denied('Invalid original raw output') from None
            if not 0<len(raw)<=MAX_RAW:raise Denied('Original raw output exceeds resource bound')
        stable={k:v for k,v in body.items() if k not in ['token','raw_data_base64']};stable.update({'operation':path,'origin':origin,'company_id':self.profile.company_id,'branch_id':self.profile.branch_id,'device_id':self.profile.device_id,'assignment_revision':self.profile.assignment_revision,'pairing_id':self.profile.pairing_id,'raw_sha256':hashlib.sha256(raw).hexdigest() if raw is not None else None})
        request_sha=hashlib.sha256(json.dumps(stable,sort_keys=True,separators=(',',':')).encode()).hexdigest();attempt=str(uuid5(NAMESPACE,grant+':'+request_sha))
        redemption={'contract_version':'desktop-print-redeem-v1','grant_id':grant,'token':body['token'],'pairing_id':self.profile.pairing_id,'origin':origin,'attempt_id':attempt}
        def authority():
            data=self.cloud.redeem(redemption)
            expected={'contract_version':'desktop-print-authority-v1','grant_id':grant,'attempt_id':attempt,'purpose':{'/enumerate':'enumerate','/select':'select','/print':'print','/status':'status','/recover-output':'status'}[path],'company_id':self.profile.company_id,'branch_id':self.profile.branch_id,'device_id':self.profile.device_id,'assignment_revision':self.profile.assignment_revision,'pairing_id':self.profile.pairing_id,'origin':origin,'physical_output_confirmed':False}
            if not isinstance(data,dict) or any(type(data.get(k)) is not type(value) or data.get(k)!=value for k,value in expected.items()):raise Denied('Cloud authority belongs to another original context')
            if path=='/print' and (data.get('printer_id')!=body['printer_id'] or data.get('output_sha256')!=stable['raw_sha256'] or type(data.get('output_bytes')) is not int or data['output_bytes']!=len(raw)):raise Denied('Original output bytes/queue differ from current authority')
            return data
        authorized=authority()
        if path in ['/status','/recover-output']:
            try:UUID(authorized['job_id'])
            except (ValueError,TypeError,KeyError):raise Denied('Original status job identity is unavailable') from None
            return self.journal.history(authorized,recover=path=='/recover-output')
        if path=='/enumerate':return {'contract_version':'desktop-print-local-v1','printers':[q for q in self.spooler.enumerate() if q['name'] in self.profile.allowed_queues],'selected_printer_id':self.journal.selected(),'physical_output_confirmed':False}
        queues={q['id']:q for q in self.spooler.enumerate() if q['name'] in self.profile.allowed_queues};printer=queues.get(body['printer_id'])
        if not printer:raise Denied('Only an available locally approved OS queue may be selected')
        if path=='/select':self.journal.select(printer['id']);return {'selected_printer_id':printer['id'],'device_status':'unknown','physical_output_confirmed':False}
        with self.lock:
            receipt,fresh=self.journal.reserve(authorized,raw,request_sha)
            if not fresh:return receipt
            try:
                again=authority()
                if again!=authorized:raise Denied('Current print authority changed before submission')
            except Exception:
                self.journal.state(attempt,'not_submitted');raise
            self.journal.state(attempt,'submitting')
            try:
                # Invoke only original persisted bytes; never regenerate source.
                original=self.journal.original(attempt)
                reference=self.spooler.submit(printer['name'],original,authorized['job_id'])
                self.journal.state(attempt,'submitted',reference)
                return {**receipt,'status':'submitted','spool_reference':reference}
            except Exception:
                self.journal.state(attempt,'uncertain');raise Uncertain('OS delivery is unconfirmed; inspect the original job before an authorized retry') from None
