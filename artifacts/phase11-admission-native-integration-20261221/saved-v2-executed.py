"""Coordinator-owned new order/quotation API boundaries; no migration/providers."""
import ast,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
from datetime import datetime,timezone
assert os.geteuid()==0
repo=Path('/tmp/apexpos-phase11');root=Path(__file__).resolve().parent;out=root/'saved-v2'
assert not out.exists(),'Retain old attempts; no automatic replay'

tests=Path('/tmp/apexpos-saved-v2-admission-tests-20261222/test_saved_v2_admission.py')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(tests)=='f3f9c266181335db787b80a95c349758fe9d2713888e63a7ba72cf49cc321688'
previous=json.loads((root/'orders/SOURCE.json').read_text())
sealed=Path(previous['source'])
for rel,digest in previous['files'].items():assert sha(sealed/rel)==digest
out.mkdir()
source=Path(tempfile.mkdtemp(prefix='apex-phase11-saved-v2-admission-source-'))
shutil.copytree(sealed,source,dirs_exist_ok=True);source.chmod(0o755)
shutil.copy2(tests,source/'backend/tests/test_saved_v2_admission.py')
shutil.copy2(tests,out/'test_saved_v2_admission.py')
ast.parse(tests.read_bytes(),filename=str(tests))
(out/'SOURCE.json').write_text(json.dumps({'source':str(source),'files':{
    str(p.relative_to(source)):sha(p) for p in sorted(source.rglob('*')) if p.is_file()},
    'product_bytes_unchanged_from_orders':True},indent=2)+'\n')
old=repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
assert sha(old)=='cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original=old.read_text();controls={'__file__':str(old),'__name__':'_order_controls'}
exec(compile(original[:original.index('# Exact current backend copy')],str(old),'exec'),controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node,ast.FunctionDef) and node.name in {'snapshot','target_query'}:
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(old),'exec'),controls)
database='apexretail_phase7c_test_attempts_ba_20261221'
before=controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['identity']['all_database_other_clients']==0
assert controls['target_query'](database,'BEGIN READ ONLY;SELECT checkout_protocol_required();COMMIT;').strip()=='t'
env=dict(controls['stateenv']);env.pop('ENTITLEMENT_SIGNING_KEY',None)
for name in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(name);env.pop(name,None)
established=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] and established['port']==55445
home=Path(established['app_home']);key,ring=home/'finite-shell-test-key.pem',home/'finite-shell-test-ring.json'
controls['ordinary'](key);controls['ordinary'](ring)
env.update(PATH='/usr/local/bin:/usr/bin:/bin',HOME=str(home),APP_ENV='test',PYTHONDONTWRITEBYTECODE='1',
    PYTHONPATH=str(source/'backend')+':'+str(source/'backend/tests'),ENTITLEMENT_SIGNING_KEY_FILE=str(key),
    ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
url=f'postgresql+asyncpg://apex_user@/{database}?host={controls["root"]}&port=55450'
for name in ['DATABASE_URL','APEX_PHASE7D_TEST_DATABASE_URL','APEX_PHASE7C_TEST_DATABASE_URL']:env[name]=url
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE',
    'COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE',
    'DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:env[name]='disabled'
(out/'attempt.json').write_text(json.dumps({'started_UTC':datetime.now(timezone.utc).isoformat(),
    'source':str(source),'source_manifest_sha256':sha(out/'SOURCE.json'),'database':database,
    'synthetic_only':True,'no_migration_or_workers':True},indent=2)+'\n')
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],
    controls['python'],'-m','pytest','-p','no:cacheprovider','-q','-s',
    str(source/'backend/tests/test_saved_v2_admission.py')]
completed=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
    capture_output=True,text=True,timeout=180)
(out/'tests.log').write_text(completed.stdout+completed.stderr)
after=controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['functions']==after['functions'] and before['ownership']==after['ownership']
(out/'result.json').write_text(json.dumps({'completed_UTC':datetime.now(timezone.utc).isoformat(),
    'exit_code':completed.returncode,'source':str(source),'functions_owners_preserved':True,
    'production_changed':False,'production_runtime_qualified':False,'posting_release_enabled':False},indent=2)+'\n')
print(completed.stdout+completed.stderr)
assert completed.returncode==0,'Retain original failed cases/source; no automatic repeat'
