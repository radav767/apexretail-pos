"""Isolated shared-patch/type/recovery-helper qualification; no runtime/providers."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;sealed=Path('/tmp/apex-phase11-programme-integrated-jrv6rd5w/source');copy=Path(tempfile.mkdtemp(prefix='apex-split-collection-ui-'));env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'};node='/usr/local/bin/node'
assert subprocess.check_output([node,'--version'],env=env,text=True).strip()=='v20.20.2'
for project in ['pos-web','backoffice']:
 assert hashlib.sha256((sealed/project/'package-lock.json').read_bytes()).hexdigest()==hashlib.sha256((lead/project/'package-lock.json').read_bytes()).hexdigest()
 shutil.copytree(lead/project/'src',copy/project/'src')
 for name in ['package.json','tsconfig.app.json']:shutil.copy2(lead/project/name,copy/project/name)
 (copy/project/'node_modules').symlink_to(sealed/project/'node_modules',target_is_directory=True)
 (copy/project/'tsconfig.wiring.json').write_text(json.dumps({'extends':'./tsconfig.app.json','compilerOptions':{'noEmit':True,'tsBuildInfoFile':str(copy/project/'wiring.tsbuildinfo')}}))
shutil.copytree(repo/'pos-web/src/refunds',copy/'pos-web/src/refunds',dirs_exist_ok=True)
patch=out/'lead-ui-print-document.patch';shared=[line[6:] for line in patch.read_text().splitlines() if line.startswith('+++ b/')]
for path in shared:
 if not (copy/path).exists():(copy/path).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(lead/path,copy/path)
for dry in [True,False]:
 r=subprocess.run(['/usr/bin/patch','--batch','--forward','-p1','-i',str(patch)]+(['--dry-run'] if dry else []),cwd=copy,env=env,capture_output=True,text=True);assert r.returncode==0,'Patch mismatch; no shared source changed'
log='';results={}
for project in ['pos-web','backoffice']:
 compiler=sealed/project/'node_modules/typescript/bin/tsc';assert json.loads((compiler.parent.parent/'package.json').read_text())['version']=='6.0.3'
 r=subprocess.run([node,str(compiler),'--project',str(copy/project/'tsconfig.wiring.json'),'--noEmit'],cwd=copy/project,env=env,capture_output=True,text=True);results[project]=r.returncode;log+=project+'\n'+r.stdout+r.stderr
compiled=copy/'checks';compiled.mkdir();(compiled/'package.json').write_text('{"type":"module"}')
files=['deviceIdentity.ts','refundCommand.ts'];compiler=sealed/'pos-web/node_modules/typescript/bin/tsc'
r=subprocess.run([node,str(compiler),'--ignoreConfig','--target','ES2023','--module','ES2022','--moduleResolution','bundler','--lib','ES2023,DOM','--skipLibCheck','--rootDir',str(copy/'pos-web/src'),'--outDir',str(compiled),*[str(copy/'pos-web/src'/p) for p in files]],cwd='/tmp',env=env,capture_output=True,text=True);results['recovery_helpers_compile']=r.returncode;log+=r.stdout+r.stderr
if r.returncode==0:
 r=subprocess.run([node,str(out/'wiring-client-checks.mjs'),str(compiled)],cwd='/tmp',env=env,capture_output=True,text=True);results['recovery_helpers_tests']=r.returncode;log+=r.stdout+r.stderr
for suffix in ['.log','-result.json']:
 path=out/('ui-wiring-types'+suffix)
 if path.exists():
  archive=out/('ui-wiring-types.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+suffix)
  if not archive.exists():archive.write_bytes(path.read_bytes())
(out/'ui-wiring-types.log').write_text(log);(out/'ui-wiring-types-result.json').write_text(json.dumps({'results':results,'copy':str(copy),'node':'v20.20.2','compiler':'6.0.3','patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'checks_sha256':hashlib.sha256((out/'wiring-client-checks.mjs').read_bytes()).hexdigest(),'dependency_installs_or_mutation':False,'no_production_or_lead_source_changed':True,'real_browser_or_provider_acceptance':False},indent=2)+'\n');print(log);raise SystemExit(0 if all(v==0 for v in results.values()) else 1)
