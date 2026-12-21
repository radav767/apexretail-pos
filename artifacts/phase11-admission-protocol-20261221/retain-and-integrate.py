"""Retain candidate work; import ONLY the qualified unwired protocol reader."""
import hashlib, json, shutil
from pathlib import Path

repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert not (out/'IMPORT.json').exists()
inputs = [
    ('admission',Path('/tmp/apexpos-admission-v2-20261217'),'HANDOFF-COMMAND-ATTRIBUTION-20261221.json'),
    ('ingress',Path('/tmp/apexpos-ingress-v2-20261217'),'HANDOFF-20261221.json'),
    ('protocol',Path('/tmp/apexpos-profile-binding-20261221'),'HANDOFF-REVIEW-20261221.json'),
    ('http',Path('/tmp/apexpos-admission-http-20261221'),'HANDOFF.json'),
    ('ingress-wiring',Path('/tmp/apexpos-ingress-wiring-20261221'),'HANDOFF.json'),
    ('protected-binding',Path('/tmp/apexpos-protected-binding-20261221'),'HANDOFF.json'),
]
retained = {}
for label,root,name in inputs:
    manifest = root/name
    declared = json.loads(manifest.read_text())['files']
    # Each handoff has an explicit SHA256 map; no discovery/copy of secret files.
    for rel,digest in {**declared,name:sha(manifest)}.items():
        assert not Path(rel).is_absolute() and '..' not in Path(rel).parts
        path = root/rel
        assert path.is_file() and not path.is_symlink() and sha(path) == digest
        target = out/'prepared'/label/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        assert not target.exists()
        shutil.copy2(path,target)
        retained[str(target.relative_to(out))] = digest
pure = json.loads((out/'PURE-SOURCE.json').read_text())
sealed = Path(pure['source'])
imports = {
    'backend/app/core/financial_activation.py':'backend/app/core/financial_activation.py',
    'backend/app/core/checkout_protocol.py':'backend/app/core/checkout_protocol.py',
    'tests/test_checkout_protocol.py':'backend/tests/test_checkout_protocol.py',
}
imported = {}
for rel,destination in imports.items():
    assert sha(sealed/rel) == pure['files'][rel]['sha256']
    target = repo/destination
    if target.exists():
        assert destination == 'backend/app/core/financial_activation.py'
        assert sha(target) == '6d4f9bfa204a6aa561e2ae812194dfea27eb0734ff20e879655761fcd236604d'
    shutil.copy2(sealed/rel,target)
    imported[destination] = sha(target)
assert sha(repo/'backend/app/core/financial_profile.py') == '2cc455b9c927c0659c02246949833619417f470c9c54e0c36e47187a7da5a886'
(out/'IMPORT.json').write_text(json.dumps({'imported':imported,'prepared_files_retained':retained,
    'runtime_wiring':False,'migrations_imported':False,'posting_enabled':False,
    'protected_runner_advanced':False,'release_accepted':False},indent=2)+'\n')
print(json.dumps({'qualified_reader_files_imported':list(imported),
    'prepared_files_retained':len(retained),'posting_enabled':False},sort_keys=True))
