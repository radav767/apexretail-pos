"""ROOT ONLY: exact reviewed public-cost redaction overlay; no AV/old DTO changes.
Actions: baseline (diagnostic expected failure), refresh (ONE code file), tests
(ONLY new privacy case), inspect. No migration/start/stop/restore/reset/stamp.
"""
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
assert os.geteuid()==0,'Coordinator execution only'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;helper=out/'qualify-api.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='306a7f39a408e551b43c5e3dddac535ed6c33427a7cdfaaece88169313383264'
# Keep the reviewed runtime/path/owner/DSN/no-worker/status safeguards. Replace
# ONLY its old workspace-file loop with explicit old+single-new-file checks below;
# otherwise a deliberate reviewed overlay cannot coexist with historical evidence.
nodes=[];removed=0
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='action' and isinstance(node.test.comparators[0],ast.Constant) and node.test.comparators[0].value=='prepare':break
 if isinstance(node,ast.For) and isinstance(node.target,ast.Tuple) and [item.id for item in node.target.elts]==['name','digest']:
  assert ast.unparse(node.iter)=="manifest['files'].items()";removed+=1;continue
 nodes.append(node)
else:raise AssertionError('Reviewed qualifier action boundary changed')
assert removed==1
namespace={'__file__':str(helper),'__name__':'_privacy_read_only_bound_control'};argv=sys.argv[:]
try:sys.argv=[str(helper),'inspect'];exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),namespace)
finally:sys.argv=argv
assert namespace['status'].returncode==0,'Reserved accepted AV must already run; no startup here'
private=namespace['private'];root=namespace['root'];pg=namespace['pg'];base=namespace['base'];cmd=namespace['cmd']
pointer=Path('/tmp/phase11-split-capture-state.json');state=json.loads(pointer.read_text());source=Path(state['source'])
assert state['synthetic_only'] and str(source).startswith('/tmp/apex-phase11-split-capture-source-') and source.resolve()==source and not source.is_symlink()
manifest=json.loads((out/'SOURCE.json').read_text());baseline_sha=hashlib.sha256((out/'SOURCE.json').read_bytes()).hexdigest();assert state['owned_manifest_sha256']==baseline_sha
binding_path=out/'PRIVACY-SOURCE.json';binding=json.loads(binding_path.read_text());assert binding['accepted_source_manifest_sha256']==baseline_sha
assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'Privacy runner binding differs'
changed=binding['changed_file'];assert changed=='backend/app/sales/split_capture_review.py' and binding['before_sha256']==manifest['files'][changed]
old=out/'before-cost-redaction-review.py.txt';new=repo/changed;target=source/changed;fixture=repo/binding['fixture']
assert hashlib.sha256(old.read_bytes()).hexdigest()==binding['before_sha256']
assert hashlib.sha256(new.read_bytes()).hexdigest()==binding['after_sha256']
assert hashlib.sha256(fixture.read_bytes()).hexdigest()==binding['fixture_sha256']
for name,digest in manifest['files'].items():
 if name==changed:continue
 assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,'Unreviewed workspace change: '+name
 if name.startswith('backend/'):assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,'Unreviewed runtime change: '+name
for name,digest in state['shared'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
assert not (source/'backend/.env').exists()
# This overlay changes only one new projection helper and its single public
# return call. Internal source dict/digest/native/proof paths must remain exact.
old_ast=ast.parse(old.read_text());new_ast=ast.parse(new.read_text());helpers=[node for node in new_ast.body if isinstance(node,ast.FunctionDef) and node.name=='public_review_items'];assert len(helpers)==1
new_ast.body=[node for node in new_ast.body if node is not helpers[0]]
class UndoPublicProjection(ast.NodeTransformer):
 changes=0
 def visit_Call(self,node):
  if isinstance(node.func,ast.Name) and node.func.id=='public_review_items':
   assert len(node.args)==2 and isinstance(node.args[0],ast.Name) and node.args[0].id=='items' and isinstance(node.args[1],ast.Name) and node.args[1].id=='actor' and not node.keywords
   self.changes+=1;return ast.copy_location(ast.Name(id='items',ctx=ast.Load()),node)
  return self.generic_visit(node)
undo=UndoPublicProjection();new_ast=undo.visit(new_ast);assert undo.changes==1 and ast.dump(new_ast)==ast.dump(old_ast),'Overlay changed internal source/writer/identity paths'
def query(sql):
 raw=cmd(base+[pg+'psql','-h',str(root),'-p','55450','-d',private['database'],'-At','-v','ON_ERROR_STOP=1','-c','SET default_transaction_read_only=on; '+sql]).stdout
 return '\n'.join(line for line in raw.splitlines() if line!='SET').strip()
assert query("SELECT current_database()||'|'||current_user||'|'||current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype')")=='apexretail_phase7c_test_phase7e|postgres|UTF8|C|C'
assert query("SELECT current_setting('data_directory')||'|'||current_setting('listen_addresses')||'|'||current_setting('port')||'|'||current_setting('unix_socket_directories')")==str(root/'data')+'||55450|'+str(root)
assert query('SELECT version_num FROM alembic_version')=='p11av_split_capture'
assert query("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")=='0'
function_query="SELECT COALESCE(jsonb_object_agg(identity,md5(body)),'{}') FROM (SELECT p.oid::regprocedure::text identity,pg_get_functiondef(p.oid) body FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f') s"
accepted_functions=json.loads((out/'AV-after.json').read_text())['functions'];assert json.loads(query(function_query))==accepted_functions,'Actual accepted SQL guards differ'
current=hashlib.sha256(target.read_bytes()).hexdigest();assert current in {binding['before_sha256'],binding['after_sha256']},'Runtime has an unreviewed change'
action=sys.argv[1] if len(sys.argv)>1 else 'inspect';assert action in {'baseline','refresh','tests','inspect'}
if action=='inspect':
 print(json.dumps({'synthetic_only':True,'actual_AV':True,'public_overlay_applied':current==binding['after_sha256'],'accepted_SOURCE_preserved':True,'SQL_guards_unchanged':True}));raise SystemExit()
if action=='refresh':
 assert current==binding['before_sha256'],'Overlay already applied: inspect; no silent rewrite'
 assert not state.get('privacy_overlay'),'Existing overlay custody: inspect'
 backup=Path(state['private'])/'review-before-privacy.py';assert not backup.exists();backup.write_bytes(target.read_bytes());backup.chmod(0o600)
 info=target.stat();assert info.st_uid==os.geteuid() and info.st_gid==os.getegid(),'Do not change original isolated source owner/group'
 fd,temporary=tempfile.mkstemp(prefix='.phase11-public-projection-',dir=target.parent)
 with os.fdopen(fd,'wb') as handle:handle.write(new.read_bytes())
 os.chmod(temporary,info.st_mode & 0o777);os.replace(temporary,target)
 state['privacy_overlay']={**binding,'binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest(),'qualified':False}
 pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
 assert hashlib.sha256(target.read_bytes()).hexdigest()==binding['after_sha256'] and json.loads(query(function_query))==accepted_functions
 (out/'privacy-refresh-result.json').write_text(json.dumps({'synthetic_only':True,'before_sha256':binding['before_sha256'],'after_sha256':binding['after_sha256'],'changed_file':changed,'internal_source_hash_native_wrapper_writer_ast_unchanged':True,'accepted_SOURCE_preserved':True,'AV_SQL_guards_unchanged':True,'source_owner_group_mode_preserved':True,'no_business_or_production_changes':True},indent=2)+'\n')
 print('Applied ONLY reviewed isolated public projection; internal hash/writer/native/proof AST and all SQL guards unchanged');raise SystemExit()
if action=='baseline':assert current==binding['before_sha256'],'Diagnostic baseline requires original accepted runtime'
else:
 assert current==binding['after_sha256'] and state['privacy_overlay']['binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
log=out/('privacy-baseline.log' if action=='baseline' else 'privacy-tests.log');result_file=out/('privacy-baseline-result.json' if action=='baseline' else 'privacy-result.json');assert not log.exists() and not result_file.exists(),'Preserve prior result before repeat'
runtime_fixture=source/binding['fixture']
if runtime_fixture.exists():assert runtime_fixture.read_bytes()==fixture.read_bytes()
else:shutil.copy2(fixture,runtime_fixture)
env={**private['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'disabled','COLLECTION_REFUND_MODE':'disabled','SPLIT_COLLECTION_REFUND_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DISPATCH_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled'}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','pytest','-p','no:cacheprovider','-q',str(runtime_fixture)]
completed=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);output=completed.stdout+completed.stderr;log.write_text(output)
assert json.loads(query(function_query))==accepted_functions,'SQL guards changed during target test'
observed_leak=action=='baseline' and completed.returncode==1 and all(term in output for term in ['AssertionError','unit_cost','line_cost','cost_snapshot_available'])
result_file.write_text(json.dumps({'synthetic_only':True,'action':action,'baseline_expected_cost_leak_observed':observed_leak,'exit_code':completed.returncode,'privacy_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest(),'effective_review_sha256':current,'fixture_sha256':binding['fixture_sha256'],'accepted_source_manifest_sha256':baseline_sha,'qualified':action=='tests' and completed.returncode==0,'AV_SQL_guards_unchanged':True,'provider_invoked':False,'production_changed':False,'first_party_shell_acceptance':False},indent=2)+'\n')
print(output)
if action=='baseline':assert observed_leak,'Baseline failed for another reason; no privacy defect acceptance inferred';print('Expected diagnostic privacy failure observed; feature remains unqualified');raise SystemExit()
raise SystemExit(completed.returncode)
