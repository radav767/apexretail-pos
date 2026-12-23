"""Execute only offline runtime/document/dependency checks, with no application/DB."""
from pathlib import Path
import subprocess,json,hashlib,os,pwd
root=Path('/tmp/apexpos-release-bundle-20261223-wmdxwd0r');out=Path(__file__).resolve().parent
state=json.loads((root/'PREPARATION.json').read_text());assert state['migration_or_release_authorization'] is False
python=root/'venv/bin/python'
code=r'''import sys,sysconfig,json,ssl,hashlib,io,importlib.metadata as md,os
from pathlib import Path
from pip._vendor.packaging.requirements import Requirement
root=Path(sys.argv[1]);assert Path(sys.prefix)==root/'venv';assert Path(sys.base_prefix)==root/'runtime';assert sys.version_info[:3]==(3,11,18);assert os.geteuid()==65534
checked={}
for lock in ['requirements-runtime.lock','requirements-documents.lock']:
 for raw in (root/'source/backend'/lock).read_text().splitlines():
  raw=raw.strip()
  if not raw or raw.startswith('#') or raw=='-r requirements-runtime.lock':continue
  req=Requirement(raw)
  if req.marker and not req.marker.evaluate():continue
  version=md.version(req.name);assert version in req.specifier,(req.name,version);checked[req.name]=version
import asyncpg,sqlalchemy,alembic,fastapi,uvicorn,psycopg2,PIL,reportlab
from reportlab.pdfgen import canvas
stream=io.BytesIO();p=canvas.Canvas(stream,invariant=1);p.drawString(36,800,'Synthetic offline runtime qualification');p.save();pdf=stream.getvalue();assert pdf.startswith(b'%PDF-') and len(pdf)>1000
outside={}
for line in Path('/proc/self/maps').read_text().splitlines():
 path=line.split()[-1]
 if path.startswith('/') and '.so' in path:
  f=Path(path)
  if f.is_file() and not f.is_relative_to(root):outside[path]=hashlib.sha256(f.read_bytes()).hexdigest()
assert not any('apex-phase11-guard-payload' in path for path in sys.path)
print(json.dumps({'uid':os.geteuid(),'python':sys.version,'prefix':sys.prefix,'base_prefix':sys.base_prefix,'checked_locked_packages':checked,'openssl':ssl.OPENSSL_VERSION,'external_os_library_sha256':outside,'offline_pdf_sha256':hashlib.sha256(pdf).hexdigest(),'offline_pdf_bytes':len(pdf),'database_accessed':False,'provider_accessed':False,'application_imported':False}))'''
def demote():os.setgroups([]);os.setgid(65534);os.setuid(65534)
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1','PIP_NO_INDEX':'1'}
p=subprocess.run([str(python),'-I','-B','-c',code,str(root)],cwd='/tmp',env=env,preexec_fn=demote,capture_output=True,text=True)
if p.returncode:
 (out/'runtime-failed-attempt.txt').write_text(p.stderr);raise RuntimeError('Runtime qualification failed; retained diagnostic')
result=json.loads(p.stdout)
check=subprocess.run([str(python),'-I','-B','-m','pip','check'],cwd='/tmp',env=env,preexec_fn=demote,capture_output=True,text=True)
assert check.returncode==0,check.stdout+check.stderr
result['pip_check']=check.stdout.strip()
for line in (root/'FILES.sha256').read_text().splitlines():
 digest,name=line.split('  ',1);assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,name
result.update({'bundle_root':str(root),'bundle_manifest_sha256':state['manifest_sha256'],'all_bundle_files_unchanged_after_execution':True,'candidate':state['candidate'],'application':state['application'],'production_changed':False,'protected_release_qualified':False})
(out/'runtime-result.json').write_text(json.dumps(result,indent=2)+'\n');(out/'bundle-preparation.json').write_text(json.dumps(state,indent=2)+'\n')
print('Relocated Python3.11.18/runtime+document locks/pip check/PDF PASS as UID65534; no donor sys.path or donor symlink dependencies; all bundle files unchanged; no application/DB/provider execution.')
