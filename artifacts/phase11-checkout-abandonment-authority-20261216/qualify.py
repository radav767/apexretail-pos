"""Coordinator-only four new authority cases on the qualified AY synthetic DB."""
import ast, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path

assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216'
runner = old/'qualify.py'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(runner) == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = runner.read_text()
ns = {'__file__': str(runner), '__name__': '_authority_controls'}
exec(compile(original[:original.index('# Exact current backend copy')], str(runner), 'exec'), ns)
ns.update(ns['ns'])
for node in ast.parse(original).body:
    if isinstance(node, ast.FunctionDef) and node.name in {'snapshot', 'target_query'}:
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(runner), 'exec'), ns)
result = json.loads((old/'result.json').read_text())
assert result['genuine_ordered_heads'] == ['p11ay_checkout_abandonment']
candidate = Path(result['candidate_source'])
assert str(candidate) == '/tmp/apex-phase11-abandonment-ay-source-ee42qyk1'
fresh = result['new_retained_database']
assert fresh == 'apexretail_phase7c_test_abandonment_ay_final_20261216'
before = ns['snapshot'](fresh, 'p11ay_checkout_abandonment')
donor = ns['snapshot'](result['existing_database'], 'p11ax_checkout_admission')
assert not (out/'attempt.json').exists() and not (out/'result.json').exists()
source = Path(tempfile.mkdtemp(prefix='apex-phase11-abandonment-authority-source-'))
source.chmod(0o755)
manifest = json.loads((old/'SOURCE.json').read_text())['backend_files']
for name, digest in manifest.items():
    assert sha(repo/name) == digest, 'Current qualified source drift'
    expected = (repo/name).read_bytes()
    if name == 'backend/tests/test_phase7d_operations.py':
        expected = expected.replace(b'{"apexretail_phase7c_test_phase7d", "apexretail_phase7c_test_phase7e"}',
                                    b'{"apexretail_phase7c_test_abandonment_ay_final_20261216"}')
    assert (candidate/name).read_bytes() == expected
    target = source/name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(candidate/name, target)
fixture = 'backend/tests/test_phase11_checkout_abandonment_authority.py'
shutil.copy2(repo/fixture, source/fixture)
env = dict(ns['stateenv'])
env.pop('ENTITLEMENT_SIGNING_KEY', None)
established = json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] and established['port'] == 55445
home = Path(established['app_home'])
key, ring = home/'finite-shell-test-key.pem', home/'finite-shell-test-ring.json'
ns['ordinary'](key); ns['ordinary'](ring)
for name in ['ENTITLEMENT_PRIVATE_KEY', 'ENTITLEMENT_PUBLIC_KEY', 'ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(name)
    env.pop(name, None)
url = f'postgresql+asyncpg://apex_user@/{fresh}?host={ns["root"]}&port=55450'
for name in ['DATABASE_URL', 'APEX_PHASE7D_TEST_DATABASE_URL', 'APEX_PHASE7C_TEST_DATABASE_URL']:
    env[name] = url
env.update(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(home), APP_ENV='test',
           PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(source/'backend')+':'+str(source/'backend/tests'),
           ENTITLEMENT_SIGNING_KEY_FILE=str(key), ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),
           ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
for name in ['SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE',
             'QUOTATION_PRICING_MODE','BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE',
             'DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:
    env[name] = 'disabled'
(out/'attempt.json').write_text(json.dumps({'synthetic_only': True, 'source': str(source),
    'fixture_sha256': sha(repo/fixture), 'qualified_source': str(candidate), 'database': fresh,
    'no_migration_or_restore': True}, indent=2)+'\n')
command = ['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',
           *[f'{k}={v}' for k,v in env.items()],ns['python'],'-m','pytest','-p','no:cacheprovider','-q',str(source/fixture)]
completed = subprocess.run(command, cwd='/tmp', env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
                           capture_output=True, text=True, timeout=180)
(out/'authority-tests.log').write_text(completed.stdout+completed.stderr)
assert completed.returncode == 0, 'Retain failed attempt; do not rerun passing cases without changes'
after = ns['snapshot'](fresh, 'p11ay_checkout_abandonment')
assert before['functions'] == after['functions'] and before['ownership'] == after['ownership']
assert ns['snapshot'](result['existing_database'], 'p11ax_checkout_admission') == donor
(out/'result.json').write_text(json.dumps({'synthetic_only':True,'source':str(source),
    'fixture_sha256':sha(repo/fixture),'exit_code':0,'functions_owners_and_AX_donor_unchanged':True,
    'no_migration_or_restore':True,'provider_or_production_changed':False},indent=2)+'\n')
print(completed.stdout+completed.stderr)
