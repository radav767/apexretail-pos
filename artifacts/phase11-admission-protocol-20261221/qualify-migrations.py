"""Coordinator-only populated synthetic AY→AZ→BA rehearsal, new sibling only.

No production connections, worker starts, restart, reset, stamp or downgrade.
Owner activation is explicitly synthetic and cannot authorize production.
"""
import ast, hashlib, json, os, pwd, shutil, subprocess, tempfile
from pathlib import Path
from datetime import datetime, timezone

assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old) == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = old.read_text()
controls = {'__file__': str(old), '__name__': '_reviewed_synthetic_controls'}
exec(compile(original[:original.index('# Exact current backend copy')], str(old), 'exec'), controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node, ast.FunctionDef) and node.name in {'snapshot', 'target_query', 'preserve', 'run'}:
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(old), 'exec'), controls)
donor = 'apexretail_phase7c_test_abandonment_ay_final_20261216'
fresh = 'apexretail_phase7c_test_attempts_ba_20261221'
start, heads = 'p11ay_checkout_abandonment', ['p11az_checkout_admission_v2', 'p11ba_checkout_protocol']
assert not (out/'migration-attempt.json').exists(), 'Retain attempts; no automatic retry'
before_donor = controls['snapshot'](donor, start)
assert before_donor['identity']['all_database_other_clients'] == 0
assert shutil.disk_usage(controls['root']).free > 5*1024**3
assert controls['target_query'](donor, "BEGIN READ ONLY;SELECT count(*) FROM pg_database WHERE datname='"+fresh+"';COMMIT;").strip() == '0'
pure = json.loads((out/'PURE-SOURCE.json').read_text())
sealed = Path(pure['source'])
assert sealed.name.startswith('apex-phase11-admission-protocol-pure-')
source = Path(tempfile.mkdtemp(prefix='apex-phase11-attempts-ba-source-'))
source.chmod(0o755)
files = {}
for path in sorted((repo/'backend').rglob('*')):
    if not path.is_file() or path.is_symlink() or path.suffix not in {'.py', '.ini'} or '__pycache__' in path.parts:
        continue
    rel = path.relative_to(repo)
    target = source/rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
for rel, item in pure['files'].items():
    assert sha(sealed/rel) == item['sha256']
    target = source/rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sealed/rel, target)
fixture = source/'backend/tests/test_phase7d_operations.py'
allowlist = '{"apexretail_phase7c_test_phase7d", "apexretail_phase7c_test_phase7e"}'
assert fixture.read_text().count(allowlist) == 1
fixture.write_text(fixture.read_text().replace(allowlist, '{"'+fresh+'"}'))
prepared = source/'tests/test_checkout_attempts_postgres.py'
target = source/'backend/tests/test_checkout_attempts_postgres.py'
shutil.copy2(prepared, target)
for path in sorted(source.rglob('*')):
    if path.is_file():
        files[str(path.relative_to(source))] = sha(path)
(out/'MIGRATION-SOURCE.json').write_text(json.dumps({'source': str(source), 'files': files}, indent=2)+'\n')
private = Path(tempfile.mkdtemp(prefix='apex-phase11-attempts-ba-private-'))
private.chmod(0o700)
controls.update(private=private)
run, query, snapshot = controls['run'], controls['target_query'], controls['snapshot']
root, pg = controls['root'], controls['pg']
port = '55450'
(out/'migration-attempt.json').write_text(json.dumps({'synthetic_only': True,
    'started_UTC': datetime.now(timezone.utc).isoformat(), 'donor': donor, 'new_database': fresh,
    'source': str(source), 'private_diagnostics': str(private),
    'manifest_sha256': sha(out/'MIGRATION-SOURCE.json')}, indent=2)+'\n')
run([pg/'createdb', '-h', root, '-p', port, '--template=template0', '--encoding=UTF8',
     '--lc-collate=C', '--lc-ctype=C', '--owner=postgres', fresh], 'create-empty')
assert query(fresh, "BEGIN READ ONLY;SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','f');COMMIT;").strip() == '0'
dump = private/'synthetic-AY.dump'
with dump.open('xb') as destination:
    result = subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',
        'PATH=/usr/bin:/bin','HOME=/tmp', str(pg/'pg_dump'), '-h', str(root), '-p', port,
        '-d', donor, '--format=custom'], stdout=destination, stderr=subprocess.PIPE, timeout=180)
assert result.returncode == 0
dump.chmod(0o640)
os.chown(dump, pwd.getpwnam('postgres').pw_uid, pwd.getpwnam('nobody').pw_gid)
os.chown(private, pwd.getpwnam('postgres').pw_uid, pwd.getpwnam('nobody').pw_gid)
run([pg/'pg_restore', '-h', root, '-p', port, '-d', fresh, '--single-transaction', '--exit-on-error', dump], 'restore-AY-once')
before = snapshot(fresh, start)
env = dict(controls['stateenv'])
env.pop('ENTITLEMENT_SIGNING_KEY', None)
for alternate in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(alternate)
    env.pop(alternate, None)
established = json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] and established['port'] == 55445
home = Path(established['app_home'])
key, ring = home/'finite-shell-test-key.pem', home/'finite-shell-test-ring.json'
controls['ordinary'](key); controls['ordinary'](ring)
env.update(PATH='/usr/local/bin:/usr/bin:/bin', HOME=str(home), APP_ENV='test',
    PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(source/'backend'),
    DATABASE_URL=f'postgresql+asyncpg://postgres@/{fresh}?host={root}&port={port}',
    ENTITLEMENT_SIGNING_KEY_FILE=str(key), ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),
    ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
for name in list(env):
    if name.startswith('APEX_') and name.endswith('DATABASE_URL'):
        env.pop(name)
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE',
    'COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE',
    'DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:
    env[name] = 'disabled'
for head in heads:
    run([controls['python'], '-m', 'alembic', '-c', source/'backend/alembic.ini', 'upgrade', head],
        head, env, cwd=source/'backend')
    assert query(fresh, 'BEGIN READ ONLY;SELECT version_num FROM alembic_version;COMMIT;').strip() == head
after = snapshot(fresh, heads[-1])
controls['preserve'](before, after)
assert snapshot(donor, start) == before_donor
assert len(after['tables']) == len(before['tables'])+3
result = {'synthetic_only': True, 'completed_UTC': datetime.now(timezone.utc).isoformat(),
    'source': str(source), 'database': fresh, 'donor': donor, 'donor_unchanged': True,
    'ordered_heads': heads, 'prior_populated_tables_preserved': len(before['tables'])-1,
    'prior_functions_preserved': len(before['functions']['items']), 'all_prior_owners_preserved': True,
    'synthetic_dump_sha256': sha(dump), 'private_diagnostics': str(private),
    'production_changed': False, 'runtime_tests_executed': False, 'release_acceptance': False}
(out/'migration-result.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, sort_keys=True))
