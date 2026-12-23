"""Prepare a NEW disposable staging identity and exact committed source; no live inputs."""
import io,tarfile,json,subprocess,hashlib,tempfile,shutil,os
from pathlib import Path
SOURCE='9b252a859822a670af1f0bc2bd32c22c8d87bbae'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()==SOURCE
root=Path(tempfile.mkdtemp(prefix='apexpos-operator-20261223-'));root.chmod(0o755)
source=root/'source';source.mkdir();private=root/'private';private.mkdir(mode=0o700)
files=subprocess.check_output(['git','ls-tree','-r','--name-only',SOURCE],cwd=repo,text=True).splitlines();selected=[]
for name in files:
 p=Path(name)
 if name.startswith(('backend/app/','backend/migrations/')) or name=='backend/alembic.ini' or name.startswith('backend/requirements'):
  selected.append(name)
 elif p.parts[0] in ['pos-web','backoffice'] and (len(p.parts)>2 and p.parts[1] in ['src','public','scripts'] or len(p.parts)==2 and p.suffix in ['.json','.ts','.html','.js','.mjs']):selected.append(name)
blob=subprocess.check_output(['git','archive',SOURCE,*selected],cwd=repo)
with tarfile.open(fileobj=io.BytesIO(blob)) as archive:
 for member in archive:
  assert not member.issym() and not member.islnk() and not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
  archive.extract(member,source)
manifest={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in selected}
runtime_donor=Path('/tmp/apex-phase11-guard-payload-_jbxgmaq/venv')
shutil.copytree(runtime_donor,root/'runtime',symlinks=True)
for app in ['pos-web','backoffice']:
 donor=Path('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source')/app
 assert (donor/'package-lock.json').read_bytes()==(source/app/'package-lock.json').read_bytes()
 shutil.copytree(donor/'node_modules',source/app/'node_modules',symlinks=True)
 for link in (source/app/'node_modules').rglob('*'):
  if link.is_symlink():assert link.resolve().is_relative_to(source/app/'node_modules')
state={'environment_id':root.name,'root':str(root),'source':str(source),'source_commit':SOURCE,'source_tree':subprocess.check_output(['git','rev-parse',SOURCE+'^{tree}'],cwd=repo,text=True).strip(),'source_sha256':manifest,'runtime':str(root/'runtime/bin/python'),'runtime_donor':str(runtime_donor),'runtime_python_sha256':hashlib.sha256((root/'runtime/bin/python').read_bytes()).hexdigest(),'pos_url':'https://localhost:18443/pos/','backoffice_url':'https://localhost:18443/','gateway_bind':'127.0.0.1:18443','api_bind':'127.0.0.1:18445','postgres_port':55461,'database':'phase11_operator_synthetic','public_exposure':False,'financial_modes_enabled':False,'provider_workers_enabled':False,'production_changed':False}
(out/'environment.json').write_text(json.dumps(state,indent=2)+'\n')
(root/'identity.json').write_text(json.dumps({k:v for k,v in state.items() if k!='source_sha256'},indent=2)+'\n')
print(root,flush=True)
