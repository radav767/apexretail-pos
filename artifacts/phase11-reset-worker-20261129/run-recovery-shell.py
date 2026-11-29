"""Actual BO/API/TLS synthetic acceptance; no production credentials/providers."""
import hashlib,json,os,shutil,signal,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from cryptography.fernet import Fernet
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'backend'));sys.path.insert(0,str(repo/'backend/tests'))
from test_phase11_smtp_tls import LoopbackSMTPTests
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['database']=='apexretail_phase7c_test_phase7e' and state['port']==55445 and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
root=Path(tempfile.mkdtemp(prefix='recovery-shell-',dir=state['app_home']));os.chown(root,65534,65534);root.chmod(0o700)
fixture=LoopbackSMTPTests();fixture.setUp();public=root/'fixture-ca.pem';shutil.copyfile(fixture.ca,public);os.chown(public,65534,65534);public.chmod(0o600)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':state['app_home'],'TMPDIR':str(root),'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'APP_ENV':'production','JWT_SECRET':'synthetic-recovery-shell-only-not-production-'+os.urandom(16).hex(),'DATABASE_URL':f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445','BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','BUSINESS_EMAIL_MODE':'smtp','BUSINESS_EMAIL_KEY':Fernet.generate_key().decode(),'BUSINESS_EMAIL_SMTP_HOST':'127.0.0.1','BUSINESS_EMAIL_SMTP_PORT':str(fixture.server.server_address[1]),'BUSINESS_EMAIL_SMTP_USERNAME':'fixture-user','BUSINESS_EMAIL_SMTP_PASSWORD':'fixture-password','BUSINESS_EMAIL_SENDER':'sender@example.invalid','BUSINESS_EMAIL_SMTP_SECURITY':'implicit_tls','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','SMTP_FIXTURE_CA':str(public),'PRODUCT_IMAGE_ROOT':str(root/'synthetic-media'),'ENTITLEMENT_SIGNING_KEY_FILE':str(Path(state['app_home'])/'finite-shell-test-key.pem'),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(Path(state['app_home'])/'finite-shell-test-ring.json'),'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-shell-synthetic'}
control=Path('/tmp/phase11-reset-shell-state.json');control.write_text(json.dumps({'python':python,'env':env}));control.chmod(0o600)
api=None
try:
    with (root/'synthetic-api.log').open('x') as log:
        api=subprocess.Popen(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],python,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18135','--no-access-log'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(150):
        assert api.poll() is None,'Synthetic API exited; private log only'
        try:
            with urllib.request.urlopen('http://127.0.0.1:18135/api/health',timeout=1) as response:
                if response.status==200:break
        except OSError:time.sleep(.1)
    else:raise AssertionError('Synthetic API startup timeout')
    with Path(__file__).with_name('recovery-shell.log').open('x') as log:
        result=subprocess.run(['node',str(Path(__file__).with_name('recovery-shell.mjs'))],cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},stdout=log,stderr=subprocess.STDOUT,timeout=120)
    assert result.returncode==0,'Inspect bounded synthetic browser log'
    assert len(fixture.server.messages)==1
    summary={'synthetic_only':True,'real_provider_or_customer_messages':False,'actual_loopback_TLS_message_count':1,'submitted_raw_message_sha256':hashlib.sha256(fixture.server.messages[0]).hexdigest(),'production_changes':False,'synthetic_api_log_retained_private':str(root/'synthetic-api.log')}
    Path(__file__).with_name('recovery-shell-transport-proof.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
finally:
    if api is not None and api.poll() is None:
        os.killpg(api.pid,signal.SIGINT)
        try:api.wait(timeout=15)
        except subprocess.TimeoutExpired:os.killpg(api.pid,signal.SIGTERM);api.wait(timeout=5)
    fixture.doCleanups()
