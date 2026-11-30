"""Rebuild the owned failed build copy after source fixes; never install into shared dependencies."""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
root=Path(sys.argv[1]);assert str(root).startswith('/tmp/apex-phase11-purchase-review-ui-') and not root.is_symlink() and root.stat().st_mode&0o777==0o700
source=root/'source';assert source.is_dir() and not source.is_symlink()
for name in ['backoffice','pos-web']:
    modules=source/name/'node_modules';assert modules.is_dir() and not modules.is_symlink()
    assert (repo/name/'package-lock.json').read_bytes()==(source/name/'package-lock.json').read_bytes()
    for p in modules.rglob('*'):
        if p.is_symlink():assert p.resolve().is_relative_to(modules.resolve())
    shutil.copytree(repo/name/'src',source/name/'src',dirs_exist_ok=True)
    wanted={p.relative_to(repo/name/'src') for p in (repo/name/'src').rglob('*') if p.is_file()}
    actual={p.relative_to(source/name/'src') for p in (source/name/'src').rglob('*') if p.is_file()};assert wanted==actual
    assert all((repo/name/'src'/p).read_bytes()==(source/name/'src'/p).read_bytes() for p in wanted)
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json');assert hashlib.sha256(ring.read_bytes()).hexdigest()=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2';assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
for name in ['backoffice','pos-web']:
    log=out/(name+'-build.log')
    if log.exists():log.rename(out/(name+'-build-attempt-'+__import__('uuid').uuid4().hex+'.log'))
    with log.open('x') as stream:r=subprocess.run(['npm','run','build'],cwd=source/name,env=env,stdout=stream,stderr=subprocess.STDOUT)
    assert r.returncode==0,'Inspect isolated build log: '+name
state={'root':str(root),'source':str(source),'public_ring_sha256':hashlib.sha256(ring.read_bytes()).hexdigest(),'input_sha256':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for name in ['backoffice','pos-web'] for p in (repo/name/'src').rglob('*') if p.is_file()},'build_output_sha256':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for name in ['backoffice','pos-web'] for p in sorted((source/name/'dist').rglob('*')) if p.is_file()},'production_deployed':False}
Path('/tmp/phase11-purchase-review-ui-build.json').write_text(json.dumps(state,indent=2)+'\n');(out/'build-result.json').write_text(json.dumps(state,indent=2)+'\n');print(json.dumps({'build':'pass','root':str(root),'production_deployed':False}))
