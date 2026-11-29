"""Candidate archive and production-origin builds; no shared installs or private build keys."""
import hashlib,json,os,subprocess,sys,tarfile,tempfile,shutil
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
root=Path(tempfile.mkdtemp(prefix='apex-phase11-finite-candidate-'))
source=root/'source';source.mkdir()
commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
archive=root/'source.tar'
with archive.open('xb') as f:subprocess.run(['git','archive',commit],cwd=repo,stdout=f,check=True)
with tarfile.open(archive) as t:t.extractall(source,filter='data')
overlay={}
if sys.argv[1:]==['--overlay-return-fix']:
    name='pos-web/src/business/ReturnInspectionPanel.tsx'
    shutil.copy2(repo/name,source/name)
    overlay[name]=hashlib.sha256((source/name).read_bytes()).hexdigest()
else:assert not sys.argv[1:],'Unexpected candidate preparation option'
old=Path('/tmp/apex-phase11-independent-release-5lrb0b7l/source')
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json')
raw=ring.read_bytes();assert b'PRIVATE KEY' not in raw;json.loads(raw)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
state={'root':str(root),'source':str(source),'commit':commit,'overlay':overlay,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'public_ring_sha256':hashlib.sha256(raw).hexdigest(),'builds':{},'deployed':False}
Path('/tmp/phase11-finite-candidate-state.json').write_text(json.dumps(state,indent=2))
for name in ['pos-web','backoffice']:
    deps=old/name/'node_modules';assert deps.is_dir() and not deps.is_symlink()
    assert (old/name/'package-lock.json').read_bytes()==(source/name/'package-lock.json').read_bytes()
    # Every dependency link stays within its owned source dependency tree.
    for p in deps.rglob('*'):
        if p.is_symlink():assert p.resolve().is_relative_to(deps.resolve()),str(p)
    shutil.copytree(deps,source/name/'node_modules',symlinks=True)
# POS imports shared Backoffice components, so stage both owned trees before
# compiling either application. No shared or symlinked node_modules mutation.
for name in ['pos-web','backoffice']:
    with (root/(name+'-build.log')).open('x') as f:
        r=subprocess.run(['npm','run','build'],cwd=source/name,env=env,stdout=f,stderr=subprocess.STDOUT)
    assert r.returncode==0,name+' build failed; inspect isolated log'
    files={str(p.relative_to(source/name/'dist')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((source/name/'dist').rglob('*')) if p.is_file()}
    state['builds'][name]={'files':files,'manifest_sha256':hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
    Path('/tmp/phase11-finite-candidate-state.json').write_text(json.dumps(state,indent=2))
    print(name+' production-origin/public-ring build passed',flush=True)
print(json.dumps({'root':str(root),'commit':commit,'deployed':False}),flush=True)
