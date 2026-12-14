"""ROOT ONLY: fresh fixture-only overlay, one failed foreign snapshot test. No SQL changes."""
import ast,hashlib,json,os,shutil,sys,tempfile
from pathlib import Path
assert os.geteuid()==0
artifact=Path(__file__).resolve().parent;workspace=artifact.parents[1];helper=artifact/'qualify-receipt.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='0a4d0a065a36fedfe471518fcb3cea92107201fcfb7d74ba057c000d3030b089'
nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='binding_path' for t in node.targets):break
 nodes.append(node)
else:raise AssertionError('Read-only boundary changed')
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.FunctionDef) and node.name in {'query','preflight','controls','test'}:nodes.append(node)
control_env={'__file__':str(helper),'__name__':'_foreign_readonly'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),control_env)
assert control_env['preflight']()=='p11aw_split_capture_receipt'
binding_path=artifact/'RECEIPT-FOREIGN-SOURCE.json';binding=json.loads(binding_path.read_text());assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
assert hashlib.sha256((artifact/'RECEIPT-CORRECTION.json').read_bytes()).hexdigest()==binding['historical_correction_binding_sha256']
assert hashlib.sha256((artifact/'repair-receipt-disclosure.py').read_bytes()).hexdigest()=='9e2115e359ff3eaf99e63a00881c8d3d9f9c1d84448d7b35c7a1f73ed618676f'
old_pointer=Path('/tmp/phase11-capture-receipt-correction-state.json');old_state=json.loads(old_pointer.read_text());assert old_state['synthetic_only'] and old_state['correction_binding_sha256']==binding['historical_correction_binding_sha256']
old_source=Path(old_state['source']);assert old_source.resolve()==old_source and str(old_source).startswith('/tmp/apex-phase11-capture-receipt-correction-source-')
for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
for name,digest in binding['files'].items():assert hashlib.sha256((workspace/name).read_bytes()).hexdigest()==digest
assert control_env['controls']()['functions']['phase11_capture_split_disclosure_v1(uuid)']['sha256']==json.loads((artifact/'AW-disclosure-repair-result.json').read_text())['after_sha256']
new_pointer=Path('/tmp/phase11-capture-receipt-foreign-state.json');action=sys.argv[1];assert action in {'prepare','tests'}
if action=='prepare':
 assert not new_pointer.exists();assert shutil.disk_usage('/tmp').free>5*1024**3
 source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-receipt-foreign-source-'));source.chmod(0o755)
 for name,digest in old_state['sealed_backend'].items():
  relative=Path(name);assert relative.parts[0]=='backend' and '..' not in relative.parts and '.env' not in relative.parts
  original=old_source/relative;assert original.is_file() and not original.is_symlink() and original.resolve()==original
  target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
 for name in binding['files']:
  assert name in old_state['sealed_backend'];assert not (workspace/name).is_symlink();shutil.copy2(workspace/name,source/name)
 for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
 state={**old_state,'source':str(source),'previous_source':str(old_source),'sealed_backend':{**old_state['sealed_backend'],**binding['files']},'foreign_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
 new_pointer.write_text(json.dumps(state,indent=2)+'\n');new_pointer.chmod(0o600);print('Fresh fixture-only overlay prepared; prior sources/pointers unchanged');raise SystemExit()
state=json.loads(new_pointer.read_text());source=Path(state['source']);assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-receipt-foreign-source-');assert state['foreign_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
# Explicit function globals: the nested legacy helper uses a different `ns`.
# Never globals().update(control_env) or ns.update(...) here.
target_test=control_env['test'];target_test.__globals__.update(state=state,binding_path=binding_path)
before=control_env['controls']()['functions']
target_test(source,['test_phase11_split_capture_receipt.py'],'receipt-foreign-only',{'APEX_CAPTURE_EXPECT_SCHEMA':'AW','APEX_CAPTURE_OLD_SEED_PATH':state['private_seed_path']},'native_foreign_places')
assert control_env['controls']()['functions']==before,'SQL guards changed during fixture-only qualification'
