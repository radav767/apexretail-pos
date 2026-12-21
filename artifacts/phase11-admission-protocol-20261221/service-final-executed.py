"""Coordinator-only new source/attempt cases on the retained synthetic BA target."""
import ast, hashlib, json, os, subprocess, shutil, tempfile
from pathlib import Path
from datetime import datetime, timezone

assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
assert sha(old) == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = old.read_text()
controls = {'__file__': str(old), '__name__': '_source_controls'}
exec(compile(original[:original.index('# Exact current backend copy')], str(old), 'exec'), controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node, ast.FunctionDef) and node.name in {'snapshot', 'target_query'}:
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(old), 'exec'), controls)
result = json.loads((out/'migration-result.json').read_text())
assert result['synthetic_only'] and result['database'] == 'apexretail_phase7c_test_attempts_ba_20261221'
source, database = Path(result['source']), result['database']
assert str(source) == '/tmp/apex-phase11-attempts-ba-source-ir90gq9r'
manifest = json.loads((out/'MIGRATION-SOURCE.json').read_text())
for rel, digest in manifest['files'].items():
    assert sha(source/rel) == digest, 'Sealed source drift'

original_source = source
source = Path(tempfile.mkdtemp(prefix='apex-phase11-attempts-final-fixture-'))
shutil.copytree(original_source, source, dirs_exist_ok=True)
source.chmod(0o755)
fixture = source/'backend/tests/test_checkout_attempts_postgres.py'
previous = fixture.read_text()
before = '  async def current(db,data):return await split_capture.current(db,actor,data)'
after = "  async def current(db,data):\n   fresh=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)\n   return await split_capture.current(db,fresh,data)"
assert previous.count(before) == 1
fixture.write_text(previous.replace(before,after.replace('\\n','\n')))
(out/'FINAL-FIXTURE-SOURCE.json').write_text(json.dumps({'original_source':str(original_source),
    'source':str(source),'original_fixture_sha256':hashlib.sha256(previous.encode()).hexdigest(),
    'corrected_fixture_sha256':sha(fixture),'product_and_migrations_changed':False,
    'reason':'Opaque actor resolved per simulated request after explicit metadata rollback expires ORM state'},indent=2)+'\n')
assert not (out/'service-final-attempt.json').exists(), 'Retain original attempt'

before = controls['snapshot'](database, 'p11ba_checkout_protocol')
assert before['identity']['all_database_other_clients'] == 0
env = dict(controls['stateenv'])
env.pop('ENTITLEMENT_SIGNING_KEY', None)
for name in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(name)
    env.pop(name, None)
established = json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] and established['port'] == 55445
home = Path(established['app_home'])
key, ring = home/'finite-shell-test-key.pem', home/'finite-shell-test-ring.json'
controls['ordinary'](key); controls['ordinary'](ring)
env.update(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(home), APP_ENV='test',
    PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(source/'backend')+':'+str(source/'backend/tests'),
    ENTITLEMENT_SIGNING_KEY_FILE=str(key), ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),
    ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
url = f'postgresql+asyncpg://apex_user@/{database}?host={controls["root"]}&port=55450'
for name in ['DATABASE_URL','APEX_PHASE7D_TEST_DATABASE_URL','APEX_PHASE7C_TEST_DATABASE_URL']:
    env[name] = url
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE',
    'COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE',
    'DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:
    env[name] = 'disabled'
fixtures = [source/'backend/tests/test_checkout_attempts_postgres.py']
command = ['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',
    *[f'{k}={v}' for k,v in env.items()], controls['python'],'-m','pytest','-p','no:cacheprovider','-q','-k','exact_attempt_retry',
    *map(str, fixtures)]
(out/'service-final-attempt.json').write_text(json.dumps({'started_UTC': datetime.now(timezone.utc).isoformat(),
    'synthetic_only': True, 'source': str(source), 'database': database,
    'fixtures': {str(p.relative_to(source)):sha(p) for p in fixtures},
    'optional_configuration': 'disabled; individual review fixtures explicitly use synthetic test configuration'}, indent=2)+'\n')
completed = subprocess.run(command, cwd='/tmp', env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
    capture_output=True, text=True, timeout=180)
(out/'service-final-tests.log').write_text(completed.stdout+completed.stderr)
after = controls['snapshot'](database, 'p11ba_checkout_protocol')
assert before['functions'] == after['functions'] and before['ownership'] == after['ownership']
assert controls['target_query'](database, 'BEGIN READ ONLY;SELECT count(*) FROM pos_checkout_protocol_activations;COMMIT;').strip() == '1'
(out/'service-final-result.json').write_text(json.dumps({'completed_UTC': datetime.now(timezone.utc).isoformat(),
    'exit_code': completed.returncode, 'source': str(source), 'functions_owners_preserved': True,
    'protocol_activation_created': 'explicit synthetic legacy fixture', 'posting_enabled': False, 'production_changed': False,
    'release_acceptance': False}, indent=2)+'\n')
print(completed.stdout+completed.stderr)
assert completed.returncode == 0, 'Retain original failures and source; no automatic rerun'
