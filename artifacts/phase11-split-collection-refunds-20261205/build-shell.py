"""Build owned source for real origins using existing effective PUBLIC ring only."""
import hashlib,json,shutil,subprocess
from pathlib import Path
out=Path(__file__).parent;state=json.loads((out/'shell-source.json').read_text());source=Path(state['source']);sealed=Path('/tmp/apex-phase11-programme-integrated-jrv6rd5w/source')
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2';assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json');assert hashlib.sha256(ring.read_bytes()).hexdigest()=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
for project in ['pos-web','backoffice']:
 target=source/project;assert not (target/'node_modules').exists();assert (target/'package-lock.json').read_bytes()==(sealed/project/'package-lock.json').read_bytes()
 shutil.copytree(sealed/project/'node_modules',target/'node_modules',symlinks=True)
 for path in (target/'node_modules').rglob('*'):
  if path.is_symlink():assert path.resolve().is_relative_to(target/'node_modules')
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)};results={}
for project in ['pos-web','backoffice']:
 log=out/(project+'-shell-build.log')
 if log.exists():log.rename(out/(project+'-shell-build.prior-'+hashlib.sha256(log.read_bytes()).hexdigest()[:16]+'.log'))
 with log.open('x') as stream:r=subprocess.run(['npm','run','build'],cwd=source/project,env=env,stdout=stream,stderr=subprocess.STDOUT)
 results[project]=r.returncode
 if r.returncode:break
result={**state,'build_results':results,'effective_public_ring_sha256':hashlib.sha256(ring.read_bytes()).hexdigest(),'production_origins':True,'dependency_installs':False,'owned_dependency_copy':True,'production_deployed':False,'artifacts':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for project in results for p in (source/project/'dist').rglob('*') if p.is_file()}}
(out/'shell-build-result.json').write_text(json.dumps(result,indent=2)+'\n');Path('/tmp/phase11-split-collection-shell-build.json').write_text(json.dumps(result,indent=2)+'\n');assert len(results)==2 and all(v==0 for v in results.values()),'Inspect owned build logs';print('Both owned production-origin builds pass with existing effective public ring; no deployment')
