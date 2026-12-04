"""Affected transaction regressions after shared current-session/finalization changes."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
from uuid import uuid4
repo=Path(__file__).resolve().parents[2]
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e' and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
url=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445'
env={'PATH':'/usr/bin:/bin','HOME':state['app_home'],'TMPDIR':state['app_home'],'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'APP_ENV':'test','JWT_SECRET':'synthetic-mail-worker-tests-'+uuid4().hex,'DATABASE_URL':url,'APEX_PHASE7D_TEST_DATABASE_URL':url,'BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled'}
selected=['test_phase11_purchase_acceptance.py','test_phase11_invoice_matching.py','test_phase11_return_plans.py','test_phase11_workflow_documents.py','test_phase11_document_outputs.py','test_phase11_supplier_ledger.py','test_phase11_purchase_terms.py','test_phase11_procurement.py','test_phase11_workflow_recovery.py','test_phase11_collection_atomic.py','test_phase11_shift_commands.py','test_phase11_refund_replay.py','test_phase11_tax_credit_refunds.py','test_phase11_purchasing_closeout.py']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],python,'-m','pytest','-p','no:cacheprovider','-q',*[str(repo/'backend/tests'/p) for p in selected]]
result=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
log=Path(__file__).with_name('affected-regressions.log');log.write_text(result.stdout);print(result.stdout);raise SystemExit(result.returncode)
