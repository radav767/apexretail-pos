"""Build both current applications in a new owned production-origin source copy.

Copies matching-lock owned dependencies; no installs or shared directory writes.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

repo = Path('/tmp/apexpos-phase11')
out = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--attempt', choices=['initial','retry','final'], default='initial')
attempt = parser.parse_args().attempt
suffix = '' if attempt == 'initial' else '-'+attempt
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['node', '--version'], text=True).strip() == 'v20.20.2'
assert subprocess.check_output(['npm', '--version'], text=True).strip() == '10.8.2'
assert shutil.disk_usage('/tmp').free > 6*1024**3
ring = Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json')
assert digest(ring) == 'fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
pointer = Path('/tmp/phase11-pos-recovery-build-final-20261216.json')
assert not pointer.exists() and not (out/('build-result'+suffix+'.json')).exists()
if attempt == 'retry':
    assert json.loads((out/'build-result.json').read_text())['build_results']['pos-web'] != 0
previous = json.loads(Path('/tmp/phase11-split-collection-shell-build.json').read_text())
seed_root = Path(previous['source'])
assert seed_root.is_relative_to('/tmp')
for project in ['pos-web', 'backoffice']:
    assert not (repo/project/'.env').exists()
    assert (repo/project/'package-lock.json').read_bytes() == (seed_root/project/'package-lock.json').read_bytes()
    assert (seed_root/project/'node_modules').is_dir() and not (seed_root/project/'node_modules').is_symlink()
assert not (repo/'backend/.env').exists()
source = Path(tempfile.mkdtemp(prefix='apex-phase11-pos-recovery-build-'))
source.chmod(0o755)
names = subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend','pos-web','backoffice'], cwd=repo).decode().split('\0')
inputs = {}
for name in sorted(set(filter(None, names))):
    relative = Path(name)
    assert not relative.is_absolute() and '..' not in relative.parts
    if any(part.startswith('.env') or part in {'node_modules','dist','__pycache__'} for part in relative.parts) or relative.suffix == '.pyc':
        continue
    original = repo/relative
    if not original.is_file():
        continue
    assert not original.is_symlink() and original.resolve() == original
    target = source/relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(original, target)
    inputs[name] = digest(target)
for project in ['pos-web','backoffice']:
    shutil.copytree(seed_root/project/'node_modules', source/project/'node_modules', symlinks=True)
    for path in (source/project/'node_modules').rglob('*'):
        if path.is_symlink():
            assert path.resolve().is_relative_to(source/project/'node_modules')
env = {'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api',
       'VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud',
       'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
results = {}
for project in ['pos-web']:
    with (out/(project+'-build'+suffix+'.log')).open('x') as stream:
        results[project] = subprocess.run(['npm','run','build'], cwd=source/project, env=env,
                                        stdout=stream, stderr=subprocess.STDOUT).returncode
receipt = {'source':str(source), 'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),
           'working_tree_overlay':True, 'assembled_files':inputs, 'build_results':results,
           'effective_public_ring_sha256':digest(ring), 'production_origins':True,
           'dependency_installs':False, 'owned_dependency_copy':True, 'production_deployed':False,
           'database_changed':False, 'artifacts':{str(p.relative_to(source)):digest(p)
               for project in ['pos-web'] for p in (source/project/'dist').rglob('*') if p.is_file()}}
(out/('build-result'+suffix+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
assert all(code == 0 for code in results.values()), 'Inspect retained owned build logs; preserve failed copy'
pointer.write_text(json.dumps(receipt,indent=2)+'\n')
print('Current owned POS build PASS (prior Backoffice build retained); receipt SHA256 '+digest(pointer))
