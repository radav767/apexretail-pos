"""Refresh only owned source; never shared dependency source or production config."""
import json,shutil,subprocess,hashlib
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/phase11-programme-desktop-build.json').read_text());source=Path(state['source'])
assert state['synthetic_only'] is True and str(source).startswith('/tmp/apex-phase11-desktop-build-') and source.name=='source'
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
for app in ['pos-web','backoffice']:
    target=source/app;assert (target/'node_modules').is_dir() and not (target/'node_modules').is_symlink()
    shutil.copytree(repo/app/'src',target/'src',dirs_exist_ok=True)
    result=subprocess.run([str(target/'node_modules/.bin/tsc'),'--build','--force'],cwd=target,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
    (out/f'{app}-typescript.log').write_text(result.stdout+result.stderr)
    assert result.returncode==0,f'Inspect {app} compile result'
result={'typescript':'pass','owned_source':str(source),'production_deployed':False,'source_sha256':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for app in ['pos-web','backoffice'] for p in (repo/app/'src').rglob('*') if p.is_file() and ('desktop' in p.name.lower() or p.name in ['queue.ts','printerConfig.ts'])}}
(out/'desktop-typescript-result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps({'typescript':'pass','owned_source':str(source),'production_deployed':False}))
