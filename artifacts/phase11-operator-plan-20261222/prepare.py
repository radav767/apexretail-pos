"""Fresh component-only workspace; no production build or prior fixture mutation."""
from pathlib import Path
import json,hashlib,shutil,tempfile
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
latest=json.loads((repo/'artifacts/phase11-count-operator-20261222/build-result.json').read_text())
locked=json.loads((repo/'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
root=Path(tempfile.mkdtemp(prefix='phase11-operator-plan-'));source=root/'source';source.mkdir();inputs={}
for name,digest in latest['input_sha256'].items():
 content=(repo/name).read_bytes();assert hashlib.sha256(content).hexdigest()==digest,name
 target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(content);inputs[name]=digest
for app in ['pos-web','backoffice']:
 donor=Path(locked['dependency_copies'][app]['donor']);assert (donor/'package-lock.json').read_bytes()==(source/app/'package-lock.json').read_bytes()
 shutil.copytree(donor/'node_modules',source/app/'node_modules',symlinks=True)
shutil.copy2(out/'fixture.tsx',source/'backoffice/operator-fixture.tsx')
(source/'backoffice/operator-fixture.html').write_text('<html><body><div id="root"></div><script type="module" src="/operator-fixture.tsx"></script></body></html>')
(out/'environment.json').write_text(json.dumps({'source_commit':'cff1b228063d81139165914f2bab89dd19982f43','isolated_source':str(source),'source_input_sha256':inputs,'fixture_sha256':hashlib.sha256((out/'fixture.tsx').read_bytes()).hexdigest(),'scope':'New assembled saved-output file-share/cancel/manual fallback paths; intercepted OS/provider handoffs, synthetic original PDF only, no API mutation'},indent=2)+'\n');print(source)
