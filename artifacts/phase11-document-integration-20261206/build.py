"""Build the coordinated shells in a new owned copy with effective public keys."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json');ring_hash=hashlib.sha256(ring.read_bytes()).hexdigest();assert ring_hash=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
root=Path(tempfile.mkdtemp(prefix='apex-phase11-programme-integrated-'));source=root/'source';source.mkdir()
base=Path('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source');inputs={}
for app in ['pos-web','backoffice']:
 target=source/app;target.mkdir()
 for directory in ['src','public','scripts','tests']:
  if (repo/app/directory).exists():shutil.copytree(repo/app/directory,target/directory,symlinks=False)
 for file in (repo/app).iterdir():
  if file.is_file() and file.suffix in ['.json','.ts','.html','.js','.mjs']:shutil.copy2(file,target/file.name)
 assert (base/app/'node_modules').is_dir() and not (base/app/'node_modules').is_symlink()
 assert (base/app/'package-lock.json').read_bytes()==(repo/app/'package-lock.json').read_bytes()
 shutil.copytree(base/app/'node_modules',target/'node_modules',symlinks=True)
 for link in (target/'node_modules').rglob('*'):
  if link.is_symlink():assert link.resolve().is_relative_to(target/'node_modules')
 for p in target.rglob('*'):
  if p.is_file() and 'node_modules' not in p.parts:inputs[str(p.relative_to(source))]=hashlib.sha256(p.read_bytes()).hexdigest()
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
results={}
for app in ['backoffice']:
 with (out/f'{app}-build.log').open('w') as log:r=subprocess.run(['npm','run','build'],cwd=source/app,env=env,stdout=log,stderr=subprocess.STDOUT)
 results[app]={'exit_code':r.returncode}
 if r.returncode:break
state={'source':str(source),'results':results,'input_sha256':inputs,'effective_public_ring_sha256':ring_hash,'production_origins':True,'production_deployed':False}
Path('/tmp/phase11-document-integration-build.json').write_text(json.dumps(state,indent=2)+'\n');(out/'build-result.json').write_text(json.dumps(state,indent=2)+'\n')
assert len(results)==1 and all(v['exit_code']==0 for v in results.values()),'Inspect owned build logs'
print('Changed Backoffice isolated production-origin build passes; POS source unchanged, no deployment')
