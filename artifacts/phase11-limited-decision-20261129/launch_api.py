"""Isolated production-mode API; synthetic credentials/DB, no live secret inheritance."""
import json,hashlib,os,shutil,subprocess
from pathlib import Path
candidate=json.loads(Path('/tmp/phase11-finite-candidate-state.json').read_text())
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e'
assert state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
py=plan['python'];assert hashlib.sha256(Path(py).read_bytes()).hexdigest()==plan['python_sha256']
home=Path(state['app_home']);key=home/'finite-shell-test-key.pem';ring=home/'finite-shell-test-ring.json'
for src,dst in [(Path('/tmp/apex-phase11-shell-key.pem'),key),(Path('/tmp/apex-phase11-shell-keyring.json'),ring)]:
    if dst.exists():
        assert dst.is_file() and not dst.is_symlink() and dst.read_bytes()==src.read_bytes(),'Existing test identity changed; retain and stop'
        assert dst.stat().st_uid==65534 and dst.stat().st_mode&0o777==0o600
    else:
        shutil.copy2(src,dst);dst.chmod(0o600);os.chown(dst,65534,65534)
assert 'phase11-shell-synthetic' in [k['kid'] for k in json.loads(ring.read_text())['keys']]
url=f'postgresql+asyncpg://apex_user@/{state["database"]}?host={state["root"]}&port=55445'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(home),'TMPDIR':str(home),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'production','JWT_SECRET':'synthetic-final-production-mode-fixture-secret-not-live','DATABASE_URL':url,'BACKOFFICE_ORIGIN':'https://backoffice.apexpos.cloud','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','ENTITLEMENT_SIGNING_KEY_FILE':str(key),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring),'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-shell-synthetic','PRODUCT_IMAGE_ROOT':str(home/'finite-test-product-images')}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],py,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18132','--no-access-log']
raise SystemExit(subprocess.run(command,cwd=Path(candidate['source'])/'backend',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'}).returncode)
