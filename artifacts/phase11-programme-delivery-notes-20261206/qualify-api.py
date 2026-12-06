"""Lead executes only: own synthetic DB/current shared root plus frozen owned files."""
from pathlib import Path
import json,subprocess,shutil,tempfile,hashlib
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8' and state['database']=='apexretail_phase7c_test_phase7e';assert not (lead/'backend/.env').exists()
root=Path(tempfile.mkdtemp(prefix='apex-phase11-delivery-note-runtime-'));root.chmod(0o755);shutil.copytree(lead/'backend',root/'backend',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','.env','.env.*'))
owned=['backend/app/workflows/dispatch_presentation.py','backend/app/workflows/presentation_service.py','backend/tests/test_phase11_dispatch_document_api.py'];hashes={}
for name in owned:
    raw=(repo/name).read_bytes();(root/name).write_bytes(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
documents=root/'backend/app/workflows/documents.py';value=documents.read_text();assert "'dispatch_transition'" not in value;value=value.replace('\ndef render(template,snapshot):','\nPERMISSIONS["dispatch_transition"]="dispatch_manage"\ndef render(template,snapshot):',1);documents.write_text(value)
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled';env['PYTHONPATH']=str(root/'backend')+':'+str(root/'backend/tests');env['APEX_PHASE7C_TEST_DATABASE_URL']=env['DATABASE_URL'];env['PYTHONDONTWRITEBYTECODE']='1'
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(root/'backend/tests/test_phase11_dispatch_document_api.py')]
r=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},cwd=root,capture_output=True,text=True,timeout=180);(out/'api-tests.log').write_text(r.stdout+r.stderr);(out/'source-binding.json').write_text(json.dumps({'source_root_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=lead,text=True).strip(),'immutable_dispatch_source_commit':'603d430610d73b64f026d24a080e523fc69f0e65','source_overlay_sha256':hashes,'runtime_copy':str(root),'synthetic_only':True},indent=2)+'\n');print(r.stdout+r.stderr);raise SystemExit(r.returncode)
