"""Correct only overlong synthetic receipt fixture; preserve failed publication."""
import ast,hashlib,json,os,subprocess
from pathlib import Path
from datetime import datetime,timezone
assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11');out = Path(__file__).resolve().parent
assert not (out/'final-guard-attempt.json').exists()
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
assert hashlib.sha256(old.read_bytes()).hexdigest() == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = old.read_text();controls = {'__file__':str(old),'__name__':'_final_guard_controls'}
exec(compile(original[:original.index('# Exact current backend copy')],str(old),'exec'),controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node,ast.FunctionDef) and node.name == 'snapshot':
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(old),'exec'),controls)
database = 'apexretail_phase7c_test_attempts_ba_20261221'
before = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['identity']['all_database_other_clients'] == 0
(out/'final-guard-attempt.json').write_text(json.dumps({'started_UTC':datetime.now(timezone.utc).isoformat(),
    'synthetic_only':True,'existing_mandatory_activation_preserved':True},indent=2)+'\n')
completed = subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',
    'PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',controls['python'],
    str(out/'verify-synthetic-mandatory.py')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
    capture_output=True,text=True,timeout=60)
(out/'final-guard.log').write_text(completed.stdout+completed.stderr)
assert completed.returncode == 0, 'Preserve exact failed fixture and source'
after = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before == after, 'Exact business/evidence/functions/owners snapshot must remain unchanged'
result = json.loads(completed.stdout)
result.update(completed_UTC=datetime.now(timezone.utc).isoformat(),
    all_database_rows_functions_owners_unchanged=True,production_changed=False)
(out/'final-guard-result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,sort_keys=True))
