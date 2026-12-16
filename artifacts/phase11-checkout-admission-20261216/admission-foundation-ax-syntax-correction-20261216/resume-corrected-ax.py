"""Coordinator only: explicit reviewed AX syntax-failure retry, no restore."""
import ast,hashlib,json,os,pwd,re,shlex,shutil,subprocess,signal,tempfile
from pathlib import Path
assert os.geteuid()==0
out=Path(__file__).resolve().parent;old=out.parent/'admission-foundation-file-revision-20261216'
runner=old/'qualify-sibling.py'
assert hashlib.sha256(runner.read_bytes()).hexdigest()=='feafde5f2934b6460f685d5aa97c7e1c36feb3bc773b9fa5f34bb32d419be43c'
original=runner.read_text();ns={'__file__':str(runner),'__name__':'_resume_controls'}
exec(compile(original[:original.index('# Freeze coordinator source')],str(runner),'exec'),ns)
ns.update(ns['ns']) # expose only initialized reviewed controls; no top-level writes
for node in ast.parse(original).body:
 if isinstance(node,ast.FunctionDef) and node.name in {'save','snapshot','run','target_query','preserve'}:exec(compile(ast.Module(body=[node],type_ignores=[]),str(runner),'exec'),ns)
for name in ['root','data','pg','python','stateenv','owner','process_before','port']:globals()[name]=ns[name]
attempt_file=old/'attempt.json'
assert hashlib.sha256(attempt_file.read_bytes()).hexdigest()=='ab6dbde79e2a7ee7f9727978fe45f87c658bf06469da8916fe332b9a6949242c'
prior=json.loads(attempt_file.read_text());assert prior['synthetic_only'] is True
fresh=prior['new_retained_database'];database=prior['existing_database'];final='p11aw_split_capture_receipt'
assert fresh=='apexretail_phase7c_test_admission_ax_20261216' and database=='apex_phase11_release_capture_c8af00463c74'
failed=Path(prior['source']);ns['ordinary'](failed,'directory')
manifest=out/'FAILED-SOURCE.json';assert hashlib.sha256(manifest.read_bytes()).hexdigest()=='75ced09ac33f196efbd21b63d511595361ea07ed531c4a38fe89a27d001065ac'
sealed=json.loads(manifest.read_text());assert set(sealed)=={str(p.relative_to(failed)) for p in (failed/'backend').rglob('*') if p.is_file()}
for name,digest in sealed.items():
 assert name.startswith('backend/') and '..' not in Path(name).parts and '/.env' not in name
 ns['ordinary'](failed/name);assert hashlib.sha256((failed/name).read_bytes()).hexdigest()==digest
assert not (out/'resume-attempt.json').exists() and not (out/'result.json').exists()
private=Path(tempfile.mkdtemp(prefix='apex-phase11-admission-ax-corrected-'));private.chmod(0o700);ns['private']=private
# Exact prior-attempt-bound private metadata, read by coordinator only.
before_path=Path(prior['private_diagnostics'])/'new-AW-before.json';ns['ordinary'](before_path)
expected=json.loads(before_path.read_text())
before=ns['snapshot'](fresh,final)
assert before==expected,'Failed AX did not fully rollback; no restore/reset'
assert ns['target_query'](fresh,"BEGIN READ ONLY;SELECT (to_regclass('public.pos_checkout_admissions') IS NULL)::text||'|'||(to_regprocedure('public.guard_pos_checkout_admission_foundation()') IS NULL)::text;COMMIT;").strip()=='true|true'
donor=ns['snapshot'](database,final)
source=Path(tempfile.mkdtemp(prefix='apex-phase11-admission-ax-corrected-source-'));source.chmod(0o755)
for name in sealed:
 target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(failed/name,target)
fixed=out/'p11ax_checkout_admission.pytext';assert hashlib.sha256(fixed.read_bytes()).hexdigest()=='f2e2434369e59bc1160b14df53e2420f9e7d9c48ceb67e5b3e82431038d47be9'
shutil.copy2(fixed,source/'backend/migrations/versions/p11ax_checkout_admission.py')
(out/'resume-attempt.json').write_text(json.dumps({'synthetic_only':True,'failed_source_preserved':str(failed),'new_source':str(source),'new_database':fresh,'private_diagnostics':str(private)},indent=2)+'\n')
env={k:v for k,v in stateenv.items() if not(k.startswith('APEX_') and k.endswith('DATABASE_URL'))}
# Reuse ONLY the existing established synthetic FILE identity. No private
# contents are read, printed, copied or generated. Alternate sources excluded.
established=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert established['synthetic_only'] is True and established['port']==55445
assert established['root'].startswith('/tmp/apex-phase11-permissions-pg-')
home=Path(established['app_home']);ns['ordinary'](home,'directory')
key=home/'finite-shell-test-key.pem';ring=home/'finite-shell-test-ring.json'
ns['ordinary'](key);ns['ordinary'](ring)
env.pop('ENTITLEMENT_SIGNING_KEY',None)
for alternate in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:
 assert not env.get(alternate),'Alternate key sources excluded'
 env.pop(alternate,None)
env.update(HOME=str(home),ENTITLEMENT_SIGNING_KEY_FILE=str(key),ENTITLEMENT_PUBLIC_KEYRING_FILE=str(ring),ENTITLEMENT_ACTIVE_KEY_ID='phase11-shell-synthetic')
env.update(DATABASE_URL=f'postgresql+asyncpg://postgres@/{fresh}?host={root}&port={port}',PYTHONPATH=str(source/'backend'),PYTHONDONTWRITEBYTECODE='1',APP_ENV='test')
for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[key]='disabled'
for key in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:assert not env.get(key),'Inline/alternate signing material excluded';env.pop(key,None)
heads=['p11ax_checkout_admission']

ns['run']([python,'-m','alembic','-c',source/'backend/alembic.ini','upgrade','p11ax_checkout_admission'],'corrected-new-only-AX',env,cwd=source/'backend')
after=ns['snapshot'](fresh,'p11ax_checkout_admission');ns['preserve'](before,after)
assert len(after['tables'])==len(before['tables'])+1 and len(after['functions']['items'])==len(before['functions']['items'])+1
ns['save']('after-corrected-AX.json',after)
appenv=dict(env);appurl=f'postgresql+asyncpg://apex_user@/{fresh}?host={root}&port={port}'
for key in ['DATABASE_URL','APEX_PHASE7D_TEST_DATABASE_URL','APEX_PHASE7C_TEST_DATABASE_URL']:appenv[key]=appurl
appenv['PYTHONPATH']=str(source/'backend')+':'+str(source/'backend/tests')
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in appenv.items()],python,'-m','pytest','-p','no:cacheprovider','-q',str(source/'backend/tests/test_phase11_checkout_admission_foundation.py')]
completed=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=180)
(out/'corrected-foundation-tests.log').write_text(completed.stdout+completed.stderr)
assert completed.returncode==0,'Prepared foundation tests failed; retain sibling and original diagnostics'

assert ns['snapshot'](database,final)==donor,'Donor changed; no restore/reset'
assert ns['process']()==process_before
result={'synthetic_only':True,'source':str(source),'failed_source_preserved':str(failed),'new_database':fresh,'old_tables_functions_owners_preserved':True,'clean_AW_donor_unchanged':True,'migration_head':'p11ax_checkout_admission','test_exit_code':completed.returncode,'release_acceptance':False,'writer_enforcement':False,'private_diagnostics':str(private)}
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
