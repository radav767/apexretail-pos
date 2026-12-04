"""Owned non-symlinked TypeScript build copy; read existing locked dependencies only."""
import json,os,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];root=Path(tempfile.mkdtemp(prefix='apex-phase11-desktop-build-'));source=root/'source';baseline=Path('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source');source.mkdir()
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
for app in ['pos-web','backoffice']:
 target=source/app;target.mkdir()
 for directory in ['src','public','scripts']:
  if (repo/app/directory).exists():shutil.copytree(repo/app/directory,target/directory,symlinks=False)
 for file in (repo/app).iterdir():
  if file.is_file() and file.suffix in ['.json','.ts','.html','.js','.mjs']:shutil.copy2(file,target/file.name)
 dependencies=baseline/app/'node_modules';assert dependencies.is_dir() and not dependencies.is_symlink()
 assert (repo/app/'package-lock.json').read_bytes()==(baseline/app/'package-lock.json').read_bytes()
 shutil.copytree(dependencies,target/'node_modules',symlinks=True)
 for link in (target/'node_modules').rglob('*'):
  if link.is_symlink():assert link.resolve().is_relative_to(target/'node_modules'),str(link)

Path('/tmp/phase11-programme-desktop-build.json').write_text(json.dumps({'source':str(source),'synthetic_only':True,'production_deployed':False},indent=2)+'\n')
for app in ['pos-web','backoffice']:
 target=source/app
 command=[str(target/'node_modules/.bin/tsc'),'--build','--force']
 result=subprocess.run(command,cwd=target,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 (repo/'artifacts/phase11-programme-integrations-20261130'/f'{app}-typescript.log').write_text(result.stdout+result.stderr)
 assert result.returncode==0,f'Inspect {app} TypeScript log'
Path('/tmp/phase11-programme-desktop-build.json').write_text(json.dumps({'source':str(source),'synthetic_only':True,'production_deployed':False},indent=2)+'\n');print(json.dumps({'typescript':'pass','owned_source':str(source),'production_deployed':False}))
