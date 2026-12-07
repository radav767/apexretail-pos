"""Assemble current lead + frozen finance in an owned copy; no DB/settings/keys."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;qualified=json.loads((out/'source.json').read_text());destination=Path(tempfile.mkdtemp(prefix='apex-split-collection-shell-source-'))
owned=[*qualified['owned'],'backend/app/sales/split_collection_business_copy.py']
for path,digest in qualified['owned'].items():assert hashlib.sha256((repo/path).read_bytes()).hexdigest()==digest,'Frozen qualified finance source drift'
for part in ['app','tests','migrations']:shutil.copytree(lead/'backend'/part,destination/'backend'/part,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.env'))
shutil.copy2(lead/'backend/alembic.ini',destination/'backend/alembic.ini')
for project in ['pos-web','backoffice']:
 (destination/project).mkdir()
 for part in ['src','public','scripts','tests']:
  if (lead/project/part).exists():shutil.copytree(lead/project/part,destination/project/part)
 for path in (lead/project).iterdir():
  if path.is_file() and path.suffix in ['.json','.ts','.html','.js','.mjs']:shutil.copy2(path,destination/project/path.name)
for path in owned:(destination/path).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/path,destination/path)
shutil.copytree(repo/'pos-web/src/refunds',destination/'pos-web/src/refunds',dirs_exist_ok=True)
patches=['lead-backend.patch','lead-shift-report.patch','lead-history.patch','lead-ui-print-document.patch']
for name in patches:
 for dry in [True,False]:
  r=subprocess.run(['/usr/bin/patch','--batch','--forward','-p1','-i',str(out/name)]+(['--dry-run'] if dry else []),cwd=destination,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);assert r.returncode==0,'Current shared source changed; review patch, no blind overwrite: '+name
assert not (destination/'backend/.env').exists()
result={'source':str(destination),'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=lead,text=True).strip(),'qualified_api_lead_head':qualified['lead_head'],'candidate_AU_sha256':qualified['candidate_AU'],'patches':{p:hashlib.sha256((out/p).read_bytes()).hexdigest() for p in patches},'owned':{p:hashlib.sha256((repo/p).read_bytes()).hexdigest() for p in owned},'ui':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (repo/'pos-web/src/refunds').glob('*') if p.is_file()},'assembled_files':{str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.rglob('*') if p.is_file()},'production_or_shared_source_changed':False,'database_or_provider_invoked':False,'actual_shell_acceptance':False}
(out/'shell-source.json').write_text(json.dumps(result,indent=2)+'\n');Path('/tmp/phase11-split-collection-shell-source.json').write_text(json.dumps(result,indent=2)+'\n');print('Current lead + frozen finance assembled; no DB or shared source changed')
