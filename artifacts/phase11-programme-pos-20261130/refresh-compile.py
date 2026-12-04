"""Refresh the owned build copy after named source changes; no dependency writes outside it."""
import json,subprocess,shutil,hashlib
from pathlib import Path
repo=Path(__file__).resolve().parents[2];state=json.loads(Path('/tmp/phase11-programme-pos-build.json').read_text());source=Path(state['source']);assert str(source).startswith('/tmp/apex-phase11-pos-count-build-') and source.name=='source' and not source.is_symlink()
for app in ['pos-web','backoffice']:
 assert (source/app/'package-lock.json').read_bytes()==(repo/app/'package-lock.json').read_bytes()
 shutil.copytree(repo/app/'src',source/app/'src',dirs_exist_ok=True,symlinks=False)
subprocess.run(['python3',str(repo/'artifacts/phase11-programme-pos-20261130/integration-patch.py'),str(source.parent)],check=True,cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'})
results={}
for app in ['pos-web','backoffice']:
 result=subprocess.run([str(source/app/'node_modules/.bin/tsc'),'--build','--force'],cwd=source/app,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 (repo/'artifacts/phase11-programme-pos-20261130'/f'{app}-typescript.log').write_text(result.stdout+result.stderr);assert result.returncode==0,'Inspect owned TypeScript log'
 results[app]={'exit_code':result.returncode,'typescript_only':True}
(repo/'artifacts/phase11-programme-pos-20261130/typescript-result.json').write_text(json.dumps({'owned_source':str(source),'results':results,'shared_wiring_applied_only_to_owned_copy':True,'production_build_or_deploy':False,'source_sha256':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for app in ['pos-web','backoffice'] for p in (source/app/'src').rglob('*') if p.is_file()}},indent=2)+'\n')
print('Owned changed source + proposed lead wiring TypeScript checks pass')
