"""Verify mandatory SQL state, old-writer denial and unchanged business rows."""
import ast, hashlib, json, os, subprocess
from pathlib import Path
from datetime import datetime, timezone

assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
assert not (out/'mandatory-publication.json').exists(), 'Retain original attempt'
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
assert hashlib.sha256(old.read_bytes()).hexdigest() == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = old.read_text()
controls = {'__file__':str(old),'__name__':'_sticky_controls'}
exec(compile(original[:original.index('# Exact current backend copy')],str(old),'exec'),controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node, ast.FunctionDef) and node.name == 'snapshot':
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(old),'exec'),controls)
database = 'apexretail_phase7c_test_attempts_ba_20261221'
before = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['identity']['all_database_other_clients'] == 0
(out/'sticky-attempt.json').write_text(json.dumps({'started_UTC':datetime.now(timezone.utc).isoformat(),
    'synthetic_only':True,'database':database,'phase':'mandatory-fixture'},indent=2)+'\n')
command = ['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',
    'PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',controls['python'],
    str(out/'provision-synthetic-protocol.py'),'mandatory-fixture']
completed = subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
    capture_output=True,text=True,timeout=60)
(out/'mandatory-publication.log').write_text(completed.stdout+completed.stderr)
assert completed.returncode == 0, 'Retain original failure; no automatic retry'
publication = json.loads(completed.stdout)
after = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['functions'] == after['functions'] and before['ownership'] == after['ownership']
def tables(value):
    return {(row['identity']['schema'],row['identity']['name']):row for row in value['tables']
            if row['identity']['name'] != 'pos_checkout_protocol_activations'}
assert tables(before) == tables(after), 'Business rows must not change during SQL denial/downgrade tests'
publication.update(completed_UTC=datetime.now(timezone.utc).isoformat(),
    owner_downgrade_denied=True,late_writer_without_original_posting_denied=True,
    business_rows_functions_owners_unchanged=True,production_changed=False,
    runtime_writer_or_release_acceptance=False)
(out/'mandatory-publication.json').write_text(json.dumps(publication,indent=2)+'\n')
print(json.dumps(publication,sort_keys=True))
