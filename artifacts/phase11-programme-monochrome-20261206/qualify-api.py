"""Coordinator only: isolated current-root source and explicitly synthetic retained DB."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
from uuid import uuid4
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text())
assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8' and state['database']=='apexretail_phase7c_test_phase7e'
assert not (lead/'backend/.env').exists()
root=Path(tempfile.mkdtemp(prefix='apex-phase11-monochrome-runtime-'));root.chmod(0o755)
shutil.copytree(lead/'backend',root/'backend',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','.env','.env.*'))
owned=['backend/app/workflows/media_monochrome.py','backend/tests/test_phase11_media_monochrome.py','backend/tests/test_phase11_media_monochrome_api.py'];hashes={}
for name in owned:
    raw=(repo/name).read_bytes();(root/name).write_bytes(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
main=root/'backend/app/main.py';main.write_text(main.read_text()+'\nfrom app.workflows.media_monochrome import router as private_monochrome_router\napp.include_router(private_monochrome_router,prefix="/api")\n')
recovery=root/'backend/app/workflows/recovery.py';text=recovery.read_text();assert '"media_monochrome"' not in text
text=text.replace('INPUTS={','from .media_monochrome import MonochromeInput\nINPUTS={\n "media_monochrome":MonochromeInput,',1)
assert text.count("'media_upload','media_retention'")==1
text=text.replace("'media_upload','media_retention'","'media_upload','media_retention','media_monochrome'",1)
assert text!=recovery.read_text() and "'media_monochrome'" in text;recovery.write_text(text)
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled'
env.update(PYTHONPATH=str(root/'backend')+':'+str(root/'backend/tests'),PYTHONDONTWRITEBYTECODE='1',APEX_PHASE7C_TEST_DATABASE_URL=env['DATABASE_URL'],SPLIT_CHECKOUT_MODE='disabled',QUOTATION_PRICING_MODE='disabled')
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(root/'backend/tests/test_phase11_media_monochrome_api.py')]
result=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},cwd=root,capture_output=True,text=True,timeout=180)
run=uuid4().hex[:12];(out/('api-tests-'+run+'.log')).write_text(result.stdout+result.stderr)
(out/('source-binding-'+run+'.json')).write_text(json.dumps({'source_root_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=lead,text=True).strip(),'source_overlay_sha256':hashes,'runtime_copy':str(root),'synthetic_only':True,'returncode':result.returncode},indent=2)+'\n')
print(result.stdout+result.stderr);raise SystemExit(result.returncode)
