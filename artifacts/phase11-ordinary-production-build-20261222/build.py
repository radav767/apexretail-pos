"""Standard isolated frontend builds using the previously verified PUBLIC ring."""
import hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json')
donor=Path('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source')
expected='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
sha=lambda data:hashlib.sha256(data).hexdigest()
reference=repo/'artifacts/phase11-programme-integration-20261204/build-result.json'
assert json.loads(reference.read_text())['effective_public_ring_sha256']==expected
if not ring.is_file():raise SystemExit(f'Missing previously verified PUBLIC input: {ring}; reference: artifacts/phase11-programme-integration-20261204/build.py')
raw=ring.read_bytes();assert sha(raw)==expected,'Recorded PUBLIC ring hash differs'
public=json.loads(raw);assert public['version']==1 and public['keys'] and b'PRIVATE KEY' not in raw
assert all('-----BEGIN PUBLIC KEY-----' in key['public_key_pem'] and 'private' not in ' '.join(key).lower() for key in public['keys'])
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
root=Path(tempfile.mkdtemp(prefix='phase11-ordinary-production-'));source=root/'source';source.mkdir()
publicdir=root/'public-input';publicdir.mkdir();publiccopy=publicdir/'effective-public-keyring.json';publiccopy.write_bytes(raw)
commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
tracked=subprocess.check_output(['git','ls-files','-z','pos-web','backoffice'],cwd=repo).decode().split('\0')
inputs={};dependency_manifests={};dependency_summaries={}
for app in ['pos-web','backoffice']:
 target=source/app;target.mkdir()
 for name in tracked:
  if not name.startswith(app+'/'):continue
  relative=Path(name).relative_to(app)
  allowed=relative.parts[0] in ('src','public','scripts') or len(relative.parts)==1 and relative.suffix in ('.json','.ts','.html','.js','.mjs')
  if not allowed:continue
  original=repo/name;assert original.is_file() and not original.is_symlink(),f'Unexpected source link: {name}'
  contents=original.read_bytes()
  if relative.parts[0] in ('src','public'):assert b'-----BEGIN PRIVATE KEY-----' not in contents and b'-----BEGIN RSA PRIVATE KEY-----' not in contents
  dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(contents);inputs[name]=sha(contents)
 installed=donor/app/'node_modules'
 assert installed.is_dir() and not installed.is_symlink(),f'Missing owned pinned dependency copy: {installed}'
 assert (donor/app/'package-lock.json').read_bytes()==(repo/app/'package-lock.json').read_bytes(),f'Donor lock mismatch: {app}'
 lock=json.loads((repo/app/'package-lock.json').read_text())
 mismatches=[];missing=[]
 for name,metadata in lock['packages'].items():
  if not name:continue
  package=donor/app/name/'package.json'
  if not package.is_file():
   if not metadata.get('optional') and not metadata.get('os') and not metadata.get('cpu'):missing.append(name)
  elif json.loads(package.read_text()).get('version')!=metadata.get('version'):mismatches.append(name)
 assert not mismatches and not missing,{'app':app,'version_mismatches':mismatches,'missing_required':missing}
 shutil.copytree(installed,target/'node_modules',symlinks=True)
 entries={}
 for path in sorted((target/'node_modules').rglob('*')):
  rel=str(path.relative_to(target/'node_modules'))
  if path.is_symlink():
   assert path.resolve().is_relative_to(target/'node_modules'),f'Dependency link escapes copy: {path}'
   entries[rel]={'symlink':os.readlink(path)}
  elif path.is_file():entries[rel]={'sha256':sha(path.read_bytes())}
 encoded=json.dumps(entries,sort_keys=True,separators=(',',':')).encode();manifest=out/f'{app}-dependencies.json';manifest.write_bytes(encoded+b'\n')
 dependency_manifests[app]={'path':str(manifest.relative_to(repo)),'sha256':sha(manifest.read_bytes()),'entries':len(entries)}
 dependency_summaries[app]={'donor':str(donor/app),'package_lock_sha256':sha((repo/app/'package-lock.json').read_bytes()),'installed_version_mismatches':mismatches,'missing_required_packages':missing,'non_symlink_copy':True}
assert (source/'pos-web/scripts/build-production.mjs').is_file()
assert inputs['pos-web/package-lock.json']==sha((source/'pos-web/package-lock.json').read_bytes())
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':str(root),'VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(publiccopy)}
state={'source_commit':commit,'source_tree':subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=repo,text=True).strip(),'isolated_source':str(source),'node':'v20.20.2','npm':'10.8.2','public_input':{'recorded_path':str(ring),'isolated_path':str(publiccopy),'sha256':expected,'provenance':['artifacts/phase11-programme-integration-20261204/build.py','artifacts/phase11-programme-integration-20261204/build-result.json','artifacts/phase11-pos-recovery-integration-20261216/build-result-final.json'],'provenance_manifest_sha256':sha(reference.read_bytes())},'build_environment':env,'input_sha256':inputs,'dependency_copies':dependency_summaries,'dependency_manifests':dependency_manifests,'results':{},'artifact_sha256':{},'production_deployed':False,'full_scope_release_qualified':False}
result=out/'build-result.json'
result.write_text(json.dumps(state,indent=2)+'\n')
for app in ['pos-web','backoffice']:
 logfile=out/f'{app}-build.log'
 with logfile.open('w') as log:process=subprocess.run(['npm','run','build'],cwd=source/app,env=env,stdout=log,stderr=subprocess.STDOUT)
 state['results'][app]={'command':['npm','run','build'],'exit_code':process.returncode,'log_sha256':sha(logfile.read_bytes())}
 if not process.returncode:
  state['artifact_sha256'][app]={str(p.relative_to(source/app/'dist')):sha(p.read_bytes()) for p in sorted((source/app/'dist').rglob('*')) if p.is_file()}
 result.write_text(json.dumps(state,indent=2)+'\n')
 assert process.returncode==0,f'{app} standard build failed: {logfile}'
 print(app,'standard production-origin build PASS; artifacts:',len(state['artifact_sha256'][app]),flush=True)
for name,digest in inputs.items():assert sha((source/name).read_bytes())==digest,f'Build mutated source input: {name}'
assert sha(publiccopy.read_bytes())==expected
state['input_manifest_sha256']=sha(json.dumps(inputs,sort_keys=True,separators=(',',':')).encode())
state['artifact_manifest_sha256']={app:sha(json.dumps(values,sort_keys=True,separators=(',',':')).encode()) for app,values in state['artifact_sha256'].items()}
state['source_inputs_unchanged_after_build']=True
result.write_text(json.dumps(state,indent=2)+'\n')
print('Exact source/public/dependency/artifact hashes recorded; no deployment',flush=True)
