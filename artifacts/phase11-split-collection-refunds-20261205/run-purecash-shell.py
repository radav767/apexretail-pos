"""ROOT ONLY: real shell against guarded synthetic55448 API18241; no provider/print."""
import ast,hashlib,json,os,signal,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
assert os.geteuid()==0,'Coordinator executes; no child privileged/DB operations'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;kind=sys.argv[1];assert kind=='chromium';prefix=kind+'-purecash'
private=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());build=json.loads((out/'shell-build-result.json').read_text());source=Path(build['source'])
assert private['synthetic_only'] and private['area']=='pos' and private['port']==55448 and private['database']=='apexretail_phase7c_test_phase7e' and private['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and private['encoding']=='UTF8'
url=urlsplit(private['env']['DATABASE_URL']);query=parse_qs(url.query);assert url.hostname is None and url.username=='apex_user' and url.path=='/'+private['database'] and query['host']==[private['root']] and query['port']==['55448']
assert (str(source).startswith('/tmp/apex-split-collection-shell-source-') or str(source).startswith('/tmp/apex-split-collection-integrated-shell-')) and build['build_results']=={'pos-web':0,'backoffice':0} and build['effective_public_ring_sha256']=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
for path,digest in build['assembled_files'].items():assert hashlib.sha256((source/path).read_bytes()).hexdigest()==digest,'Assembled source drift'
for path,digest in build['artifacts'].items():assert hashlib.sha256((source/path).read_bytes()).hexdigest()==digest,'Built artifact drift'
helper=out/'qualify-db.py';assert hashlib.sha256(helper.read_bytes()).hexdigest()=='18cb416cc3b9ef960628935da1723ef25e787e0fc89aa8f9e28e358b77e7dcf9';nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='action' for t in node.targets):break
 nodes.append(node)
ns={'__file__':str(helper),'__name__':'_reviewed_control'};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns);assert ns['preflight']()['head']=='p11au_split_credit_refunds'
# Reuse only the EXISTING established synthetic signer. Never generate a key,
# use production private material, inline signing values or modify the build ring.
established=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert established['synthetic_only'] and established['port']==55445 and established['root'].startswith('/tmp/apex-phase11-permissions-pg-')
test_home=Path(established['app_home']);assert test_home.resolve().is_relative_to(Path('/tmp'))
key=test_home/'finite-shell-test-key.pem';ring=test_home/'finite-shell-test-ring.json'
assert key.is_file() and ring.is_file() and not key.is_symlink() and not ring.is_symlink(),'Existing synthetic signer is required; no new key will be generated'
assert not (source/'backend/.env').exists() and not Path('/tmp/.env').exists()
with socket.socket() as probe:probe.bind(('127.0.0.1',18241))
# Only this disposable public-source copy becomes readable to the app role.
for path in [source,source/'backend',*list((source/'backend').rglob('*'))]:
 if path.is_dir():path.chmod(0o755)
 elif path.is_file():path.chmod(0o644)
run=Path(tempfile.mkdtemp(prefix='apex-split-collection-shell-run-'));os.chown(run,65534,65534);run.chmod(0o700)
env={**{k:v for k,v in private['env'].items() if k!='ENTITLEMENT_SIGNING_KEY'},'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(test_home),'TMPDIR':str(run),'PYTHONPATH':str(source/'backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'test','SPLIT_COLLECTION_REFUND_MODE':'test','BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','PRODUCT_IMAGE_ROOT':str(run/'synthetic-media'),'ENTITLEMENT_SIGNING_KEY_FILE':str(key),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring),'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-shell-synthetic'}
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:env[name]='disabled'
control=run/'private-control.json';control.write_text(json.dumps({'python':private['python'],'env':env,'synthetic_only':True,'source':str(source),'api_port':18241}));control.chmod(0o600)
api=None
try:
 with (run/'api.log').open('x') as log:api=subprocess.Popen(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18241','--no-access-log'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 for _ in range(150):
  assert api.poll() is None,'Synthetic API exited; inspect protected log only'
  try:
   with urllib.request.urlopen('http://127.0.0.1:18241/api/health',timeout=1) as response:
    if response.status==200:break
  except OSError:time.sleep(.1)
 else:raise AssertionError('Synthetic API startup timed out')
 for suffix in ['-shell.log','-result.json','-receipt-proof.json','-failure.png','-failure-text.txt']:
  path=out/(prefix+suffix)
  if path.exists():
   archive=out/(prefix+'.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+suffix)
   if not archive.exists():archive.write_bytes(path.read_bytes())
   path.unlink()
 with (out/(prefix+'-shell.log')).open('x') as log:r=subprocess.run(['/usr/local/bin/node',str(out/'purecash-shell.mjs')],cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PHASE11_ACCEPTANCE_BROWSER':kind,'PLAYWRIGHT_BROWSERS_PATH':'/tmp/apex-phase11-browser-cache-20261129'},stdout=log,stderr=subprocess.STDOUT,timeout=600)
 result={'scenario':'standalone-purecash-negative','browser':kind,'exit_code':r.returncode,'source':str(source),'script_sha256':hashlib.sha256((out/'purecash-shell.mjs').read_bytes()).hexdigest(),'build_receipt_sha256':hashlib.sha256((out/'shell-build-result.json').read_bytes()).hexdigest(),'database':private['database'],'port':55448,'api_port':18241,'protected_diagnostics':str(run),'synthetic_only':True,'providers_invoked':False,'physical_or_installed_device_acceptance':False,'production_changed':False}
 (out/(prefix+'-execution-result.json')).write_text(json.dumps(result,indent=2)+'\n');assert r.returncode==0,'Inspect bounded synthetic shell log; private raw API diagnostics are not public'
 print('Standalone purecash negative shell passed; unsupported refund remains unavailable')
finally:
 if api is not None and api.poll() is None:
  os.killpg(api.pid,signal.SIGINT)
  try:api.wait(timeout=15)
  except subprocess.TimeoutExpired:os.killpg(api.pid,signal.SIGTERM);api.wait(timeout=5)
