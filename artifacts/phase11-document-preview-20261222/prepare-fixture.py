"""Recreate the exact ordinary preview source plus matching installed dependencies."""
from pathlib import Path
import hashlib,json,shutil,subprocess,tempfile
out=Path(__file__).resolve().parent;repo=out.parents[1]
prior=json.loads((repo/'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
root=Path(tempfile.mkdtemp(prefix='phase11-document-preview-replay-'));source=root/'source';source.mkdir()
for name,digest in prior['input_sha256'].items():
    contents=subprocess.check_output(['git','show',prior['source_commit']+':'+name],cwd=repo)
    assert hashlib.sha256(contents).hexdigest()==digest
    dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(contents)
shutil.copy2(out/'StockWorkflowPanel.tested.tsx',source/'backoffice/src/pages/StockWorkflowPanel.tsx')
for app in ['pos-web','backoffice']:
    donor=Path(prior['dependency_copies'][app]['donor'])
    assert (donor/'package-lock.json').read_bytes()==(source/app/'package-lock.json').read_bytes()
    shutil.copytree(donor/'node_modules',source/app/'node_modules',symlinks=True)
shutil.copy2(out/'fixture.tsx',source/'backoffice/fixture.tsx')
(source/'backoffice/ordinary-fixture.html').write_text('<html><body><div id="root"></div><script type="module" src="/fixture.tsx"></script></body></html>')
print(source)
