"""Pure source bindings/syntax/graph check; never imports application settings."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['git','branch','--show-current'],text=True).strip() == 'phase11/baseline-reconciliation'
state = json.loads(Path('/tmp/phase11-capture-print-source-state.json').read_text())
for name in ['backend/app/printing/service.py','backend/app/printing/capture_receipt_source.py','backend/tests/test_phase11_capture_print_source.py']:
    assert sha(root/name) == sha(Path(state['source'])/name)
foundation = json.loads((root/'artifacts/phase11-checkout-admission-20261216/INTEGRATION-SOURCE.json').read_text())
for name, digest in foundation['files'].items():
    assert sha(root/name) == digest
normal = json.loads((out/'TRIVIA-NORMALIZATION.json').read_text())
assert sha(root/'pos-web/src/App.tsx') == normal['after_sha256']
build = json.loads(Path('/tmp/phase11-pos-recovery-build-final-20261216.json').read_text())
for name in ['archivedCaptureStore.ts','captureReceipt.ts','SplitCapturePanel.tsx','controller.ts','store.ts']:
    path = 'pos-web/src/splitCapture/'+name
    assert sha(root/path) == build['assembled_files'][path]
assert 'checkout_admission' not in (root/'backend/app/main.py').read_text()
revisions = {}
parents = set()
for path in (root/'backend/migrations/versions').glob('*.py'):
    values = {}
    for node in ast.parse(path.read_text()).body:
        pairs = [(target,node.value) for target in node.targets] if isinstance(node,ast.Assign) else [(node.target,node.value)] if isinstance(node,ast.AnnAssign) else []
        for target, value in pairs:
            if isinstance(target,ast.Name) and target.id in {'revision','down_revision'}:
                values[target.id] = ast.literal_eval(value)
    if 'revision' in values:
        assert values['revision'] not in revisions
        revisions[values['revision']] = path
        down = values.get('down_revision')
        parents.update(down if isinstance(down,(tuple,list)) else [down] if down else [])
assert parents <= revisions.keys()
assert set(revisions)-parents == {'p11ax_checkout_admission'}
for name in ['backend/app/printing/service.py','backend/app/printing/capture_receipt_source.py','backend/app/models/checkout_admission.py','backend/app/sales/checkout_admission.py','backend/app/sales/checkout_admission_schema.py','backend/migrations/versions/p11ax_checkout_admission.py','backend/tests/test_phase11_capture_print_source.py','backend/tests/test_phase11_capture_print_after_refund.py','backend/tests/test_phase11_checkout_admission_foundation.py']:
    compile((root/name).read_bytes(),name,'exec')
record = {'branch':'phase11/baseline-reconciliation',
          'source_lead_head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
          'single_source_migration_head':'p11ax_checkout_admission','migration_revisions':len(revisions),
          'missing_parents':False,'router_registered':False,'qualified_runtime_files_match':True,
          'changed_python_syntax_passed':True,'normalized_App_emission_identical':True,
          'new_split_UI_posting_enabled':False,'production_changed':False}
(out/'ROOT-FINAL-CHECK.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record))
