"""Root review/execute: update ONLY private synthetic source; never main/DB."""
import ast,hashlib,json,os,shutil,subprocess
from pathlib import Path
assert os.geteuid()==0,'Coordinator execution only'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;helper=out/'qualify-db.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='18cb416cc3b9ef960628935da1723ef25e787e0fc89aa8f9e28e358b77e7dcf9'
nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='action' for t in node.targets):break
 nodes.append(node)
ns={'__file__':str(helper),'__name__':'_reviewed_control'};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns);ns['workers']()
control=ns['control'];source=ns['source'];patch=out/'lead-shift-report.patch'
assert control['candidate_AU']=='3d1318654e9c526d1d6001f421a7ac74058bc95f54a5e06a8a10c73b603b9ae4','Apply reviewed receipt-only new function amendment first'
assert hashlib.sha256(patch.read_bytes()).hexdigest()=='5f423295765bc2575ae0d0c14b90ceacef8e925ab8ace48c2f8a92c5d797174d'
assert not (out/'parity-source-result.json').exists(),'Already refreshed; do not apply twice'
for path,digest in control['owned'].items():assert hashlib.sha256((source/path).read_bytes()).hexdigest()==digest
files=['backend/app/sales/split_collection_refunds.py','backend/app/sales/split_collection_receipts.py','backend/app/shifts/split_collection_accounting.py','backend/app/accounting/split_collection_flows.py']
for path in files:assert (repo/path).is_file()
shared=[line[6:] for line in patch.read_text().splitlines() if line.startswith('+++ b/')]
before={p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in shared}
def apply(dry):
 args=['/usr/bin/patch','--batch','--forward','-p1','-i',str(patch)]+(['--dry-run'] if dry else [])
 r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 assert r.returncode==0,'Reviewed source patch did not apply; no blind overwrite'
apply(True);apply(False)
for path in files:
 (source/path).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/path,source/path);control['owned'][path]=hashlib.sha256((repo/path).read_bytes()).hexdigest()
after={p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in shared}
control['receipt_shift_report_parity']={'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'before':before,'after':after,'database_changed':False}
private=Path('/tmp/phase11-split-collection-state.json');private.write_text(json.dumps(control));private.chmod(0o600)
(out/'source.json').write_text(json.dumps(control,indent=2)+'\n');(out/'parity-source-result.json').write_text(json.dumps({'owned':{p:control['owned'][p] for p in files},'shared':control['receipt_shift_report_parity'],'source':str(source),'production_or_lead_source_changed':False,'database_changed':False,'actual_tests_run':False},indent=2)+'\n')
print('Private synthetic source refreshed with reviewed receipt/shift/report parity; no database changed')
