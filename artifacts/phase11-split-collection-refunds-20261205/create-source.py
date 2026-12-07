"""Copy only public source/config; apply reviewed shared patch off the lead tree."""
import hashlib,json,runpy,shutil,tempfile,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;root=Path(tempfile.mkdtemp(prefix='apex-phase11-split-collection-source-'));root.chmod(0o755);backend=root/'backend';backend.mkdir()
for directory in ['app','tests','migrations']:shutil.copytree(lead/'backend'/directory,backend/directory,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
shutil.copy2(lead/'backend/alembic.ini',backend/'alembic.ini');assert not (backend/'.env').exists()
owned=['backend/app/accounting/split_collection_refunds.py','backend/app/sales/split_collection_schema.py','backend/app/sales/split_collection_refunds.py','backend/app/models/split_collection_refund.py','backend/migrations/versions/p11au_split_credit_refunds.py','backend/tests/test_phase11_split_collection_domain.py']
for path in owned:target=root/path;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/path,target)
wiring=runpy.run_path(str(out/'integration-patch.py'))
for path,text in wiring['files'].items():target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
predecessors=['p11ar_accounting_outbox.py','p11as_document_mail.py','p11at_print_bridge_grants.py']
hashes={name:hashlib.sha256((lead/'backend/migrations/versions'/name).read_bytes()).hexdigest() for name in predecessors}
for name,digest in hashes.items():assert hashlib.sha256((backend/'migrations/versions'/name).read_bytes()).hexdigest()==digest
state={'source':str(root),'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=lead,text=True).strip(),'owned':{path:hashlib.sha256((repo/path).read_bytes()).hexdigest() for path in owned},'genuine_predecessors':hashes,'candidate_AU':hashlib.sha256((repo/'backend/migrations/versions/p11au_split_credit_refunds.py').read_bytes()).hexdigest(),'shared_worktree_changed':False,'database_changed':False};Path('/tmp/phase11-split-collection-state.json').write_text(json.dumps(state));Path('/tmp/phase11-split-collection-state.json').chmod(0o600);(out/'source.json').write_text(json.dumps(state,indent=2)+'\n');print('Owned source copy ready; database untouched')
