"""Disposable runtime/config/process cutover test. No production deployment support."""
import hashlib,json,os,signal,subprocess,tempfile,time,urllib.request,urllib.error,uuid
from pathlib import Path

repo=Path(__file__).resolve().parents[2]
out=Path(__file__).resolve().parent
candidate=json.loads((repo/'artifacts/phase11-limited-decision-20261129/candidate-final.json').read_text())
source=Path(candidate['source'])
assert candidate['commit']=='9983502e671bf1528fdce9a1afb10ca4a18e2ea7' and not candidate['overlay']
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e'
assert state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
plan=json.loads((Path(Path('/tmp/apex-phase11-independent-release-5lrb0b7l/latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
root=Path(tempfile.mkdtemp(prefix='apex-phase11-runtime-cutover-'));root.chmod(0o750);os.chown(root,0,65534)
config=root/'private-config';config.mkdir(mode=0o750);os.chown(config,0,65534)
credential=root/'credentials';credential.mkdir(mode=0o500);os.chown(credential,65534,65534)
home=root/'home';home.mkdir(mode=0o700);os.chown(home,65534,65534)
media=home/'media';media.mkdir(mode=0o700);os.chown(media,65534,65534)
key=credential/'synthetic-entitlement';key.write_bytes(Path('/tmp/apex-phase11-shell-key.pem').read_bytes());key.chmod(0o400);os.chown(key,65534,65534)
ring=root/'synthetic-api-ring.json';ring.write_bytes(Path('/tmp/apex-phase11-shell-keyring.json').read_bytes());ring.chmod(0o444)
db=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445'
settings={'APP_ENV':'production','JWT_SECRET':'synthetic-config-cutover-only-not-production-20261129','DATABASE_URL':db,'BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','ENTITLEMENT_SIGNING_KEY_CREDENTIAL':key.name,'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-shell-synthetic','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring),'PRODUCT_IMAGE_ROOT':str(media)}
dotenv=config/'.env';dotenv.write_text(''.join(f'{k}={v}\n' for k,v in settings.items()));dotenv.chmod(0o640);os.chown(dotenv,0,65534)
current=root/'current';current.symlink_to(source/'backend',target_is_directory=True)
sentinel=root/'owner-only-recovery-sentinel';sentinel.write_text('synthetic; no production recovery data');sentinel.chmod(0o600)
queue=root/'retained-original-request.json'
environment={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(home),'TMPDIR':str(home),'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(current),'CREDENTIALS_DIRECTORY':str(credential)}
base=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in environment.items()],python]
probe=root/'probe.py'
probe.write_text('''import json,os,sys
from pathlib import Path
from app.core.config import Settings
from app.auth.entitlement_keys import load_signing_key,load_public_keyring,EntitlementKeyConfigurationError
s=Settings();assert os.getuid()==65534 and s.app_env=='production'
assert all(getattr(s,k)=='disabled' for k in ['split_checkout_mode','quotation_pricing_mode','business_email_mode','document_delivery_mode'])
assert not s.entitlement_private_key and not s.entitlement_signing_key_file
assert load_signing_key(s) and s.entitlement_active_key_id in load_public_keyring(s).keys
denied=[]
for p,mode in [(Path('.env'),'ab'),(Path(sys.argv[1]),'rb'),(Path(sys.argv[2])/'forbidden-runtime-write','xb')]:
 try:
  with p.open(mode):pass
 except PermissionError:denied.append(True)
 else:raise AssertionError('Protected source/config/recovery path accessible')
p=Path(s.product_image_root)/'synthetic-media-probe';p.write_bytes(b'synthetic-media-only');assert p.read_bytes()==b'synthetic-media-only'
original=os.environ.pop('CREDENTIALS_DIRECTORY')
try:load_signing_key(s)
except EntitlementKeyConfigurationError:pass
else:raise AssertionError('Missing configured credential must fail closed')
os.environ['CREDENTIALS_DIRECTORY']=original
print(json.dumps({'uid':os.getuid(),'protected_path_denials':len(denied),'private_dotenv_load':True,'credential_file_resolution':True,'missing_credential_fails_closed':True,'media_write_read':True,'optional_modes':'disabled'}))
''');probe.chmod(0o444)
with (root/'probe.log').open('x') as log:
    checked=subprocess.run([*base,str(probe),str(sentinel),str(source/'backend')],cwd=config,stdout=log,stderr=subprocess.STDOUT)
assert checked.returncode==0,'Inspect private synthetic probe log: '+str(root)
probe_result=json.loads((root/'probe.log').read_text())
process=None;logs=[];port=18134
def request(path,body=None,token=None,method=None):
    request=urllib.request.Request('http://127.0.0.1:'+str(port)+'/api'+path,data=json.dumps(body).encode() if body is not None else None,method=method or ('POST' if body is not None else 'GET'),headers={'Content-Type':'application/json',**({'Authorization':'Bearer '+token} if token else {})})
    try:
        with urllib.request.urlopen(request,timeout=15) as response:return response.status,json.loads(response.read())
    except urllib.error.HTTPError as error:return error.code,json.loads(error.read())
def ok(path,body=None,token=None,method=None):
    status,value=request(path,body,token,method);assert status==200,(path,status);return value
def start(label):
    global process
    log=(root/(label+'.log')).open('x');logs.append(log)
    process=subprocess.Popen([*base,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=config,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(160):
        assert process.poll() is None,'API startup failed; private log: '+str(root)
        try:
            if request('/health')[0]==200:return
        except (OSError,urllib.error.URLError):pass
        time.sleep(.1)
    raise AssertionError('Synthetic API startup timed out')
def stop():
    global process
    if process is not None and process.poll() is None:
        os.killpg(process.pid,signal.SIGINT)
        try:process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM);process.wait(timeout=5)
    process=None
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
source_hash=digest(source/'backend/app/main.py')
try:
    start('before-cutover')
    password='Synthetic-Cutover-Only-123!';email='runtime-'+str(uuid.uuid4())+'@example.com'
    tenant=ok('/auth/register',{'owner_name':'Synthetic runtime owner','owner_pin':'1234','business_name':'Synthetic runtime cutover','business_type':'Retail','country':'Zimbabwe','phone':'000000000','email':email,'password':password,'confirm_password':password,'base_currency_code':'USD','base_currency_symbol':'$','base_currency_decimal_places':2})
    company=tenant['company']['id'];branch=tenant['branch']['id'];token=tenant['token'];device=tenant['device']['id']
    product=ok('/products',{'company_id':company,'branch_id':branch,'name':'Synthetic cutover stock','selling_price':'12','cost_price':'2','stock_qty':'100','create_request_key':str(uuid.uuid4())},token)
    body={'company_id':company,'branch_id':branch,'device_id':device,'client_sale_id':str(uuid.uuid4()),'payment_method':'cash','amount_received':'20','items':[{'product_id':product['id'],'quantity':'1'}]}
    first=ok('/sales',body,token);receipt=ok(f'/sales/receipt/{company}/{first["id"]}?mark_reprint=false',token=token)
    queue.write_text(json.dumps(body,sort_keys=True));queue.chmod(0o600);queue_hash=digest(queue)
    # A request can be committed while its client response is lost. Retain its exact frame.
    assert ok('/sales',json.loads(queue.read_text()),token)['id']==first['id']
    ok('/auth/logout-all',{},token);assert request('/operations/profile',token=token)[0]==401
    newer_token=ok('/auth/login',{'email':email,'password':password})['token']
    newer_body={**body,'client_sale_id':str(uuid.uuid4())};newer=ok('/sales',newer_body,newer_token)
    # Interrupt after selecting the exact source but before starting its process.
    stop();replacement=root/'next';replacement.symlink_to(source/'backend',target_is_directory=True);os.replace(replacement,current)
    try:request('/health')
    except (OSError,urllib.error.URLError):unavailable=True
    else:raise AssertionError('Synthetic stopped process unexpectedly reachable')
    assert digest(current/'app/main.py')==source_hash
    start('forward-resume')
    assert request('/operations/profile',token=token)[0]==401
    assert request('/sales',body,token)[0]==401
    assert ok('/sales',newer_body,newer_token)['id']==newer['id']
    assert ok(f'/sales/receipt/{company}/{first["id"]}?mark_reprint=false',token=newer_token)==receipt
    assert digest(queue)==queue_hash and digest(current/'app/main.py')==source_hash
    # Both processes used the same private config and existing DB; no backup restore/downgrade.
    result={'synthetic_only':True,'production_changes':False,'candidate':candidate['commit'],'fixture_root':str(root),'probe':probe_result,'process_interrupted_before_restart':unavailable,'forward_resume_same_candidate':True,'newer_sale_exact_replay':True,'revoked_credential_profile_and_replay_401':True,'original_receipt_unchanged':True,'retained_original_queue_sha256':queue_hash,'native_device_queue_acceptance':False,'production_key_used':False,'actual_systemd_credential_mount_qualified':False,'production_service_identity_installed':False,'company':company,'product':product['id'],'sales':[first['id'],newer['id']]}
    (out/'runtime-cutover-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
finally:
    stop()
    for log in logs:log.close()
