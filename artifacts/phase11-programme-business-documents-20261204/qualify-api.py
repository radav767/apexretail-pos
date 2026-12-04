"""Dedicated UTF8 synthetic source copy; genuine lead guard, no providers."""
from pathlib import Path
import json,subprocess,shutil,tempfile,hashlib,sys
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8' and state['database']=='apexretail_phase7c_test_phase7e'
root=Path(tempfile.mkdtemp(prefix='apex-phase11-business-doc-runtime-'));root.chmod(0o755);shutil.copytree(repo/'backend',root/'backend',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache'))
guards=['backend/app/auth/current_session.py','backend/app/inventory/command_policy.py','backend/app/workflows/core.py'];hashes={}
for name in guards:
    raw=subprocess.check_output(['git','show','ec9b7e9:'+name],cwd=repo);(root/name).write_bytes(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
for name in ['backoffice/src/pages/workflowCommands.ts','backoffice/src/pages/StockWorkflowPanel.tsx']:
    target=root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(repo/name,target)
subprocess.run(['patch','-p1','--input',str(out/'shared-wiring.patch')],cwd=root,check=True,capture_output=True)
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled';env['PYTHONPATH']=str(root/'backend')+':'+str(root/'backend/tests');env['APEX_PHASE7C_TEST_DATABASE_URL']=env['DATABASE_URL'];env['PYTHONDONTWRITEBYTECODE']='1'
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(root/'backend/tests/test_phase11_business_documents.py')]
collection=sys.argv[1:]==['--collection-only'];race=sys.argv[1:]==['--race-only'];recovery=sys.argv[1:]==['--recovery-only'];assert not sys.argv[1:] or collection or race or recovery
if collection:command+=['-k','original_collected_credit_note']
if race:command+=['-k','independent_invoice_copy_and_stock_refund']
if recovery:command+=['-k','generic_recovery_cancel']
r=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},cwd=root,capture_output=True,text=True);(out/('collection-tests.log' if collection else 'stock-race-tests.log' if race else 'recovery-tests.log' if recovery else 'api-tests.log')).write_text(r.stdout+r.stderr);(out/'guard-prerequisite.json').write_text(json.dumps({'commit':'ec9b7e9','source_extraction_only':True,'sha256':hashes,'runtime_copy':str(root)},indent=2)+'\n');print(r.stdout+r.stderr);raise SystemExit(r.returncode)
