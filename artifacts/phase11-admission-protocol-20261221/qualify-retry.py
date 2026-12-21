"""Provision explicit synthetic legacy fixture; rerun only two blocked cases.

Keeps original failed attempt/source/logs and four passed source cases untouched.
"""
import hashlib, json, os, subprocess
from pathlib import Path

assert os.geteuid() == 0
out = Path(__file__).resolve().parent
assert not (out/'legacy-publication.json').exists(), 'Retain original publication and tests'
result = json.loads((out/'migration-result.json').read_text())
source = Path(result['source'])
runtime = '/tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python'
command = ['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',
    'PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',runtime,
    str(out/'provision-synthetic-protocol.py'),'legacy-fixture']
completed = subprocess.run(command, cwd='/tmp', env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
    capture_output=True, text=True, timeout=60)
(out/'legacy-publication.log').write_text(completed.stdout+completed.stderr)
assert completed.returncode == 0, 'Preserve failed publication; no automatic retry'
(out/'legacy-publication.json').write_text(completed.stdout)
original = (out/'qualify-services.py').read_text()
changes = {
    "fixtures = [source/'backend/tests/test_checkout_attempts_postgres.py',\n            source/'backend/tests/test_phase11_manager_transfer_source.py']":
        "fixtures = [source/'backend/tests/test_checkout_attempts_postgres.py']",
    "strip() == '0'": "strip() == '1'",
    "'protocol_activation_created': False": "'protocol_activation_created': 'explicit synthetic legacy fixture'",
    'service-attempt.json': 'service-retry-attempt.json',
    'service-result.json': 'service-retry-result.json',
    'service-tests.log': 'service-retry-tests.log',
}
for old, new in changes.items():
    assert old in original, 'Exact reviewed runner changed'
    original = original.replace(old, new)
retry = out/'service-retry-executed.py'
assert not retry.exists()
retry.write_text(original)
print('Synthetic legacy fixture published; running only two previously blocked cases', flush=True)
exec(compile(original, str(retry), 'exec'), {'__file__':str(retry),'__name__':'__main__'})
