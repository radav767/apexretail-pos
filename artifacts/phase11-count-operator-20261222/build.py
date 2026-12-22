"""Standard changed Backoffice build; preserve prior immutable build outputs."""
from pathlib import Path
import json,hashlib,subprocess
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads((out/'environment.json').read_text());source=Path(state['isolated_source']);inputs={}
for name in state['input_sha256']:
    expected=(repo/name).read_bytes();assert (source/name).read_bytes()==expected,name;inputs[name]=hashlib.sha256(expected).hexdigest()
ring=Path(state['public_input']['isolated_path']);assert hashlib.sha256(ring.read_bytes()).hexdigest()==state['public_input']['sha256']
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':str(source.parent),'VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
with (out/'backoffice-build.log').open('w') as log:p=subprocess.run(['npm','run','build'],cwd=source/'backoffice',env=env,stdout=log,stderr=subprocess.STDOUT)
artifacts={str(file.relative_to(source/'backoffice/dist')):hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted((source/'backoffice/dist').rglob('*')) if file.is_file()} if not p.returncode else {}
changes=['backoffice/src/pages/CountWorkspace.tsx','backoffice/src/pages/StockWorkflowPanel.tsx','backend/app/workflows/router.py','backend/app/workflows/core.py']
result={'source_parent_commit':state['source_parent_commit'],'source_overlay_sha256':{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in changes},'input_sha256':inputs,'isolated_source':str(source),'command':['npm','run','build'],'environment':env,'public_input_sha256':state['public_input']['sha256'],'exit_code':p.returncode,'artifact_sha256':artifacts,'log_sha256':hashlib.sha256((out/'backoffice-build.log').read_bytes()).hexdigest(),'pos_build_repeated':False,'pos_qualification_reference':'artifacts/phase11-ordinary-production-build-20261222/build-result.json','production_deployed':False,'full_scope_release_qualified':False}
(out/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');assert not p.returncode,'Inspect retained Backoffice log';print('Changed Backoffice standard production-origin build PASS',flush=True)
