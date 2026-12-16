"""Import only the reviewed recovery-only App and pinned frontend dependencies."""
import hashlib
import json
import shutil
from pathlib import Path

root = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
proposal = Path('/tmp/apexpos-phase11-programme-docs/artifacts/phase11-pos-capture-readonly-proposal-20261216')
capture = Path('/tmp/apexpos-phase11-programme-split-ui')
area = capture / 'artifacts/phase11-split-capture-20261206'
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(proposal/'HANDOFF.json') == '98fe3e836c8cad1df58d8a5a33169189aae8a34596ac95ce7fad494160c4214a'
handoff = json.loads((proposal/'HANDOFF.json').read_text())
for name, sha in handoff['files'].items():
    assert digest(proposal/name) == sha, name
for name, sha in handoff['root_print_dependencies_sha256'].items():
    assert digest(root/name) == sha, name
assert digest(root/'pos-web/src/App.tsx') == handoff['main_App_base_sha256']
assert not handoff['new_split_posting_enabled']
base = json.loads((proposal/'BASELINE.json').read_text())
assert digest(area/'PANEL-PROPOSAL.json') == base['panel_proposal_sha256']
copies = {'pos-web/src/App.tsx': proposal/'proposal/App.tsx'}
for name, sha in base['dedicated_module_sha256'].items():
    assert digest(capture/name) == sha, name
    copies[name] = capture/name
for name in ['SplitCapturePanel.tsx', 'store.ts']:
    source = 'integration-proposal/'+name
    assert digest(area/source) == base['panel_files'][source]
    copies['pos-web/src/splitCapture/'+name] = area/source
archive_path = area/'ARCHIVE-FRONTEND-SOURCE.json'
assert digest(archive_path) == '7f8d4f578da5d40c6d54d9cf48f91e47f3007e47e33925605afa35290fa0c7d4'
archive = json.loads(archive_path.read_text())
for name, source in archive['copy_targets'].items():
    assert digest(capture/source) == archive['files'][source]
    copies[name] = capture/source
assert len(copies) == 13
assert not (root/'pos-web/src/splitCapture').exists()
assert not (out/'IMPORT.json').exists()
for name, source in copies.items():
    target = root/name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
shutil.copytree(proposal, out/'reviewed-proposal')
(out/'IMPORT.json').write_text(json.dumps({
    'files': {name: digest(root/name) for name in copies},
    'proposal_sha256': digest(proposal/'HANDOFF.json'),
    'archive_manifest_sha256': digest(archive_path),
    'new_split_posting_enabled': False,
    'first_party_acceptance': False,
    'production_changed': False,
}, indent=2)+'\n')
print('Imported 13 pinned recovery-only frontend files; new posting remains disabled')
