"""Isolated local-protocol/OS-adapter fixtures, never printer hardware acceptance."""
import base64,hashlib,http.client,io,json,os,sqlite3,ssl,subprocess,tempfile,threading,unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from desktop_bridge.security import Profile,Denied,initialize,load_profile,validate_sddl
from desktop_bridge.journal import Journal,Conflict
from desktop_bridge.service import Bridge
from desktop_bridge.spoolers import queue_id,CupsSpooler,WindowsSpooler,Unavailable,Uncertain
from desktop_bridge.__main__ import server

ORIGIN='https://pos.apexpos.cloud';PAIR='P'*43;TOKEN='G'*43;RAW=b'\x1b@SYNTHETIC RECEIPT\n'
class CloudFixture:
    def __init__(self,profile):self.profile=profile;self.purpose='print';self.calls=[];self.fail_at=None;self.job=str(uuid4());self.ends=(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat();self.alter={}
    def redeem(self,data):
        self.calls.append(dict(data))
        if self.fail_at==len(self.calls):raise Denied('synthetic current-role revocation')
        p=self.profile
        return {'contract_version':'desktop-print-authority-v1','grant_id':data['grant_id'],'attempt_id':data['attempt_id'],'purpose':self.purpose,'company_id':p.company_id,'branch_id':p.branch_id,'device_id':p.device_id,'assignment_revision':p.assignment_revision,'pairing_id':p.pairing_id,'origin':data['origin'],'job_id':self.job if self.purpose=='print' else None,'claim_hash':'c'*64 if self.purpose=='print' else None,'payload_hash':'d'*64 if self.purpose=='print' else None,'output_sha256':hashlib.sha256(RAW).hexdigest() if self.purpose=='print' else None,'output_bytes':len(RAW) if self.purpose=='print' else None,'printer_id':queue_id('Synthetic_80') if self.purpose=='print' else None,'expires_at':self.ends,'physical_output_confirmed':False,**self.alter}
class SpoolFixture:
    def __init__(self):self.calls=[];self.uncertain=False
    def enumerate(self):return [{'id':queue_id('Synthetic_80'),'name':'Synthetic_80','spooler':'fixture','device_status':'unknown'},{'id':queue_id('Not_approved'),'name':'Not_approved','spooler':'fixture','device_status':'unknown'}]
    def submit(self,name,raw,job):
        self.calls.append((name,raw,job))
        if self.uncertain:raise Uncertain('synthetic lost OS response')
        return 'synthetic-spool:1'

class LocalBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='phase11-desktop-unit-');self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);state=self.root/'state';state.mkdir(mode=0o700)
        self.profile=Profile(self.root,*(str(uuid4()) for _ in range(3)),1,str(uuid4()),hashlib.sha256(PAIR.encode()).hexdigest(),(ORIGIN,),ORIGIN,('Synthetic_80',),17443,self.root/'local.crt',self.root/'local.key',state)
        self.journal=Journal(state/'bridge.sqlite3');self.addCleanup(self.journal.close);self.cloud=CloudFixture(self.profile);self.spool=SpoolFixture();self.bridge=Bridge(self.profile,self.journal,self.spool,self.cloud);self.body={'grant_id':str(uuid4()),'token':TOKEN,'printer_id':queue_id('Synthetic_80'),'raw_data_base64':base64.b64encode(RAW).decode()}
    def test_exact_lost_response_and_concurrent_calls_submit_original_bytes_once(self):
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:self.bridge.execute('/print',self.body,ORIGIN),range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(results[0]['status'],'submitted');self.assertFalse(results[0]['physical_output_confirmed']);self.assertEqual(self.spool.calls,[('Synthetic_80',RAW,self.cloud.job)]);self.assertEqual(len({c['attempt_id'] for c in self.cloud.calls}),1)
        self.assertTrue(all(set(call)=={'contract_version','grant_id','token','pairing_id','origin','attempt_id'} for call in self.cloud.calls))
    def test_context_origin_pairing_queue_and_opaque_grant_reject_before_spooling(self):
        self.bridge.authenticate(ORIGIN,'127.0.0.1:17443','Bearer '+PAIR)
        for origin,host,key in [('https://evil.invalid','127.0.0.1:17443',PAIR),(ORIGIN,'localhost:17443',PAIR),(ORIGIN,'127.0.0.1:17443','X'*43)]:
            with self.assertRaises(Denied):self.bridge.authenticate(origin,host,'Bearer '+key)
        for field,value in [('company_id',str(uuid4())),('device_id',str(uuid4())),('assignment_revision',2),('physical_output_confirmed',True),('output_sha256','0'*64),('printer_id',queue_id('other'))]:
            self.cloud.alter={field:value}
            with self.assertRaises(Denied):self.bridge.execute('/print',self.body,ORIGIN)
        self.cloud.alter={}
        with self.assertRaises(Denied):self.bridge.execute('/print',{**self.body,'access_token':'forbidden-cloud-bearer'},ORIGIN)
        with self.assertRaises(Denied):self.bridge.execute('/print',{**self.body,'token':'ey.fake.cloud.jwt'},ORIGIN)
        self.assertEqual(self.spool.calls,[])
    def test_current_revocation_after_durable_reservation_prevents_OS_and_no_auto_retry(self):
        self.cloud.fail_at=2
        with self.assertRaises(Denied):self.bridge.execute('/print',self.body,ORIGIN)
        self.assertEqual(self.spool.calls,[]);self.cloud.fail_at=None
        result=self.bridge.execute('/print',self.body,ORIGIN);self.assertEqual(result['status'],'not_submitted');self.assertEqual(self.spool.calls,[])
    def test_OS_uncertainty_and_restart_retain_original_attempt_without_reprint(self):
        self.spool.uncertain=True
        with self.assertRaises(Uncertain):self.bridge.execute('/print',self.body,ORIGIN)
        self.journal.close();restarted=Journal(self.profile.state/'bridge.sqlite3');self.addCleanup(restarted.close);bridge=Bridge(self.profile,restarted,self.spool,self.cloud)
        result=bridge.execute('/print',self.body,ORIGIN);self.assertEqual(result['status'],'uncertain');self.assertEqual(len(self.spool.calls),1)
    def test_crash_in_submitting_is_uncertain_and_unknown_database_is_not_modified(self):
        self.cloud.fail_at=2
        with self.assertRaises(Denied):self.bridge.execute('/print',self.body,ORIGIN)
        with self.journal.connect() as db:
            # Fault fixture only: emulate a persisted in-progress OS boundary.
            db.execute("UPDATE attempts SET state='submitting'")
        self.journal.close();restarted=Journal(self.profile.state/'bridge.sqlite3');self.addCleanup(restarted.close)
        with restarted.connect() as db:self.assertEqual(db.execute('SELECT state FROM attempts').fetchone()[0],'uncertain')
        unknown=self.profile.state/'original-offline.sqlite3'
        with sqlite3.connect(unknown) as db:db.execute('CREATE TABLE original_queue(id INTEGER)');db.execute('INSERT INTO original_queue VALUES(7)')
        unknown.chmod(0o600);before=unknown.read_bytes()
        with self.assertRaises(Conflict):Journal(unknown)
        self.assertEqual(unknown.read_bytes(),before)
    def test_saved_bytes_are_immutable_and_second_worker_cannot_steal_journal(self):
        result=self.bridge.execute('/print',self.body,ORIGIN)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.journal.connect() as db:db.execute("UPDATE attempts SET raw_data=?",(b'changed',))
        with self.assertRaises(Conflict):Journal(self.profile.state/'bridge.sqlite3')
        self.assertEqual(self.journal.original(result['attempt_id']),RAW)
    def test_current_status_recovers_saved_bytes_without_OS_or_rerender(self):
        original=self.bridge.execute('/print',self.body,ORIGIN)
        self.cloud.purpose='status';self.cloud.alter={'job_id':self.cloud.job,'payload_hash':'d'*64}
        body={'grant_id':str(uuid4()),'token':TOKEN}
        recovered=self.bridge.execute('/recover-output',body,ORIGIN)
        self.assertEqual(base64.b64decode(recovered['raw_data_base64']),RAW)
        self.assertEqual(recovered['attempts'][0]['attempt_id'],original['attempt_id']);self.assertEqual(recovered['attempts'][0]['claim_hash'],'c'*64)
        self.assertEqual(recovered['attempts'][0]['status'],'submitted');self.assertEqual(len(self.spool.calls),1)
        self.cloud.alter['payload_hash']='e'*64
        with self.assertRaises(Conflict):self.bridge.execute('/status',{'grant_id':str(uuid4()),'token':TOKEN},ORIGIN)
        self.cloud.alter['payload_hash']='d'*64;self.cloud.fail_at=len(self.cloud.calls)+1
        with self.assertRaises(Denied):self.bridge.execute('/recover-output',body,ORIGIN)
        self.assertEqual(len(self.spool.calls),1)
    def test_new_claim_cannot_change_saved_job_bytes_queue_or_assignment(self):
        self.bridge.execute('/print',self.body,ORIGIN)
        authority=dict(self.cloud.redeem({'grant_id':str(uuid4()),'attempt_id':str(uuid4()),'origin':ORIGIN}))
        authority['claim_hash']='e'*64
        for field,value in [('assignment_revision',2),('pairing_id',str(uuid4())),('printer_id','f'*64),('payload_hash','0'*64)]:
            with self.assertRaises(Conflict):self.journal.reserve({**authority,field:value},RAW,'q'*64)
        with self.assertRaises(Conflict):self.journal.reserve(authority,RAW+b'changed','q'*64)
        receipt,fresh=self.journal.reserve(authority,RAW,'q'*64)
        self.assertTrue(fresh);self.assertEqual(receipt['status'],'reserved')
        # A separately authorized identical-byte new claim is merely reserved;
        # the journal cannot invoke a printer or fabricate a physical receipt.
        self.assertEqual(len(self.spool.calls),1)
    def test_real_enumeration_interface_filters_local_allowlist_and_select_is_not_ready_status(self):
        body={k:self.body[k] for k in ['grant_id','token']};self.cloud.purpose='enumerate';result=self.bridge.execute('/enumerate',body,ORIGIN);self.assertEqual([r['name'] for r in result['printers']],['Synthetic_80']);self.assertEqual(result['printers'][0]['device_status'],'unknown')
        self.cloud.purpose='select';selected=self.bridge.execute('/select',{**body,'printer_id':queue_id('Synthetic_80')},ORIGIN);self.assertEqual(selected['device_status'],'unknown');self.assertEqual(self.spool.calls,[])
    def test_private_initialization_preserves_existing_profile_and_windows_acl_rules(self):
        root=self.root/'new-profile';out=io.StringIO()
        with patch('sys.stdout',out):file=initialize(root,self.profile.company_id,self.profile.branch_id,self.profile.device_id,1)
        self.assertEqual(out.getvalue(),'');self.assertFalse(json.loads(file.read_text())['enabled']);secret=(root/'pairing.secret').read_text().strip();self.assertEqual(hashlib.sha256(secret.encode()).hexdigest(),json.loads(file.read_text())['pairing_sha256'])
        with self.assertRaises(FileExistsError):initialize(root,self.profile.company_id,self.profile.branch_id,self.profile.device_id,1)
        sid='S-1-5-21-1-2-3-1001';validate_sddl('O:'+sid+'D:P(A;;FA;;;'+sid+')(A;;FA;;;SY)(A;;FA;;;BA)',sid)
        for acl in ['O:'+sid+'D:(A;;FA;;;WD)','O:WDD:(A;;FA;;;'+sid+')','O:'+sid+'D:NO_ACCESS_CONTROL']:
            with self.assertRaises(Denied):validate_sddl(acl,sid)
    def test_OS_adapter_uses_fixed_argument_vector_and_unavailable_is_not_success(self):
        cups=CupsSpooler(self.profile.state);cups.lp='/usr/bin/lp';cups.lpstat='/usr/bin/lpstat';calls=[]
        def run(args,**kwargs):calls.append((args,kwargs));return subprocess.CompletedProcess(args,0,b'Synthetic_80\n' if '-e' in args else b'request id is Synthetic_80-7 (1 file(s))\n',b'')
        cups.run=run;self.assertEqual(cups.enumerate()[0]['device_status'],'unknown');self.assertEqual(cups.submit('Synthetic_80',RAW,self.cloud.job),'request id is Synthetic_80-7 (1 file(s))');self.assertEqual(calls[1][0][:7],['/usr/bin/lp','-d','Synthetic_80','-t','ApexPOS '+self.cloud.job,'-o','raw']);self.assertIn('--',calls[1][0]);self.assertNotIn('shell',calls[1][1]);self.assertEqual(list(self.profile.state.glob('apex-print-*')),[])
        with self.assertRaises(Unavailable):cups.submit('-injected',RAW,self.cloud.job)
        cups.run=lambda *a,**k:(_ for _ in ()).throw(subprocess.TimeoutExpired('synthetic enum',5))
        with self.assertRaises(Unavailable):cups.enumerate()
        if os.name!='nt':
            with self.assertRaises(Unavailable):WindowsSpooler(self.profile.state).enumerate()
