"""ROOT ONLY. Separate saved-read overlay on qualified sealed foreign candidate. No migrations."""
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
control_env={'__file__':str(helper),'__name__':'_archive_readonly'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),control_env)
assert control_env['preflight']()=='p11aw_split_capture_receipt'
binding_path=artifact/'ARCHIVE-READ-SOURCE.json';binding=json.loads(binding_path.read_text());assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
assert hashlib.sha256((artifact/'FINAL-BACKEND-IMPORT.json').read_bytes()).hexdigest()==binding['accepted_backend_import_sha256']
for name,digest in binding['files'].items():assert hashlib.sha256((workspace/name).read_bytes()).hexdigest()==digest
old_state=json.loads(Path('/tmp/phase11-capture-receipt-foreign-state.json').read_text());assert old_state['synthetic_only'] and old_state['foreign_binding_sha256']=='fa9258b802500ed567108998779e588d7b6c8003f031b8539968db254c816153'
assert json.loads((artifact/'receipt-foreign-only-result.json').read_text())['exit_code']==0
old_source=Path(old_state['source']);assert old_source.resolve()==old_source and str(old_source).startswith('/tmp/apex-phase11-capture-receipt-foreign-source-')
for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
pointer=Path('/tmp/phase11-capture-archive-read-state.json');action=sys.argv[1];assert action in {'prepare','tests'}
if action=='prepare':
 assert not pointer.exists();assert shutil.disk_usage('/tmp').free>5*1024**3
 source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-archive-read-source-'));source.chmod(0o755)
 for name,digest in old_state['sealed_backend'].items():
  relative=Path(name);assert relative.parts[0]=='backend' and '..' not in relative.parts and '.env' not in relative.parts
  original=old_source/relative;assert original.is_file() and not original.is_symlink() and original.resolve()==original
  target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
 for name in binding['files']:
  if not name.startswith('backend/'):continue
  assert name not in old_state['sealed_backend'];original=workspace/name;assert original.is_file() and not original.is_symlink();target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
 main=source/'backend/app/main.py';content=main.read_text();needle='app.include_router(split_capture_router,prefix="/api")';assert content.count(needle)==1
 content=content.replace(needle,needle+'\nfrom app.sales.split_capture_saved_read import router as capture_saved_read_router\napp.include_router(capture_saved_read_router,prefix="/api")');main.write_text(content)
 for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
 state={**old_state,'source':str(source),'previous_source':str(old_source),'sealed_backend':{str(f.relative_to(source)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (source/'backend').rglob('*') if f.is_file()},'archive_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
 pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600);print('Separate saved-read module/fixture + single router registration only; no SQL/source mode changes');raise SystemExit()
state=json.loads(pointer.read_text());source=Path(state['source']);assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-archive-read-source-');assert state['archive_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
before=control_env['controls']()['functions'];target=control_env['test'];target.__globals__.update(state=state,binding_path=binding_path)
target(source,['test_phase11_split_capture_saved_read.py'],'archive-read-api',{'APEX_CAPTURE_EXPECT_SCHEMA':'AW','APEX_CAPTURE_OLD_SEED_PATH':state['private_seed_path']})
assert control_env['controls']()['functions']==before,'SQL guards changed during saved-read qualification'
