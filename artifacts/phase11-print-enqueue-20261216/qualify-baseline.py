"""ROOT ONLY. Reproduce one observed enqueue wait risk, never a provider/print action."""
import ast,hashlib,json,os,shutil,sys,tempfile
from pathlib import Path
assert os.geteuid()==0,'Coordinator inspection/execution only'
out=Path(__file__).resolve().parent;repo=Path('/tmp/apexpos-phase11')
helper=repo/'artifacts/phase11-split-capture-20261206/qualify-receipt.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='0a4d0a065a36fedfe471518fcb3cea92107201fcfb7d74ba057c000d3030b089'
nodes=[]
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='binding_path' for t in node.targets):break
    nodes.append(node)
else:raise AssertionError('Reviewed readonly preamble boundary changed')
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.FunctionDef) and node.name in {'query','preflight','controls','test'}:nodes.append(node)
control={'__file__':str(helper),'__name__':'_enqueue_baseline_controls'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),control)
assert control['preflight']()=='p11aw_split_capture_receipt'
binding_path=out/'BASELINE-SOURCE.json';binding=json.loads(binding_path.read_text())
assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
for name,digest in binding['root_files'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,'Main relevant boundary changed: '+name
fixture=out/'test_phase11_print_enqueue_boundary.py';assert hashlib.sha256(fixture.read_bytes()).hexdigest()==binding['fixture_sha256']
old_state=json.loads(Path('/tmp/phase11-capture-receipt-foreign-state.json').read_text())
assert old_state['synthetic_only'] and old_state['foreign_binding_sha256']=='fa9258b802500ed567108998779e588d7b6c8003f031b8539968db254c816153'
old_source=Path(old_state['source']);assert old_source.resolve()==old_source and str(old_source).startswith('/tmp/apex-phase11-capture-receipt-foreign-source-')
for name,digest in old_state['sealed_backend'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
for name,digest in binding['root_files'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest,'Historical source differs at relevant baseline: '+name
pointer=Path('/tmp/phase11-print-enqueue-boundary-state.json');action=sys.argv[1];assert action in {'prepare','baseline'}
if action=='prepare':
    assert not pointer.exists() and shutil.disk_usage('/tmp').free>5*1024**3
    source=Path(tempfile.mkdtemp(prefix='apex-phase11-print-enqueue-boundary-source-'));source.chmod(0o755)
    for name,digest in old_state['sealed_backend'].items():
        relative=Path(name);assert relative.parts[0]=='backend' and '..' not in relative.parts and not any(p.startswith('.env') for p in relative.parts)
        original=old_source/relative;assert original.is_file() and not original.is_symlink() and original.resolve()==original
        target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
    target=source/'backend/tests'/fixture.name;assert not target.exists();shutil.copy2(fixture,target)
    state={**old_state,'source':str(source),'previous_source':str(old_source),'sealed_backend':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (source/'backend').rglob('*') if p.is_file()},'enqueue_baseline_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
    pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
    print('Prepared one new fixture on unchanged relevant baseline; no DB/schema/service change');raise SystemExit()
state=json.loads(pointer.read_text());source=Path(state['source']);assert state['synthetic_only'] and state['enqueue_baseline_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-print-enqueue-boundary-source-')
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
before=control['controls']()['functions'];test=control['test'];test.__globals__.update(state=state,binding_path=binding_path,out=out)
try:test(source,[fixture.name],'print-enqueue-baseline')
except AssertionError:
    result=json.loads((out/'print-enqueue-baseline-result.json').read_text())
    assert result['exit_code']==1,'Only a genuine assertion failure can reproduce this risk'
    lines=[line.partition('SYNTHETIC_PRINT_ENQUEUE_BOUNDARY ')[2] for line in (out/'print-enqueue-baseline.log').read_text().splitlines() if line.startswith('SYNTHETIC_PRINT_ENQUEUE_BOUNDARY ')]
    assert len(lines)==1,'A startup/fixture failure is not reproduction evidence'
    observed=json.loads(lines[0]);assert observed['response_status']==200 and observed['new_print_jobs']==1 and observed['revocation_committed_before_station_release'] is True
    assert observed['legacy_payment_method']=='cash' and len({observed[k] for k in ['reader','holder','writer']})==3 and observed['holder'] in observed['blockers']
    assert control['controls']()['functions']==before
    (out/'baseline-observed.json').write_text(json.dumps({'synthetic_only':True,'observed_defect_reproduced':True,'application_acceptance_passed':False,'business_stock':'99','print_transport_invoked':False,'production_changed':False,'source_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest(),'observed':observed},indent=2)+'\n')
    print('Observed baseline defect: revoked legacy enqueue returned200 and created one job after real station wait. This is NOT acceptance.');raise SystemExit()
raise AssertionError('Baseline did not reproduce; inspect passing evidence before proposing a fix')
