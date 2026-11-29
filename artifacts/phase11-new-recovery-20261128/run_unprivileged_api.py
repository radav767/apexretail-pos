"""Inspected first-party API tests as real unprivileged OS+database principals."""
import hashlib,json,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['port']==55445
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');sealed=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());py=sealed['python'];assert hashlib.sha256(Path(py).read_bytes()).hexdigest()==sealed['python_sha256']
url=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':state['app_home'],'TMPDIR':state['app_home'],'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','JWT_SECRET':'synthetic-private-permission-fixture-secret-not-production','DATABASE_URL':url,'APEX_PHASE7D_TEST_DATABASE_URL':url,'PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests')}
tests=['user_sessions','remembered_sessions','identity_boundaries','sale_replay','stock_replay','financial_replay','procurement','durable_counts','reconciliation_exports','document_media','document_outputs','document_retention','auth_capabilities','offline_lease','tax_credit_refunds']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],py,'-m','pytest','-p','no:cacheprovider','-q',*['tests/test_phase11_'+name+'.py' for name in tests]]
with (Path(state['output'])/'unprivileged-api-tests.log').open('x') as log:result=subprocess.run(command,cwd=repo/'backend',stdout=log,stderr=subprocess.STDOUT)
print(json.dumps({'synthetic_only':True,'os_principal':'nobody','database_principal':'apex_user','exit_code':result.returncode,'log':str(Path(state['output'])/'unprivileged-api-tests.log')}));raise SystemExit(result.returncode)
