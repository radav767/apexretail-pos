"""Coordinator-only native writer composition on retained synthetic mandatory BA.

No production/provider/worker/build action. No migration, reset or downgrade.
"""
import ast, hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path
from datetime import datetime, timezone
assert os.geteuid() == 0
repo = Path('/tmp/apexpos-phase11'); out = Path(__file__).resolve().parent
assert not (out/'attempt.json').exists(), 'Retain failed sources and attempts'
previous = repo/'artifacts/phase11-admission-protocol-20261221'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
old = repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'
assert sha(old) == 'cc0dd9c59c3dc4fb47d84421a20c26005d27932e4314290add7f5d36e09130d6'
original = old.read_text(); controls = {'__file__':str(old),'__name__':'_native_controls'}
exec(compile(original[:original.index('# Exact current backend copy')],str(old),'exec'),controls)
controls.update(controls['ns'])
for node in ast.parse(original).body:
    if isinstance(node,ast.FunctionDef) and node.name in {'snapshot','target_query'}:
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(old),'exec'),controls)
database = 'apexretail_phase7c_test_attempts_ba_20261221'
before = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['identity']['all_database_other_clients'] == 0
assert controls['target_query'](database,'BEGIN READ ONLY;SELECT checkout_protocol_required();COMMIT;').strip() == 't'
manifest = json.loads((previous/'MIGRATION-SOURCE.json').read_text())
sealed = Path(manifest['source'])
for rel,digest in manifest['files'].items():assert sha(sealed/rel) == digest
source = Path(tempfile.mkdtemp(prefix='apex-phase11-native-admission-source-'))
shutil.copytree(sealed,source,dirs_exist_ok=True);source.chmod(0o755)
imports = json.loads((previous/'IMPORT.json').read_text())
for rel,digest in imports['prepared_files_retained'].items():
    path = previous/rel
    assert sha(path) == digest
    prefix = 'prepared/http/backend/'
    if rel.startswith(prefix):
        target = source/'backend'/rel[len(prefix):]
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
patches = ['prepared/http/writer-hooks.patch','prepared/http/native-capture-entry.patch',
    'prepared/ingress/business-service.patch','prepared/ingress-wiring/business-entries.patch',
    'prepared/ingress-wiring/business-routes.patch','prepared/ingress-wiring/manager-entries.patch',
    'prepared/ingress-wiring/manager-routes.patch']
patch_results = []
for rel in patches:
    path = previous/rel
    assert sha(path) == imports['prepared_files_retained'][rel]
    headers = [line for line in path.read_text().splitlines() if line.startswith(('--- ','+++ '))]
    assert headers and all(line[4:].startswith(('a/backend/','b/backend/')) and '..' not in Path(line[4:]).parts for line in headers)
    result = subprocess.run(['/usr/bin/patch','--batch','--fuzz=0','-p1','--directory',str(source),'--input',str(path)],
        cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=20)
    patch_results.append({'file':rel,'exit_code':result.returncode,'output':result.stdout+result.stderr})
    assert result.returncode == 0, 'Candidate patches do not compose; no DB tests started'

review_root = out/'prepared-review'
review_manifest = json.loads((review_root/'HANDOFF.json').read_text())['files']
for rel,digest in review_manifest.items():assert sha(review_root/rel) == digest
result = subprocess.run(['/usr/bin/patch','--batch','--fuzz=0','-p1','--directory',str(source),'--input',str(review_root/'review-only.patch')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=20)
patch_results.append({'file':'prepared-review/review-only.patch','exit_code':result.returncode,'output':result.stdout+result.stderr})
assert result.returncode == 0
for rel in ['backend/app/sales/commands.py','backend/app/sales/split_capture_review.py']:
    assert sha(source/rel) == review_manifest[rel]
shutil.copy2(review_root/'tests/test_review_admission_boundary.py',source/'backend/tests/test_review_admission_boundary.py')


wrapper_root=out/'prepared-wrapper'
wrapper_manifest=json.loads((wrapper_root/'HANDOFF.json').read_text())['files']
for rel,digest in wrapper_manifest.items():assert sha(wrapper_root/rel)==digest
result=subprocess.run(['/usr/bin/patch','--batch','--fuzz=0','-p1','--directory',str(source),'--input',str(wrapper_root/'preserve-split-wrapper.patch')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=20)
patch_results.append({'file':'prepared-wrapper/preserve-split-wrapper.patch','exit_code':result.returncode,'output':result.stdout+result.stderr})
assert result.returncode==0
for rel in ['backend/app/sales/repository.py','backend/app/sales/split.py','backend/app/sales/split_capture_review.py']:
    assert sha(source/rel)==wrapper_manifest[rel]
shutil.copy2(wrapper_root/'tests/test_review_split_wrapper.py',source/'backend/tests/test_review_split_wrapper.py')
shutil.copy2(out/'test_capture_admission.py',source/'backend/tests/test_capture_admission.py')

# Remove ONLY an unrelated baseline Sale/SaleItem from the synthetic ancestor.
# Mandatory SQL stays active; all new financial rows must own genuine links.
fixture = source/'backend/tests/test_phase7c_printing.py'
old_fixture = fixture.read_text()
start = old_fixture.index('        self.sale = Sale(')
end = old_fixture.index('        self.session = PosSession(',start)
fixture.write_text(old_fixture[:start]+'        self.db.add(self.product); await self.db.flush()\n'+old_fixture[end:])

fixture_text = fixture.read_text()
assert fixture_text.count('self.db.add_all([self.item, self.session])') == 1
fixture.write_text(fixture_text.replace('self.db.add_all([self.item, self.session])','self.db.add(self.session)'))

test = source/'backend/tests/test_native_admission.py'
shutil.copy2(out/'test_native_admission.py',test)
for path in source.rglob('*.py'):ast.parse(path.read_bytes(),filename=str(path))
(out/'SOURCE.json').write_text(json.dumps({'source':str(source),
    'files':{str(p.relative_to(source)):sha(p) for p in sorted(source.rglob('*')) if p.is_file()},
    'patches':patch_results,'fixture_only_change':{'original_sha256':hashlib.sha256(old_fixture.encode()).hexdigest(),
    'corrected_sha256':sha(fixture),'reason':'No unrelated unproved baseline Sale in mandatory protocol setup'}},indent=2)+'\n')
env = dict(controls['stateenv']);env.pop('ENTITLEMENT_SIGNING_KEY',None)
for name in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
    assert not env.get(name);env.pop(name,None)
established = json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] and established['port'] == 55445
home = Path(established['app_home']);key,ring = home/'finite-shell-test-key.pem',home/'finite-shell-test-ring.json'
controls['ordinary'](key);controls['ordinary'](ring)
env.update(PATH='/usr/local/bin:/usr/bin:/bin',HOME=str(home),APP_ENV='test',PYTHONDONTWRITEBYTECODE='1',
    PYTHONPATH=str(source/'backend')+':'+str(source/'backend/tests'),ENTITLEMENT_SIGNING_KEY_FILE=str(key),
    ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
url = f'postgresql+asyncpg://apex_user@/{database}?host={controls["root"]}&port=55450'
for name in ['DATABASE_URL','APEX_PHASE7D_TEST_DATABASE_URL','APEX_PHASE7C_TEST_DATABASE_URL']:env[name] = url
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE',
    'COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE',
    'DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:env[name] = 'disabled'
(out/'attempt.json').write_text(json.dumps({'started_UTC':datetime.now(timezone.utc).isoformat(),
    'source':str(source),'database':database,'synthetic_only':True,'no_migration':True,
    'source_manifest_sha256':sha(out/'SOURCE.json')},indent=2)+'\n')
command = ['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],
    controls['python'],'-m','pytest','-p','no:cacheprovider','-q',str(source/'backend/tests/test_capture_admission.py'),str(source/'backend/tests/test_review_split_wrapper.py')]
result = subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=180)
(out/'tests.log').write_text(result.stdout+result.stderr)
after = controls['snapshot'](database,'p11ba_checkout_protocol')
assert before['functions'] == after['functions'] and before['ownership'] == after['ownership']
(out/'result.json').write_text(json.dumps({'completed_UTC':datetime.now(timezone.utc).isoformat(),
    'exit_code':result.returncode,'source':str(source),'functions_owners_preserved':True,
    'production_changed':False,'production_policy_qualified':False,'posting_release_enabled':False},indent=2)+'\n')
print(result.stdout+result.stderr)
assert result.returncode == 0, 'Retain exact failed attempt; do not overwrite source'
