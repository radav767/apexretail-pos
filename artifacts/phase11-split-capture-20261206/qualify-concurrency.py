"""ROOT ONLY: NEW tests against retained accepted AV55450, no migration/source edits.
Copy only the new fixture. Original six accepted API cases are not selected.
"""
import ast,hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
assert os.geteuid()==0,'Coordinator execution only'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent
helper=out/'qualify-api.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='306a7f39a408e551b43c5e3dddac535ed6c33427a7cdfaaece88169313383264'
# Reuse only the reviewed root/owner/runtime/DSN/no-worker/status read-only
# preamble; stop BEFORE its first action (prepare/migrate/test) branch.
nodes=[];replaced_workspace_loop=0
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='action' and isinstance(node.test.comparators[0],ast.Constant) and node.test.comparators[0].value=='prepare':break
 if isinstance(node,ast.For) and isinstance(node.target,ast.Tuple) and [part.id for part in node.target.elts]==['name','digest']:
  assert ast.unparse(node.iter)=="manifest['files'].items()";replaced_workspace_loop+=1;continue
 nodes.append(node)
else:raise AssertionError('Reviewed qualifier action boundary changed')
assert replaced_workspace_loop==1 # checked explicitly against qualified privacy overlay below
namespace={'__file__':str(helper),'__name__':'_read_only_accepted_AV_control'}
original_argv=sys.argv[:]
try:
 sys.argv=[str(helper),'inspect'];exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),namespace)
finally:sys.argv=original_argv
assert namespace['status'].returncode==0,'Reserved AV must already be running; no startup/restart here'
private=namespace['private'];root=namespace['root'];pg=namespace['pg'];base=namespace['base'];cmd=namespace['cmd']
state=json.loads(Path('/tmp/phase11-split-capture-state.json').read_text());source=Path(state['source'])
assert state['synthetic_only'] and str(source).startswith('/tmp/apex-phase11-split-capture-source-') and not source.is_symlink() and source.resolve()==source
baseline=out/'SOURCE.json';assert state['owned_manifest_sha256']==hashlib.sha256(baseline.read_bytes()).hexdigest()
manifest=json.loads(baseline.read_text())
# Financial/concurrency source stays frozen except the separately demonstrated,
# reviewed and actually qualified public-cost redaction. Refuse the known leaky
# baseline or any unaccepted overlay; never rewrite historical SOURCE evidence.
privacy_path=out/'PRIVACY-SOURCE.json';privacy=json.loads(privacy_path.read_text());qualification=json.loads((out/'privacy-result.json').read_text())
assert privacy['accepted_source_manifest_sha256']==hashlib.sha256(baseline.read_bytes()).hexdigest()
assert privacy['changed_file']=='backend/app/sales/split_capture_review.py' and privacy['before_sha256']==manifest['files'][privacy['changed_file']]
assert privacy['after_sha256']=='53af272f49987efed2e82f78f96fca572daf79cdd43248556c9a08eb1e111198'
assert state['privacy_overlay']['binding_sha256']==hashlib.sha256(privacy_path.read_bytes()).hexdigest()
assert qualification['qualified'] and qualification['exit_code']==0 and qualification['privacy_binding_sha256']==hashlib.sha256(privacy_path.read_bytes()).hexdigest() and qualification['effective_review_sha256']==privacy['after_sha256'],'Privacy overlay must pass its actual target case first'
effective={**manifest['files'],privacy['changed_file']:privacy['after_sha256']}
for name,digest in effective.items():
 assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest
 if name.startswith('backend/'):assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,'Accepted runtime drift'
for name,digest in state['shared'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
assert manifest['files']['backend/migrations/versions/p11av_split_capture.py']=='8a7774b7d4674f143b491a49a65fe0b0aafe4cbb9a9c2d38b9919b15d7acd536'
assert not (source/'backend/.env').exists()
new=json.loads((out/'CONCURRENCY-SOURCE.json').read_text());assert new['accepted_source_manifest_sha256']==hashlib.sha256(baseline.read_bytes()).hexdigest()
assert new['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'Selective runner binding differs'
fixture=repo/new['fixture'];assert hashlib.sha256(fixture.read_bytes()).hexdigest()==new['fixture_sha256']
def query(sql):
 answer=cmd(base+[pg+'psql','-h',str(root),'-p','55450','-d',private['database'],'-At','-v','ON_ERROR_STOP=1','-c','SET default_transaction_read_only=on; '+sql]).stdout
 return '\n'.join(line for line in answer.splitlines() if line!='SET').strip()
assert query("SELECT current_database()||'|'||current_user||'|'||current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype')")=='apexretail_phase7c_test_phase7e|postgres|UTF8|C|C'
assert query("SELECT current_setting('data_directory')||'|'||current_setting('listen_addresses')||'|'||current_setting('port')||'|'||current_setting('unix_socket_directories')")==str(root/'data')+'||55450|'+str(root)
assert query('SELECT version_num FROM alembic_version')=='p11av_split_capture'
assert query("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")=='0','Reserved synthetic DB has other clients'
function_query="SELECT COALESCE(jsonb_object_agg(identity,md5(body)),'{}') FROM (SELECT p.oid::regprocedure::text identity,pg_get_functiondef(p.oid) body FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f') s"
accepted_functions=json.loads((out/'AV-after.json').read_text())['functions'];assert json.loads(query(function_query))==accepted_functions,'Accepted AV/legacy SQL guards drifted'
selection=sys.argv[1] if len(sys.argv)>1 else 'all';assert selection in {'all','commands','stock','authority'}
filters={'commands':'duplicate_capture or capture_cancel or cancel_native_v2','stock':'review_waits_actual_stock_owner','authority':'after_real_shift_wait'}
log=out/('concurrency-'+selection+'.log');result_path=out/('concurrency-'+selection+'-result.json');assert not log.exists() and not result_path.exists(),'Existing evidence: inspect/preserve before repeat'
target=source/new['fixture']
if target.exists():assert target.read_bytes()==fixture.read_bytes(),'Existing race fixture differs; do not overwrite'
else:shutil.copy2(fixture,target)
env={**private['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'disabled','COLLECTION_REFUND_MODE':'disabled','SPLIT_COLLECTION_REFUND_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DISPATCH_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled'}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','pytest','-p','no:cacheprovider','-q','-s',str(target),*(['-k',filters[selection]] if selection!='all' else [])]
completed=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);log.write_text(completed.stdout+completed.stderr)
assert json.loads(query(function_query))==accepted_functions,'SQL guards changed during new race tests'
result_path.write_text(json.dumps({'synthetic_only':True,'accepted_source_manifest_sha256':hashlib.sha256(baseline.read_bytes()).hexdigest(),'fixture_sha256':new['fixture_sha256'],'qualified_privacy_binding_sha256':hashlib.sha256(privacy_path.read_bytes()).hexdigest(),'source_lead_head':state['lead_head'],'candidate_AV_sha256':manifest['files']['backend/migrations/versions/p11av_split_capture.py'],'selection':selection,'exit_code':completed.returncode,'independent_sessions':True,'actual_blocked_wait_observation_required':True,'original_guard_functions_unchanged':True,'durable_synthetic_seed_retained':True,'no_migration_reset_restore_or_source_feature_changes':True,'provider_invoked':False,'production_changed':False,'first_party_shell_acceptance':False},indent=2)+'\n')
print(completed.stdout+completed.stderr);raise SystemExit(completed.returncode)
