"""Coordinator-only supplemental case using already qualified frozen candidate."""
import ast,hashlib,json,os,shutil,sys,tempfile
from pathlib import Path
assert os.geteuid()==0
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
out=Path(__file__).resolve().parent
previous=Path('/tmp/apexpos-phase11-capture-print-source-20261216/qualify-source.py')
assert sha(previous)=='8c81c621ed011979c7c9372f9239c30d1bfcecd79b7737be4c1c005c75d41a5a'
nodes=[]
for node in ast.parse(previous.read_text()).body:
    if isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='action':break
    nodes.append(node)
else:raise AssertionError('Reviewed qualifier boundary changed')
control_ns={'__file__':str(previous),'__name__':'_capture_print_frozen'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(previous),'exec'),control_ns)
control=control_ns['control'];assert control['preflight']()=='p11aw_split_capture_receipt'
old_pointer=Path('/tmp/phase11-capture-print-source-state.json');old=json.loads(old_pointer.read_text());old_source=Path(old['source'])
assert old['synthetic_only'] and str(old_source)=='/tmp/apex-phase11-capture-print-source-htdz4k5x' and old_source.resolve()==old_source
assert old['binding_sha256']==sha(previous.parent/'QUALIFICATION-SOURCE.json')
for name,digest in old['sealed_backend'].items():assert sha(old_source/name)==digest
result=json.loads((previous.parent/'capture-print-source-result.json').read_text());assert result['exit_code']==0 and result['source']==str(old_source)
fixture='test_phase11_capture_print_after_refund.py';manifest=json.loads((out/'HANDOFF.json').read_text())
assert sha(out/fixture)==manifest['fixture_sha256'] and sha(Path(__file__))==manifest['runner_sha256']
binding_path=out/'REFUND-SOURCE.json';pointer=Path('/tmp/phase11-capture-print-refund-state.json');action=sys.argv[1];assert action in {'prepare','tests'}
if action=='prepare':
    assert not pointer.exists() and not binding_path.exists() and shutil.disk_usage('/tmp').free>5*1024**3
    source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-print-refund-source-'));source.chmod(0o755)
    for name,digest in old['sealed_backend'].items():
        rel=Path(name);assert rel.parts[0]=='backend' and '..' not in rel.parts and not any(p.startswith('.env') for p in rel.parts)
        original=old_source/name;assert original.is_file() and not original.is_symlink()
        target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
    target=source/'backend/tests'/fixture;assert not target.exists();shutil.copy2(out/fixture,target)
    binding={'synthetic_only':True,'qualified_source':str(old_source),'source_binding_sha256':old['binding_sha256'],'fixture_sha256':sha(out/fixture),'runner_sha256':sha(Path(__file__)),'schema_changed':False,'one_supplemental_case_only':True}
    binding_path.write_text(json.dumps(binding,indent=2)+'\n')
    state={'synthetic_only':True,'source':str(source),'sealed_backend':{str(p.relative_to(source)):sha(p) for p in (source/'backend').rglob('*') if p.is_file()},'binding_sha256':sha(binding_path)}
    pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600);print('Prepared one supplemental actual refund case; frozen qualified backend unchanged');raise SystemExit()
state=json.loads(pointer.read_text());source=Path(state['source']);binding=json.loads(binding_path.read_text())
assert state['synthetic_only'] and source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-print-refund-source-')
assert state['binding_sha256']==sha(binding_path) and binding['runner_sha256']==sha(Path(__file__))
for name,digest in state['sealed_backend'].items():assert sha(source/name)==digest
before=control['controls']()['functions'];test=control['test'];test.__globals__.update(state=state,binding_path=binding_path,out=out)
test(source,[fixture],'capture-print-after-refund')
assert control['controls']()['functions']==before
assert control['preflight']()=='p11aw_split_capture_receipt'
