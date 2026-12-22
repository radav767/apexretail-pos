"""Fresh ordinary frontend workspace; preserve every prior source/build/check."""
from pathlib import Path
import json,shutil,tempfile,hashlib,subprocess
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
prior=json.loads((repo/'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
root=Path(tempfile.mkdtemp(prefix='phase11-count-operator-'));source=root/'source';source.mkdir();inputs={}
for name in prior['input_sha256']:
    content=(repo/name).read_bytes();target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(content);inputs[name]=hashlib.sha256(content).hexdigest()
for app in ['pos-web','backoffice']:
    donor=Path(prior['dependency_copies'][app]['donor']);assert (donor/'package-lock.json').read_bytes()==(source/app/'package-lock.json').read_bytes()
    shutil.copytree(donor/'node_modules',source/app/'node_modules',symlinks=True)
    for link in (source/app/'node_modules').rglob('*'):
        if link.is_symlink():assert link.resolve().is_relative_to(source/app/'node_modules')
shutil.copy2(out/'fixture.tsx',source/'backoffice/count-fixture.tsx')
(source/'backoffice/count-fixture.html').write_text('<html><body><div id="root"></div><script type="module" src="/count-fixture.tsx"></script></body></html>')
state={'source_parent_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'isolated_source':str(source),'input_sha256':inputs,'dependency_reference':'artifacts/phase11-ordinary-production-build-20261222/build-result.json','public_input':prior['public_input'],'tests_synthetic_only':True,'production_deployed':False}
(out/'environment.json').write_text(json.dumps(state,indent=2)+'\n');print(source)
