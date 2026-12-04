"""Owned dependency/build copy, no install or shared node_modules mutation."""
import json,shutil,subprocess,tempfile,hashlib,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
if len(sys.argv)>1 and sys.argv[1]=='refresh':
 source=Path(json.loads(Path('/tmp/phase11-dispatch-build.json').read_text())['source']);assert str(source).startswith('/tmp/apex-phase11-dispatch-build-');shutil.copytree(repo/'backoffice/src/dispatch',source/'src/dispatch',dirs_exist_ok=True)
else:
 root=Path(tempfile.mkdtemp(prefix='apex-phase11-dispatch-build-'));source=root/'backoffice';source.mkdir();shutil.copytree(repo/'backoffice/src',source/'src');shutil.copytree('/tmp/apex-phase11-pos-count-build-0r3uw9z8/source/backoffice/node_modules',source/'node_modules')
node=Path(shutil.which('node'));assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
version=subprocess.check_output([str(node),'--version'],text=True).strip();assert version=='v20.20.2'
cmd=[str(node),str(source/'node_modules/typescript/bin/tsc'),'--ignoreConfig','--noEmit','--jsx','react-jsx','--lib','ES2022,DOM','--target','ES2022','--module','ESNext','--moduleResolution','bundler','--skipLibCheck','--types','vite/client','--strict',*[str(p) for p in (source/'src/dispatch').glob('*.tsx')]]
r=subprocess.run(cmd,cwd=source,env={'PATH':str(node.parent)+':/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
(repo/'artifacts/phase11-programme-dispatch-20261204/typescript.log').write_text(r.stdout+r.stderr)
state={'source':str(source),'node':str(node),'node_version':version,'typescript_exit':r.returncode,'component_only':True,'sha256':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (repo/'backoffice/src/dispatch').glob('*')},'no_install':True,'shared_dependencies_changed':False};Path('/tmp/phase11-dispatch-build.json').write_text(json.dumps(state));(repo/'artifacts/phase11-programme-dispatch-20261204/typescript-result.json').write_text(json.dumps(state,indent=2)+'\n');print('Component TypeScript exit',r.returncode);raise SystemExit(r.returncode)
