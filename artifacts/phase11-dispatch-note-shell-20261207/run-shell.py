"""Coordinator executes: exact retained synthetic documents cluster and frozen builds."""
import hashlib,json,os,signal,socket,subprocess,tempfile,time,urllib.request,sys
from pathlib import Path
repo=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
kind=sys.argv[1];assert kind in {'chromium','firefox'}
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
receipt=Path('/tmp/phase11-split-collection-shell-build.json');built=json.loads(receipt.read_text());source=Path(built['source'])
binding=json.loads((out/'source-binding.json').read_text());assert hashlib.sha256(receipt.read_bytes()).hexdigest()==binding['build_receipt_sha256']
for name,digest in binding['backend_sha256'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,('Frozen backend source changed',name)
assert built['build_results']=={'pos-web':0,'backoffice':0} and built['production_deployed'] is False
assert built['effective_public_ring_sha256']=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
for name,digest in built['assembled_files'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,('Changed source requires coordinator rebuild',name)
for name,digest in built['artifacts'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,('Changed output bytes',name)
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text())
assert state['synthetic_only'] is True and state['area']=='documents' and state['encoding']=='UTF8' and state['port']==55449 and state['database']=='apexretail_phase7c_test_phase7e' and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8'
sealed=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text())
assert state['python']==plan['python'],'Synthetic interpreter differs from sealed runtime'
assert hashlib.sha256(Path(state['python']).read_bytes()).hexdigest()==plan['python_sha256'],'Synthetic interpreter bytes differ from sealed runtime'
assert not (repo/'backend/.env').exists()
with socket.socket() as probe:assert probe.connect_ex(('127.0.0.1',18139))!=0,'Coordinator must release shared synthetic API port first'
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled'
# This fixture must use its existing dedicated synthetic files only. Do not
# inspect private contents, inherit a deprecated inline key or create a key.
for legacy in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
 assert not env.get(legacy),'Inline/alternate entitlement key material is excluded from this fixture'
 env.pop(legacy,None)
for field in ['ENTITLEMENT_SIGNING_KEY_FILE','ENTITLEMENT_PUBLIC_KEYRING_FILE']:
 keyfile=Path(env[field]);assert keyfile.is_absolute() and keyfile.is_relative_to('/tmp') and keyfile.is_file(),'Existing synthetic key file required under /tmp'
 assert not any(part.is_symlink() for part in [keyfile,*keyfile.parents]),'Synthetic key file path must not traverse symlinks'
 assert keyfile.resolve(strict=True).is_relative_to('/tmp'),'Synthetic key file must remain under /tmp'
env.update(PYTHONPATH=str(repo/'backend'),PYTHONDONTWRITEBYTECODE='1',DISPATCH_MODE='test',SPLIT_CHECKOUT_MODE='disabled',SPLIT_COLLECTION_REFUND_MODE='disabled',COLLECTION_REFUND_MODE='disabled',QUOTATION_PRICING_MODE='disabled',PURCHASE_TERMS_MODE='disabled')
control=Path(tempfile.mkdtemp(prefix='dispatch-note-shell-'));control.chmod(0o700)
private=control/'runtime.json';private.write_text(json.dumps({'python':state['python'],'env':env}));private.chmod(0o600)
preflight=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-c',"import asyncio;from sqlalchemy import text;from app.db.session import engine\nasync def run():\n async with engine.connect() as c:\n  await c.execute(text('SET TRANSACTION READ ONLY'));assert (await c.execute(text('SHOW transaction_read_only'))).scalar_one()=='on';head=(await c.execute(text('SELECT version_num FROM alembic_version'))).scalar_one();assert head in {'p11as_document_mail','p11at_print_bridge_grants'},head;print('Read-only synthetic schema compatible:',head)\n await engine.dispose()\nasyncio.run(run())"]
checked=subprocess.run(preflight,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);assert checked.returncode==0,checked.stdout+checked.stderr
stamp=os.urandom(6).hex();(out/(kind+'-preflight-'+stamp+'.log')).write_text(checked.stdout+checked.stderr)
api=None
try:
 with (control/'api.log').open('x') as log:api=subprocess.Popen(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18139','--no-access-log'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 for _ in range(150):
  assert api.poll() is None,'Synthetic API exited; inspect protected fixture log'
  try:
   with urllib.request.urlopen('http://127.0.0.1:18139/api/health',timeout=1) as response:
    if response.status==200:break
  except OSError:time.sleep(.1)
 else:raise AssertionError('Synthetic API startup timeout')
 with (out/(kind+'-shell-'+stamp+'.log')).open('x') as log:result=subprocess.run(['node',str(out/'shell.mjs')],cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PHASE11_ACCEPTANCE_BROWSER':kind,'PHASE11_FIXTURE_PRIVATE':str(private),'PHASE11_RUN_ID':stamp,'PLAYWRIGHT_BROWSERS_PATH':'/tmp/apex-phase11-browser-cache-20261129'},stdout=log,stderr=subprocess.STDOUT,timeout=600)
 assert result.returncode==0,'Inspect unique synthetic browser log'
 print(json.dumps({'synthetic_only':True,'shell_passed':True,'run':stamp,'production_changed':False}))
finally:
 if api is not None and api.poll() is None:
  os.killpg(api.pid,signal.SIGINT)
  try:api.wait(timeout=15)
  except subprocess.TimeoutExpired:os.killpg(api.pid,signal.SIGTERM);api.wait(timeout=5)
