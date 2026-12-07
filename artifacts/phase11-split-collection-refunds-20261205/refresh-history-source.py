"""Root review/execute only: bounded history truthfulness; no database change."""
import ast,hashlib,json,os,shutil,subprocess
from pathlib import Path
assert os.geteuid()==0
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;helper=out/'qualify-db.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='18cb416cc3b9ef960628935da1723ef25e787e0fc89aa8f9e28e358b77e7dcf9'
nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='action' for t in node.targets):break
 nodes.append(node)
ns={'__file__':str(helper),'__name__':'_reviewed_control'};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns);ns['workers']();control=ns['control'];source=ns['source']
assert control['candidate_AU']=='3d1318654e9c526d1d6001f421a7ac74058bc95f54a5e06a8a10c73b603b9ae4'
assert not (out/'history-source-result.json').exists(),'Inspect prior source refresh; no blind repeat'
for path,digest in control['owned'].items():assert hashlib.sha256((source/path).read_bytes()).hexdigest()==digest
service='backend/app/sales/split_collection_refunds.py';addition='\nfrom .split_collection_history import router as history_router\nrouter.include_router(history_router)\n'
assert (repo/service).read_text()==(source/service).read_text()+addition,'Only new child-router wiring may change the service'
patch=out/'lead-history.patch';baseline=json.loads((out/'history-baseline.json').read_text());assert hashlib.sha256(patch.read_bytes()).hexdigest()==baseline['patch_sha256']
assert hashlib.sha256((source/baseline['file']).read_bytes()).hexdigest()==baseline['source_sha256']
for dry in [True,False]:
 r=subprocess.run(['/usr/bin/patch','--batch','--forward','-p1','-i',str(patch)]+(['--dry-run'] if dry else []),cwd=source,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);assert r.returncode==0,'No blind shared source overwrite'
paths=[service,'backend/app/sales/split_collection_history.py']
for path in paths:shutil.copy2(repo/path,source/path);control['owned'][path]=hashlib.sha256((repo/path).read_bytes()).hexdigest()
control['history_parity']={**baseline,'after_sha256':hashlib.sha256((source/baseline['file']).read_bytes()).hexdigest(),'database_changed':False}
private=Path('/tmp/phase11-split-collection-state.json');private.write_text(json.dumps(control));private.chmod(0o600);(out/'source.json').write_text(json.dumps(control,indent=2)+'\n');(out/'history-source-result.json').write_text(json.dumps({'owned':{p:control['owned'][p] for p in paths},'shared':control['history_parity'],'database_changed':False,'lead_source_changed':False,'actual_api_tests_run':False},indent=2)+'\n');print('Private history source updated only; no DB or lead change')
