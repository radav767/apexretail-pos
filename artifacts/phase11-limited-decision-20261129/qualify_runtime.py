"""Actual restricted-principal regression with production defaults; synthetic DB only."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
candidate=json.loads(Path('/tmp/phase11-finite-candidate-state.json').read_text())
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['port']==55445 and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
source=Path(candidate['source']);Path(candidate['root']).chmod(0o755)
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
py=plan['python'];assert hashlib.sha256(Path(py).read_bytes()).hexdigest()==plan['python_sha256']
url=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':state['app_home'],'TMPDIR':state['app_home'],'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'production','JWT_SECRET':'synthetic-final-production-mode-fixture-secret-not-live','DATABASE_URL':url,'APEX_PHASE7D_TEST_DATABASE_URL':url,'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled'}
tests=['user_sessions','remembered_sessions','identity_boundaries','sale_replay','stock_replay','financial_replay','procurement','durable_counts','reconciliation_exports','document_media','document_outputs','document_retention','auth_capabilities','offline_lease','tax_credit_refunds']
transactions=sys.argv[1:]==['--transactions-only']
assert not sys.argv[1:] or transactions,'Unexpected qualification selection'
if transactions:tests=['shift_commands','refund_replay']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],py,'-m','pytest','-p','no:cacheprovider','-q',*['tests/test_phase11_'+name+'.py' for name in tests]]
out=repo/'artifacts/phase11-limited-decision-20261129'/('transactions-production-mode.log' if transactions else 'runtime-production-mode.log')
with out.open('x') as f:r=subprocess.run(command,cwd=source/'backend',stdout=f,stderr=subprocess.STDOUT)
print(json.dumps({'candidate':candidate['commit'],'app_env':'production','optional_modes':'disabled','actual_os_uid':65534,'actual_db_user':'apex_user','result':r.returncode,'log':str(out),'synthetic_only':True}));raise SystemExit(r.returncode)
