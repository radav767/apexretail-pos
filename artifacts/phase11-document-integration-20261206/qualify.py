"""Run only inspected synthetic warning/recovery fixtures as unprivileged app role."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
from uuid import uuid4
repo=Path(__file__).resolve().parents[2]
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text())
assert state['synthetic_only'] and state['port']==55449 and state['database']=='apexretail_phase7c_test_phase7e' and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8'
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
url=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55449'
env={'PATH':'/usr/bin:/bin','HOME':'/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-home','TMPDIR':'/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-home','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'APP_ENV':'test','JWT_SECRET':'synthetic-mail-worker-tests-'+uuid4().hex,'DATABASE_URL':url,'APEX_PHASE7D_TEST_DATABASE_URL':url,'BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled'}
selected=['test_phase11_dispatch_document.py','test_phase11_dispatch_document_api.py','test_phase11_media_monochrome.py','test_phase11_media_monochrome_api.py','test_phase11_business_documents.py']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],python,'-m','pytest','-p','no:cacheprovider','-q',*[str(repo/'backend/tests'/p) for p in selected]]
result=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
log=Path(__file__).with_name('evidence-tests.log');log.write_text(result.stdout);print(result.stdout);raise SystemExit(result.returncode)
