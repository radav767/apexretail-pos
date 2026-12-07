"""Bounded new component typecheck; isolated copy, read-only sealed dependencies."""
import hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;sealed=Path('/tmp/apex-phase11-programme-integrated-jrv6rd5w/source/pos-web')
assert hashlib.sha256((sealed/'package-lock.json').read_bytes()).hexdigest()==hashlib.sha256((repo/'pos-web/package-lock.json').read_bytes()).hexdigest()
assert json.loads((sealed/'node_modules/typescript/package.json').read_text())['version']=='6.0.3'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'};node='/usr/local/bin/node';assert subprocess.check_output([node,'--version'],env=env,text=True).strip()=='v20.20.2'
copy=Path(tempfile.mkdtemp(prefix='apex-split-collection-panel-'))
shutil.copytree(lead/'pos-web/src',copy/'src')
shutil.copytree(repo/'pos-web/src/refunds',copy/'src/refunds',dirs_exist_ok=True)
for name in ['package.json','tsconfig.app.json']:shutil.copy2(lead/'pos-web'/name,copy/name)
(copy/'node_modules').symlink_to(sealed/'node_modules',target_is_directory=True)
(copy/'tsconfig.panel.json').write_text(json.dumps({'extends':'./tsconfig.app.json','include':['src/refunds/**/*'],'compilerOptions':{'noEmit':True,'tsBuildInfoFile':str(copy/'panel.tsbuildinfo')}}))
r=subprocess.run([node,str(sealed/'node_modules/typescript/bin/tsc'),'--project',str(copy/'tsconfig.panel.json'),'--noEmit'],cwd=copy,env=env,capture_output=True,text=True)
for suffix in ['.log','-result.json']:
 path=out/('panel-types'+suffix)
 if path.exists():
  archive=out/('panel-types.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+suffix)
  if not archive.exists():archive.write_bytes(path.read_bytes())
(out/'panel-types.log').write_text(r.stdout+r.stderr);(out/'panel-types-result.json').write_text(json.dumps({'exit_code':r.returncode,'copy':str(copy),'node':'v20.20.2','compiler':'6.0.3','component_sha256':hashlib.sha256((repo/'pos-web/src/refunds/SplitCollectionRefundPanel.tsx').read_bytes()).hexdigest(),'read_only_dependency_tree':str(sealed/'node_modules'),'dependency_installs_or_mutation':False,'typecheck_only':True,'real_browser_or_api_acceptance':False},indent=2)+'\n');print(r.stdout+r.stderr or 'New component and imported dependencies typechecked');raise SystemExit(r.returncode)
