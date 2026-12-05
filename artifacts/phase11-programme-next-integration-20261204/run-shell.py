"""Real shell/local API acceptance; no production settings, DB or delivery."""
import hashlib,json,os,signal,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
browser_kind=sys.argv[1];scenario=sys.argv[2] if len(sys.argv)>2 else 'shell';assert scenario in ['desktop-shell','pos-desktop-shell','business-shell','dispatch-shell'];assert browser_kind in ['chromium','firefox']
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['database']=='apexretail_phase7c_test_phase7e' and state['port']==55445 and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
root=Path(tempfile.mkdtemp(prefix='purchase-review-ui-',dir=state['app_home']));os.chown(root,65534,65534);root.chmod(0o700)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':state['app_home'],'TMPDIR':str(root),'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend'),'APP_ENV':'test','COLLECTION_REFUND_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','DESKTOP_PRINT_MODE':'grant','DISPATCH_MODE':'test','JWT_SECRET':'synthetic-warning-shell-only-'+os.urandom(16).hex(),'DATABASE_URL':f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445','BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','PRODUCT_IMAGE_ROOT':str(root/'synthetic-media'),'ENTITLEMENT_SIGNING_KEY_FILE':str(Path(state['app_home'])/'finite-shell-test-key.pem'),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(Path(state['app_home'])/'finite-shell-test-ring.json'),'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-shell-synthetic'}
control=Path('/tmp/phase11-programme-integration-private-state.json');control.write_text(json.dumps({'python':python,'env':env}));control.chmod(0o600)
api=None
try:
 with (root/'api.log').open('x') as log:api=subprocess.Popen(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18139','--no-access-log'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 for _ in range(150):
  assert api.poll() is None,'Synthetic API exited; inspect protected fixture log'
  try:
   with urllib.request.urlopen('http://127.0.0.1:18139/api/health',timeout=1) as response:
    if response.status==200:break
  except OSError:time.sleep(.1)
 else:raise AssertionError('Synthetic API startup timeout')
 if (out/(browser_kind+'-'+scenario+'.log')).exists():(out/(browser_kind+'-'+scenario+'.log')).rename(out/(browser_kind+'-'+scenario+'-attempt-'+os.urandom(4).hex()+'.log'))
 with (out/(browser_kind+'-'+scenario+'.log')).open('x') as log:r=subprocess.run(['node',str(out/(scenario+'.mjs'))],cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PHASE11_ACCEPTANCE_BROWSER':browser_kind,'PLAYWRIGHT_BROWSERS_PATH':'/tmp/apex-phase11-browser-cache-20261129'},stdout=log,stderr=subprocess.STDOUT,timeout=600)
 assert r.returncode==0,'Inspect bounded synthetic browser log'
 print(json.dumps({'synthetic_only':True,'shell_passed':True,'production_changed':False}))
finally:
 if api is not None and api.poll() is None:
  os.killpg(api.pid,signal.SIGINT)
  try:api.wait(timeout=15)
  except subprocess.TimeoutExpired:os.killpg(api.pid,signal.SIGTERM);api.wait(timeout=5)
