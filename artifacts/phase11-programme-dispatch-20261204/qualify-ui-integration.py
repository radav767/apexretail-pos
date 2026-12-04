"""TypeScript check of reviewed BO wiring in owned build copy, no asset build/install."""
import json,runpy,shutil,subprocess,hashlib
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');state=json.loads(Path('/tmp/phase11-dispatch-build.json').read_text());source=Path(state['source']);root=source.parent;assert str(root).startswith('/tmp/apex-phase11-dispatch-build-') and not (source/'node_modules').is_symlink()
shutil.copytree(lead/'backoffice/src',source/'src',dirs_exist_ok=True);shutil.copytree(repo/'backoffice/src/dispatch',source/'src/dispatch',dirs_exist_ok=True)
(root/'pos-web').mkdir(exist_ok=True);shutil.copytree(lead/'pos-web/src',root/'pos-web/src',dirs_exist_ok=True)
if not (root/'pos-web/node_modules').exists():shutil.copytree('/tmp/apex-phase11-pos-count-build-0r3uw9z8/source/pos-web/node_modules',root/'pos-web/node_modules')
shutil.copy2(lead/'pos-web/package.json',root/'pos-web/package.json')
for p in [*(lead/'backoffice').glob('tsconfig*.json'),*(lead/'backoffice').glob('*.ts'),lead/'backoffice/package.json']:shutil.copy2(p,source/p.name)
assert (lead/'backoffice/package-lock.json').read_bytes()==Path('/tmp/apex-phase11-pos-count-build-0r3uw9z8/source/backoffice/package-lock.json').read_bytes()
wiring=runpy.run_path(str(repo/'artifacts/phase11-programme-dispatch-20261204/integration-patch.py'))
for path,text in wiring['files'].items():
 if path.startswith('backoffice/'):target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
cmd=[state['node'],str(source/'node_modules/typescript/bin/tsc'),'--build','--force'];r=subprocess.run(cmd,cwd=source,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);(repo/'artifacts/phase11-programme-dispatch-20261204/integrated-typescript.log').write_text(r.stdout+r.stderr);(repo/'artifacts/phase11-programme-dispatch-20261204/integrated-typescript-result.json').write_text(json.dumps({'lead_head':json.loads((repo/'artifacts/phase11-programme-dispatch-20261204/integration-baseline.json').read_text())['lead_head'],'source':str(root),'exit_code':r.returncode,'typescript_only':True,'new_files':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (repo/'backoffice/src/dispatch').glob('*')},'shared_source_edited':False,'npm_install_run':False,'production_artifacts_built':False},indent=2)+'\n');print('Integrated Backoffice TypeScript exit',r.returncode);raise SystemExit(r.returncode)
