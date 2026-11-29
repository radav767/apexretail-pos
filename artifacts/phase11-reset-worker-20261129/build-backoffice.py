"""Owned isolated frontend copy; production public keyring, no npm install."""
import hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
root=Path(tempfile.mkdtemp(prefix='apex-phase11-reset-ui-'));source=root/'source';source.mkdir()
baseline=Path('/tmp/apex-phase11-finite-candidate-257lzilw/source')
for name in ['backoffice','pos-web']:
    original=baseline/name/'node_modules';assert original.is_dir() and not original.is_symlink()
    assert (repo/name/'package-lock.json').read_bytes()==(baseline/name/'package-lock.json').read_bytes()
    for p in original.rglob('*'):
        if p.is_symlink():assert p.resolve().is_relative_to(original.resolve())
    shutil.copytree(repo/name,source/name,ignore=shutil.ignore_patterns('node_modules','dist','android','.env','.env.*','*.tsbuildinfo'))
    shutil.copytree(original,source/name/'node_modules',symlinks=True)
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json');assert hashlib.sha256(ring.read_bytes()).hexdigest()=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
with Path(__file__).with_name('backoffice-build.log').open('x') as log:r=subprocess.run(['npm','run','build'],cwd=source/'backoffice',env=env,stdout=log,stderr=subprocess.STDOUT)
assert r.returncode==0,'Inspect isolated build log'
state={'root':str(root),'source':str(source),'public_ring_sha256':hashlib.sha256(ring.read_bytes()).hexdigest(),'input_App_sha256':hashlib.sha256((repo/'backoffice/src/App.tsx').read_bytes()).hexdigest(),'build_output_sha256':{str(p.relative_to(source/'backoffice/dist')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((source/'backoffice/dist').rglob('*')) if p.is_file()},'production_deployed':False}
Path('/tmp/phase11-reset-ui-state.json').write_text(json.dumps(state,indent=2)+'\n');Path(__file__).with_name('backoffice-build-result.json').write_text(json.dumps(state,indent=2)+'\n');print(json.dumps({'build':'pass','root':str(root),'production_deployed':False}))
