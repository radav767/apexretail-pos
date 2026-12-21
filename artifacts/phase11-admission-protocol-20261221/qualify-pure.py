"""Seal reviewed candidates; execute only pure/filesystem synthetic tests.

No database connections, migrations, runtime assembly or provider configuration.
Historical proposal handoffs remain unchanged. A pass grants no posting mode.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
assert os.geteuid() == 0, 'Filesystem custody regressions require actual root'
assert not (out/'pure-attempt.json').exists(), 'Retain original attempt; no automatic rerun'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
proposals = [
    (Path('/tmp/apexpos-admission-v2-20261217'), 'HANDOFF-COMMAND-ATTRIBUTION-20261221.json'),
    (Path('/tmp/apexpos-ingress-v2-20261217'), 'HANDOFF-20261221.json'),
    (Path('/tmp/apexpos-profile-binding-20261221'), 'HANDOFF-REVIEW-20261221.json'),
]
source = Path(tempfile.mkdtemp(prefix='apex-phase11-admission-protocol-pure-'))
source.chmod(0o755)
inputs = {}
for path in sorted((repo/'backend/app').rglob('*.py')):
    rel = path.relative_to(repo)
    target = source/rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    inputs[str(rel)] = {'sha256': sha(path), 'origin': 'main-96c9857'}
handoffs = {}
for root, name in proposals:
    handoff = root/name
    handoffs[str(handoff)] = sha(handoff)
    for rel, digest in json.loads(handoff.read_text())['files'].items():
        original = root/rel
        assert sha(original) == digest, 'Candidate changed after handoff: '+rel
        if not rel.endswith('.py'):
            continue
        # Preserve the publisher test's intentional tests/../ops relative path.
        target = source/rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, target)
        assert sha(target) == digest
        inputs[rel] = {'sha256': digest, 'origin': str(root)}
test = 'backend/tests/test_financial_activation.py'
target = source/test
target.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(repo/test, target)
inputs[test] = {'sha256': sha(target), 'origin': 'main-96c9857'}
for path in source.rglob('*.py'):
    ast.parse(path.read_bytes(), filename=str(path))
runtime = Path('/tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python')
guard = Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
plan = json.loads((Path((guard/'latest-guard.txt').read_text().strip())/'plan.json').read_text())
assert str(runtime) == plan['python'] and sha(runtime) == plan['python_sha256']
env = dict(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(source),
    PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(source/'backend'),
    DATABASE_URL='postgresql+asyncpg://synthetic@127.0.0.1:1/no_connection_permitted',
    APP_ENV='test', JWT_SECRET='synthetic-only-pure-fixture-no-runtime-credentials')
tests = [
    ('protocol', ['-m', 'unittest', 'discover', '-s', str(source/'tests'), '-p', 'test_checkout_protocol.py', '-v']),
    ('publication', ['-m', 'unittest', 'discover', '-s', str(source/'tests'), '-p', 'test_protocol_publication.py', '-v']),
    ('filesystem', ['-m', 'unittest', 'discover', '-s', str(source/'backend/tests'), '-p', 'test_financial_activation.py', '-v']),
    ('domain', ['-m', 'unittest', 'discover', '-s', str(source/'tests'), '-p', 'test_domain_attempt_policy.py', '-v']),
    ('reference', ['-m', 'unittest', 'discover', '-s', str(source/'tests'), '-p', 'test_attempt_reference.py', '-v']),
    ('attribution', ['-m', 'unittest', 'discover', '-s', str(source/'tests'), '-p', 'test_command_attribution.py', '-v']),
    ('ingress-scope', ['-m', 'unittest', 'discover', '-s', str(source/'backend/tests'), '-p', 'test_ingress_effective_scope.py', '-v']),
]
manifest = {'source': str(source), 'handoffs': handoffs, 'files': inputs,
            'runtime_sha256': sha(runtime), 'database_or_provider_access_permitted': False}
(out/'PURE-SOURCE.json').write_text(json.dumps(manifest, indent=2)+'\n')
(out/'pure-attempt.json').write_text(json.dumps({'started_UTC': datetime.now(timezone.utc).isoformat(),
    'source_manifest_sha256': sha(out/'PURE-SOURCE.json'), 'environment_keys': sorted(env)}, indent=2)+'\n')
results = []
for name, args in tests:
    command = [str(runtime), *args]
    result = subprocess.run(command, cwd=source, env=env, text=True,
                            capture_output=True, timeout=90)
    log = out/(name+'.log')
    log.write_text(result.stdout+result.stderr)
    results.append({'name': name, 'command': command, 'exit_code': result.returncode,
                    'log_sha256': sha(log)})
    print(name, 'PASS' if result.returncode == 0 else 'FAIL', flush=True)
assert all(sha(source/rel) == value['sha256'] for rel, value in inputs.items())
(out/'pure-result.json').write_text(json.dumps({'completed_UTC': datetime.now(timezone.utc).isoformat(),
    'source': str(source), 'results': results, 'database_changed': False,
    'posting_authorized': False, 'release_acceptance': False}, indent=2)+'\n')
assert all(result['exit_code'] == 0 for result in results), 'Retain failures and original sealed source'
