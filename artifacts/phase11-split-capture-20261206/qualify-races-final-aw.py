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
binding_path=artifact/'RACE-AW-SOURCE.json';binding=json.loads(binding_path.read_text());assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
assert hashlib.sha256((artifact/'FINAL-BACKEND-IMPORT.json').read_bytes()).hexdigest()==binding['accepted_backend_import_sha256']
for name,digest in binding['files'].items():assert hashlib.sha256((workspace/name).read_bytes()).hexdigest()==digest
old_state=json.loads(Path('/tmp/phase11-capture-receipt-foreign-state.json').read_text());assert old_state['synthetic_only'] and old_state['foreign_binding_sha256']=='fa9258b802500ed567108998779e588d7b6c8003f031b8539968db254c816153'
assert json.loads((artifact/'receipt-foreign-only-result.json').read_text())['exit_code']==0
old_source=Path(old_state['source']);assert old_source.resolve()==old_source and str(old_source).startswith('/tmp/apex-phase11-capture-receipt-foreign-source-')
for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
pointer=Path('/tmp/phase11-capture-race-aw-state.json');action=sys.argv[1];assert action in {'prepare','tests'}
if action=='prepare':
 assert not pointer.exists();assert shutil.disk_usage('/tmp').free>5*1024**3
 source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-race-aw-source-'));source.chmod(0o755)
 for name,digest in old_state['sealed_backend'].items():
  relative=Path(name);assert relative.parts[0]=='backend' and '..' not in relative.parts and '.env' not in relative.parts
  original=old_source/relative;assert original.is_file() and not original.is_symlink() and original.resolve()==original
  target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
 target_name='backend/tests/test_phase11_split_capture_api.py';assert target_name in old_state['sealed_backend']
 assert old_state['sealed_backend'][target_name]==binding['original_base_fixture_sha256']
 shutil.copy2(workspace/binding['base_overlay_path'],source/target_name)
 race_name='backend/tests/test_phase11_split_capture_concurrency.py';assert binding['files'][race_name]=='6e6ba8e2832e15c8985d60c3a82dd2af9ba186477e0b190e41ec860126530830'
 original_race=workspace/race_name;assert original_race.is_file() and not original_race.is_symlink();target_race=source/race_name
 if target_race.exists():assert not target_race.is_symlink() and hashlib.sha256(target_race.read_bytes()).hexdigest()==binding['files'][race_name]
 else:target_race.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original_race,target_race)
 for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
 state={**old_state,'source':str(source),'previous_source':str(old_source),'sealed_backend':{str(f.relative_to(source)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (source/'backend').rglob('*') if f.is_file()},'race_aw_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
 pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600);print('Fresh synthetic base fixture configuration only; no app/SQL/mode changes');raise SystemExit()
state=json.loads(pointer.read_text());source=Path(state['source']);assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-race-aw-source-');assert state['race_aw_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
before=control_env['controls']()['functions'];target=control_env['test'];target.__globals__.update(state=state,binding_path=binding_path)
target(source,['test_phase11_split_capture_concurrency.py'],'capture-races-final-aw')
assert control_env['controls']()['functions']==before,'SQL guards changed during saved-read qualification'
