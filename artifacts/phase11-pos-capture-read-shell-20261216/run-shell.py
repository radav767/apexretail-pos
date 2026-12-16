"""Coordinator-only: recovery/read POS shell, retained synthetic55450/AW; no reset."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import tempfile
import time
from urllib.parse import parse_qs, urlsplit
import urllib.request

assert os.geteuid() == 0, 'Coordinator execution only'
parser = argparse.ArgumentParser()
parser.add_argument('browser', choices=['chromium', 'firefox'])
parser.add_argument('--build-receipt', type=Path, required=True)
parser.add_argument('--build-receipt-sha256', required=True)
parser.add_argument('--expected-head', required=True)
args = parser.parse_args()
assert re.fullmatch('[a-f0-9]{64}', args.build_receipt_sha256)
assert re.fullmatch('[a-z][a-z0-9_]{0,62}', args.expected_head)
repo = Path(__file__).resolve().parents[2]
out = Path(__file__).resolve().parent
clean = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/tmp'}
def ordinary(path):
    assert path.is_absolute() and path.is_relative_to('/tmp') and path.resolve(strict=True) == path
    assert all(not item.is_symlink() for item in [path, *path.parents]), 'Symlink excluded'
    return path
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def run(command):
    return subprocess.run(command, cwd='/tmp', env=clean, capture_output=True, text=True, timeout=30)
assert run(['node', '--version']).stdout.strip() == 'v20.20.2'
assert run(['npm', '--version']).stdout.strip() == '10.8.2'
ordinary(args.build_receipt)
assert sha(args.build_receipt) == args.build_receipt_sha256
built = json.loads(args.build_receipt.read_text())
source = ordinary(Path(built['source']))
assert source != repo and (source/'pos-web/dist/index.html').is_file()
assert built['build_results'] in ({'pos-web': 0}, {'pos-web': 0, 'backoffice': 0})
assert built['effective_public_ring_sha256'] == 'fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
assert built.get('production_deployed', False) is False
for name, digest in built['assembled_files'].items():
    relative = Path(name)
    assert not relative.is_absolute() and '..' not in relative.parts
    assert sha(ordinary(repo/relative)) == sha(ordinary(source/relative)) == digest
for name, digest in built['artifacts'].items():
    relative = Path(name)
    assert not relative.is_absolute() and '..' not in relative.parts
    assert sha(ordinary(source/relative)) == digest
# API uses the same exact current backend source held in the owned build copy.
backend = {str(path.relative_to(repo)): sha(path) for path in (repo/'backend/app').rglob('*.py')}
owned = {str(path.relative_to(source)): sha(ordinary(path)) for path in (source/'backend/app').rglob('*.py')}
assert backend == owned and backend, 'Owned/current backend source mismatch'
assert not (source/'backend/.env').exists() and not Path('/tmp/.env').exists()
assert any(re.search(r"revision\s*=\s*['\"]"+re.escape(args.expected_head)+r"['\"]", p.read_text()) for p in (source/'backend/migrations/versions').glob('*.py'))
state = json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json').read_text())
root = Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8')
assert state['synthetic_only'] is True and state['area'] == 'integrations' and state['port'] == 55450
assert args.expected_head == 'p11aw_split_capture_receipt'
assert state['database'] == 'apexretail_phase7c_test_phase7e' and state['root'] == str(root) and state['encoding'] == 'UTF8'
ordinary(root)
url = urlsplit(state['env']['DATABASE_URL'])
assert url.scheme == 'postgresql+asyncpg' and url.username == 'apex_user' and url.hostname is None
assert url.path == '/'+state['database'] and parse_qs(url.query) == {'host': [str(root)], 'port': ['55450']}
sealed = Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
plan = json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text())
assert state['python'] == plan['python'] and sha(Path(state['python'])) == plan['python_sha256']
installed = run(['/usr/lib/postgresql/14/bin/postgres', '--version'])
assert installed.returncode == 0 and re.search(r'\b14\.25\b', installed.stdout)
query = "SELECT json_build_object('data',current_setting('data_directory'),'port',current_setting('port'),'listen',current_setting('listen_addresses'),'encoding',current_setting('server_encoding'),'head',(SELECT version_num FROM alembic_version),'version',current_setting('server_version_num')::int,'clients',(SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()),'role_safe',(SELECT NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole FROM pg_roles WHERE rolname='apex_user'))"
checked = run(['/usr/sbin/runuser', '-u', 'postgres', '--', '/usr/lib/postgresql/14/bin/psql', '-X', '-At', '-h', str(root), '-p', '55450', '-d', state['database'], '-v', 'ON_ERROR_STOP=1', '-c', 'SET default_transaction_read_only=on; '+query])
assert checked.returncode == 0, 'Synthetic metadata check failed; no cluster/service action permitted'
metadata = json.loads(next(line for line in checked.stdout.splitlines() if line.startswith('{')))
assert metadata == {'data': str(root/'data'), 'port': '55450', 'listen': '', 'encoding': 'UTF8', 'head': args.expected_head, 'version': 140025, 'clients': 0, 'role_safe': True}, 'Synthetic metadata mismatch/in use'
for port in (18241, 18242):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', port))
established = json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] is True and established['port'] == 55445
assert established['root'].startswith('/tmp/apex-phase11-permissions-pg-')
home = ordinary(Path(established['app_home']))
key = ordinary(home/'finite-shell-test-key.pem')
ring = ordinary(home/'finite-shell-test-ring.json')
assert key.is_file() and ring.is_file()
env = state['env'].copy()
# Ignore the deprecated legacy setting, use only this existing synthetic FILE
# identity; never inspect private contents, create keys or touch production keys.
env.pop('ENTITLEMENT_SIGNING_KEY', None)
for name in ['ENTITLEMENT_PRIVATE_KEY', 'ENTITLEMENT_PUBLIC_KEY', 'ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(name), 'Alternate key sources excluded'
    env.pop(name, None)
env.update(PATH=clean['PATH'], HOME=str(home), PYTHONPATH=str(source/'backend'),
           PYTHONDONTWRITEBYTECODE='1', APP_ENV='test',
           ENTITLEMENT_SIGNING_KEY_FILE=str(key), ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),
           ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic', BACKOFFICE_ORIGIN='https://backoffice.apexpos.cloud')
for name in ['SPLIT_CHECKOUT_MODE', 'COLLECTION_REFUND_MODE', 'SPLIT_COLLECTION_REFUND_MODE',
             'PURCHASE_TERMS_MODE', 'QUOTATION_PRICING_MODE', 'BUSINESS_EMAIL_MODE',
             'DOCUMENT_EMAIL_MODE', 'DOCUMENT_DELIVERY_MODE', 'DISPATCH_MODE',
             'ACCOUNTING_PREPARATION_MODE', 'DESKTOP_PRINT_MODE']:
    env[name] = 'disabled'
control = Path(tempfile.mkdtemp(prefix='phase11-capture-read-private-'))
os.chown(control, 65534, 65534)
control.chmod(0o700)
env.update(TMPDIR=str(control), PRODUCT_IMAGE_ROOT=str(control/'synthetic-media'))
run_id = os.urandom(6).hex()
apis = []
try:
    # The second API is a guarded synthetic seed only. Browser application API
    # routing ALWAYS targets 18241, where all optional posting stays disabled.
    for port, seed in ((18241, False), (18242, True)):
        worker_env = dict(env)
        if seed:
            worker_env['SPLIT_CHECKOUT_MODE'] = 'test'
        with (control/('seed-api.log' if seed else 'api.log')).open('x') as log:
            worker = subprocess.Popen(['/usr/sbin/runuser', '-u', 'nobody', '--', '/usr/bin/env', '-i',
                                       *[f'{k}={v}' for k,v in worker_env.items()], state['python'], '-m', 'uvicorn',
                                       'app.main:app', '--host', '127.0.0.1', '--port', str(port), '--no-access-log'],
                                      cwd='/tmp', env=clean, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        apis.append(worker)
        for _ in range(150):
            assert worker.poll() is None, 'Synthetic API exited; protected diagnostics retained'
            try:
                with urllib.request.urlopen('http://127.0.0.1:'+str(port)+'/api/health', timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.1)
        else:
            raise AssertionError('Synthetic API startup timeout')
    with (out/(args.browser+'-shell-'+run_id+'.log')).open('x') as log:
        result = subprocess.run(['node', str(out/'shell.mjs')], cwd=repo,
                                env={**clean, 'PHASE11_ACCEPTANCE_BROWSER': args.browser, 'PHASE11_RUN_ID': run_id,
                                     'PHASE11_BUILD_RECEIPT': str(args.build_receipt),
                                     'PHASE11_BUILD_RECEIPT_SHA256': args.build_receipt_sha256,
                                     'PLAYWRIGHT_BROWSERS_PATH': '/tmp/apex-phase11-browser-cache-20261129'},
                                stdout=log, stderr=subprocess.STDOUT, timeout=600)
    assert {str(path.relative_to(repo)): sha(path) for path in (repo/'backend/app').rglob('*.py')} == backend, 'Source changed during execution'
    record = {'synthetic_only': True, 'browser': args.browser, 'run': run_id, 'exit_code': result.returncode,
              'build_receipt_sha256': args.build_receipt_sha256, 'schema_head': args.expected_head,
              'backend_manifest_sha256': hashlib.sha256(json.dumps(backend, sort_keys=True).encode()).hexdigest(),
              'script_sha256': sha(out/'shell.mjs'), 'protected_diagnostics': str(control),
              'application_optional_modes_disabled': True, 'synthetic_seed_split_mode': 'test', 'UI_write_acceptance': False, 'production_changed': False}
    (out/(args.browser+'-execution-'+run_id+'.json')).write_text(json.dumps(record, indent=2)+'\n')
    assert result.returncode == 0, 'Inspect unique synthetic browser log; no acceptance claimed'
    print(json.dumps({'synthetic_only': True, 'browser': args.browser, 'run': run_id, 'capture_read_recovery_shell_passed': True, 'UI_write_acceptance': False, 'production_changed': False}))
finally:
    for worker in reversed(apis):
        if worker.poll() is None:
            os.killpg(worker.pid, signal.SIGINT)
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(worker.pid, signal.SIGTERM)
                worker.wait(timeout=5)
