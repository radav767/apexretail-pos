"""Coordinator-only: immutable receipt-source tests on exact existing synthetic AW.
No provision/migrate/restart/reset/restore/permissions or real output actions.
"""
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
assert os.geteuid()==0,'Coordinator must inspect and execute'
out=Path(__file__).resolve().parent;repo=Path('/tmp/apexpos-phase11')
helper=repo/'artifacts/phase11-split-capture-20261206/qualify-receipt.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(helper)=='0a4d0a065a36fedfe471518fcb3cea92107201fcfb7d74ba057c000d3030b089'
nodes=[]
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='binding_path' for t in node.targets):break
    nodes.append(node)
else:raise AssertionError('Reviewed helper boundary changed')
for node in ast.parse(helper.read_text()).body:
    if isinstance(node,ast.FunctionDef) and node.name in {'query','preflight','controls','test'}:nodes.append(node)
control={'__file__':str(helper),'__name__':'_capture_print_controls'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),control)
assert control['preflight']()=='p11aw_split_capture_receipt'
handoff=out/'HANDOFF.json';assert sha(handoff)=='c010628c7292f38ead76e6402029040f522071bd8e888ecbecee572c9b923f17'
manifest=json.loads(handoff.read_text())
for name,digest in manifest['files'].items():assert sha(out/name)==digest,'Proposal changed: '+name
service='backend/app/printing/service.py';module='backend/app/printing/capture_receipt_source.py';fixture='backend/tests/test_phase11_capture_print_source.py'
assert sha(repo/service)==manifest['base_service_sha256'],'Current service changed; review/rebase proposal first'
assert sha(repo/'backend/app/sales/split_capture_saved_read.py')==manifest['saved_read_dependency_sha256']
pointer=Path('/tmp/phase11-capture-print-source-state.json');binding_path=out/'QUALIFICATION-SOURCE.json';action=sys.argv[1]
assert action in {'prepare','tests'}
if action=='prepare':
    assert not pointer.exists() and not binding_path.exists(),'Preserve previous source/attempts'
    assert shutil.disk_usage('/tmp').free>5*1024**3 and not (repo/'backend/.env').exists()
    source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-print-source-'));source.chmod(0o755)
    names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend'],cwd=repo).decode().split('\0');baseline={}
    for name in sorted(set(filter(None,names))):
        rel=Path(name);original=repo/name
        assert rel.parts[0]=='backend' and '..' not in rel.parts and not any(p.startswith('.env') for p in rel.parts)
        assert not original.is_symlink()
        if not original.is_file():continue
        target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target);baseline[name]=sha(original)
    assert baseline[service]==manifest['base_service_sha256']
    for name in (module,fixture):
        assert not (source/name).exists(),'New proposal path unexpectedly exists'
        target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(out/name,target)
    # Only reviewed source-only patch, inside the newly owned copy. Dry-run must
    # apply with no fuzz or offset. No edits to the main checkout.
    args=['patch','--batch','--fuzz=0','-p1','-i',str(out/'service.patch')]
    checked=subprocess.run(args+['--dry-run'],cwd=source,capture_output=True,text=True)
    assert checked.returncode==0 and 'offset' not in checked.stdout.lower(),checked.stdout+checked.stderr
    changed=subprocess.run(args,cwd=source,capture_output=True,text=True);assert changed.returncode==0,changed.stdout+changed.stderr
    assert not list(source.rglob('*.rej')) and not list(source.rglob('*.orig'))
    sealed={str(p.relative_to(source)):sha(p) for p in (source/'backend').rglob('*') if p.is_file()}
    changed_paths={name for name in baseline if sha(source/name)!=baseline[name]};assert changed_paths=={service}
    assert set(sealed)-set(baseline)=={module,fixture}
    binding={'synthetic_only':True,'source_lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'main_backend_before':baseline,'candidate_backend':sealed,'proposal_handoff_sha256':sha(handoff),'runner_sha256':sha(Path(__file__)),'schema_changed':False,'tests_executed':False}
    binding_path.write_text(json.dumps(binding,indent=2)+'\n')
    state={'synthetic_only':True,'source':str(source),'sealed_backend':sealed,'binding_sha256':sha(binding_path)}
    pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
    print('Prepared owned current-main backend plus reviewed source adapter/service patch and four new cases; no DB/schema changes');raise SystemExit()
state=json.loads(pointer.read_text());binding=json.loads(binding_path.read_text());source=Path(state['source'])
assert state['synthetic_only'] and source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-print-source-')
assert state['binding_sha256']==sha(binding_path) and binding['runner_sha256']==sha(Path(__file__))
assert binding['proposal_handoff_sha256']==sha(handoff) and state['sealed_backend']==binding['candidate_backend']
for name,digest in state['sealed_backend'].items():assert sha(source/name)==digest,'Candidate drift: '+name
assert not (source/'backend/.env').exists()
before=control['controls']()['functions'];test=control['test'];test.__globals__.update(state=state,binding_path=binding_path,out=out)
test(source,[Path(fixture).name],'capture-print-source')
assert control['controls']()['functions']==before,'Original SQL guard definitions changed'
assert control['preflight']()=='p11aw_split_capture_receipt'
