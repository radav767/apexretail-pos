"""Owner-worker protocol/gate tests only; never connects to a database."""
import hashlib,json,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
with Path(__file__).with_name('pure-tests.log').open('w') as log:
 r=subprocess.run(['/usr/bin/env','-i','PATH=/usr/bin:/bin','HOME=/tmp','TMPDIR=/tmp','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH='+str(repo/'ops/phase11'),python,'-m','unittest','test_release_guard','test_owner_worker','-v'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT)
print('Pure owner/gate test exit',r.returncode);raise SystemExit(r.returncode)
