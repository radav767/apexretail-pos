"""Current POS and backend copy for the observed invalid-tender latch defect.

No dependency install, shared node_modules mutation, DB or provider operation.
"""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path

repo=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2'
assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
assert shutil.disk_usage('/tmp').free>5*1024**3
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json')
digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
assert digest(ring)=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
pointer=Path('/tmp/phase11-invalid-cash-build.json')
assert not pointer.exists() and (out/'build-result.json').exists() and not (out/'build-retry-result.json').exists()
assert not (repo/'backend/.env').exists() and not (repo/'pos-web/.env').exists()
previous=json.loads(Path('/tmp/phase11-split-collection-shell-build.json').read_text())
previous_source=Path(previous['source']);assert previous_source.is_relative_to('/tmp')
for project in ['pos-web','backoffice']:
    seed=previous_source/project
    assert (repo/project/'package-lock.json').read_bytes()==(seed/'package-lock.json').read_bytes()
    assert (seed/'node_modules').is_dir() and not (seed/'node_modules').is_symlink()
source=Path(tempfile.mkdtemp(prefix='apex-phase11-invalid-cash-build-'))
source.chmod(0o755) # nonsecret synthetic source must be readable by the test API
names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend','pos-web','backoffice'],cwd=repo).decode().split('\0')
inputs={}
for name in sorted(set(filter(None,names))):
    relative=Path(name)
    assert not relative.is_absolute() and '..' not in relative.parts
    if any(part.startswith('.env') or part in {'node_modules','dist','__pycache__'} for part in relative.parts) or relative.suffix=='.pyc':continue
    original=repo/relative
    if not original.is_file():continue
    assert not original.is_symlink() and original.resolve()==original
    target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
    inputs[name]=digest(target)
for project in ['pos-web','backoffice']:
    shutil.copytree(previous_source/project/'node_modules',source/project/'node_modules',symlinks=True)
    for path in (source/project/'node_modules').rglob('*'):
        if path.is_symlink():assert path.resolve().is_relative_to(source/project/'node_modules')
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
with (out/'pos-build-retry.log').open('x') as stream:
    result=subprocess.run(['npm','run','build'],cwd=source/'pos-web',env=env,stdout=stream,stderr=subprocess.STDOUT)
receipt={'source':str(source),'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'working_tree_overlay':True,'assembled_files':inputs,'build_results':{'pos-web':result.returncode},'effective_public_ring_sha256':digest(ring),'production_origins':True,'dependency_installs':False,'owned_dependency_copy':True,'production_deployed':False,'database_changed':False,'artifacts':{str(path.relative_to(source)):digest(path) for path in (source/'pos-web/dist').rglob('*') if path.is_file()}}
(out/'build-retry-result.json').write_text(json.dumps(receipt,indent=2)+'\n')
assert result.returncode==0,'Inspect retained owned build log; do not overwrite failed source/evidence'
pointer.write_text(json.dumps(receipt,indent=2)+'\n')
print('Current POS production-origin/effective-public-ring owned build passed; backend source frozen; no DB or shared dependencies changed')
