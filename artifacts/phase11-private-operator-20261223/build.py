"""Rebuild only the affected frontend staging assets; exact source remains unchanged."""
from pathlib import Path
import json,hashlib,subprocess,re
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent;s=json.loads((out/'environment.json').read_text());root=Path(s['root']);source=Path(s['source'])
identity=json.loads((out/'staging-identity.json').read_text());ring=root/'staging-public-keyring.json';assert hashlib.sha256(ring.read_bytes()).hexdigest()==identity['public_ring_sha256']
for name,digest in s['source_sha256'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,name
runtime_script="""import sys,json,importlib.metadata as m,pathlib,re
source=pathlib.Path(sys.argv[1]);packages={}
for name in ['requirements-runtime.lock','requirements-documents.lock']:
 for line in (source/'backend'/name).read_text().splitlines():
  if '==' not in line or line.lstrip().startswith('#'):continue
  package,version=line.split('==',1);package=package.split('[')[0];actual=m.version(package);assert actual==version,(package,actual,version);packages[package]=actual
print(json.dumps({'python':sys.version.split()[0],'packages':packages}))
"""
r=subprocess.run([s['runtime'],'-c',runtime_script,str(source)],env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,check=True);runtime=json.loads(r.stdout);assert runtime['python']=='3.11.18'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':str(root),'VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://localhost:18443','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
record={'source_commit':s['source_commit'],'source_tree':s['source_tree'],'source_inputs_sha256':s['source_sha256'],'staging_build_configuration':env,'staging_public_ring_sha256':identity['public_ring_sha256'],'runtime':runtime,'runtime_python_sha256':s['runtime_python_sha256'],'artifacts':{},'builds':{},'production_build_replaced':False,'production_deployed':False,'financial_qualification':False}
for app in ['pos-web','backoffice']:
 with (out/f'{app}-staging-build.log').open('w') as log:r=subprocess.run(['npm','run','build'],cwd=source/app,env=env,stdout=log,stderr=subprocess.STDOUT)
 record['builds'][app]={'exit_code':r.returncode,'log_sha256':hashlib.sha256((out/f'{app}-staging-build.log').read_bytes()).hexdigest()}
 if not r.returncode:record['artifacts'][app]={str(p.relative_to(source/app/'dist')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((source/app/'dist').rglob('*')) if p.is_file()}
 (out/'build-result.json').write_text(json.dumps(record,indent=2)+'\n');assert r.returncode==0,'Inspect staging build log'
 print(app,'standard staging build PASS',flush=True)
(root/'build-result.json').write_text(json.dumps(record,indent=2)+'\n')
