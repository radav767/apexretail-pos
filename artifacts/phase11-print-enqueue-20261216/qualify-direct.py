"""Reviewed synthetic-only print enqueue correction; preserve baseline and SQL."""
import ast,hashlib,json,os,shutil,sys,tempfile
from pathlib import Path
assert os.geteuid()==0
out=Path(__file__).resolve().parent;repo=Path('/tmp/apexpos-phase11')
helper=repo/'artifacts/phase11-split-capture-20261206/qualify-receipt.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='0a4d0a065a36fedfe471518fcb3cea92107201fcfb7d74ba057c000d3030b089'
nodes=[]
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='binding_path' for t in node.targets):break
    nodes.append(node)
else:raise AssertionError('Reviewed boundary changed')
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.FunctionDef) and node.name in {'query','preflight','controls','test'}:nodes.append(node)
control={'__file__':str(helper),'__name__':'_fixed_print_controls'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),control)
assert control['preflight']()=='p11aw_split_capture_receipt'
assert json.loads((out/'baseline-observed.json').read_text())['observed_defect_reproduced']
old=json.loads(Path('/tmp/phase11-print-enqueue-boundary-state.json').read_text());old_source=Path(old['source'])
assert old['synthetic_only'] and old_source.resolve()==old_source and str(old_source).startswith('/tmp/apex-phase11-print-enqueue-boundary-source-')
for name,digest in old['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
module='backend/app/printing/service.py';fixture='backend/tests/test_phase11_print_enqueue_direct.py'
binding_path=out/'DIRECT-SOURCE.json';pointer=Path('/tmp/phase11-print-enqueue-direct-state.json');action=sys.argv[1]
assert action in {'prepare','tests'}
files={module:hashlib.sha256((repo/module).read_bytes()).hexdigest(),fixture:hashlib.sha256((out/Path(fixture).name).read_bytes()).hexdigest()}
if action=='prepare':
    assert not pointer.exists() and not binding_path.exists() and shutil.disk_usage('/tmp').free>5*1024**3
    source=Path(tempfile.mkdtemp(prefix='apex-phase11-print-enqueue-fixed-source-'));source.chmod(0o755)
    for name,digest in old['sealed_backend'].items():
        rel=Path(name);assert rel.parts[0]=='backend' and '..' not in rel.parts and not any(p.startswith('.env') for p in rel.parts)
        original=old_source/name;assert original.is_file() and not original.is_symlink()
        target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
    shutil.copy2(repo/module,source/module);shutil.copy2(out/Path(fixture).name,source/fixture)
    binding={'synthetic_only':True,'baseline_source_preserved':str(old_source),'files':files,'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'schema_changed':False}
    binding_path.write_text(json.dumps(binding,indent=2)+'\n')
    state={**old,'source':str(source),'sealed_backend':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (source/'backend').rglob('*') if p.is_file()},'fixed_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
    pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
    print('Prepared separate one-module print fix and5synthetic cases; baseline and SQL unchanged');raise SystemExit()
state=json.loads(pointer.read_text());source=Path(state['source']);binding=json.loads(binding_path.read_text())
assert state['synthetic_only'] and source.resolve()==source and str(source).startswith('/tmp/apex-phase11-print-enqueue-fixed-source-')
assert state['fixed_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest() and binding['files']==files
assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
before=control['controls']()['functions'];test=control['test'];test.__globals__.update(state=state,binding_path=binding_path,out=out)
test(source,[Path(fixture).name],'print-enqueue-direct',selection='direct_service_denial')
assert control['controls']()['functions']==before,'SQL guard definitions changed'
