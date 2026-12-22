"""Build only the affected Backoffice; retain the unchanged POS qualification."""
from pathlib import Path
import hashlib,json,subprocess
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
prior=json.loads((repo/'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
state=json.loads((out/'environment.json').read_text());source=Path(state['final_isolated_source'])
inputs={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in prior['input_sha256']}
changed={name:digest for name,digest in inputs.items() if prior['input_sha256'][name]!=digest}
assert list(changed)==['backoffice/src/pages/StockWorkflowPanel.tsx']
for name,digest in inputs.items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,name
ring=Path(prior['public_input']['isolated_path']);assert hashlib.sha256(ring.read_bytes()).hexdigest()==prior['public_input']['sha256']
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':str(source.parent),'VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
with (out/'backoffice-build.log').open('w') as log:r=subprocess.run(['npm','run','build'],cwd=source/'backoffice',env=env,stdout=log,stderr=subprocess.STDOUT)
artifacts={str(p.relative_to(source/'backoffice/dist')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((source/'backoffice/dist').rglob('*')) if p.is_file()} if not r.returncode else {}
result={'source_parent_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'source_overlay_sha256':changed,'input_sha256':inputs,'isolated_source':str(source),'public_input_sha256':prior['public_input']['sha256'],'build_environment':env,'command':['npm','run','build'],'exit_code':r.returncode,'log_sha256':hashlib.sha256((out/'backoffice-build.log').read_bytes()).hexdigest(),'artifact_sha256':artifacts,'artifact_manifest_sha256':hashlib.sha256(json.dumps(artifacts,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'pos_build_repeated':False,'pos_build_evidence':'artifacts/phase11-ordinary-production-build-20261222/build-result.json','production_deployed':False,'full_scope_release_qualified':False}
(out/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');assert not r.returncode,'Inspect isolated Backoffice build log'
print('Changed Backoffice standard build PASS; POS source/imported shared inputs/public/dependencies unchanged, no POS rebuild',flush=True)
