from pathlib import Path
import json,subprocess,hashlib
out=Path(__file__).resolve().parent;s=json.loads((out/'environment.json').read_text());root=Path(s['root']);source=Path(s['source']);r=json.loads((out/'build-result.json').read_text())
# Keep the first staging build receipt; only the POS base path is affected.
(out/'build-before-pos-namespace.json').write_text(json.dumps(r,indent=2)+'\n')
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://localhost:18443','VITE_ENTITLEMENT_PUBLIC_KEYRING':(root/'staging-public-keyring.json').read_text().strip()}
command=['node','node_modules/vite/bin/vite.js','build','--base=/pos/']
with (out/'pos-base-build.log').open('w') as log:p=subprocess.run(command,cwd=source/'pos-web',env=env,stdout=log,stderr=subprocess.STDOUT)
assert p.returncode==0,'Inspect POS base-path build log'
r['staging_build_configuration']['pos_base']='/pos/';r['builds']['pos-web']['base_path_override_command']=command;r['builds']['pos-web']['base_path_exit_code']=p.returncode;r['builds']['pos-web']['base_path_log_sha256']=hashlib.sha256((out/'pos-base-build.log').read_bytes()).hexdigest()
r['artifacts']['pos-web']={str(p.relative_to(source/'pos-web/dist')):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((source/'pos-web/dist').rglob('*')) if p.is_file()}
(out/'build-result.json').write_text(json.dumps(r,indent=2)+'\n');(root/'build-result.json').write_text(json.dumps(r,indent=2)+'\n');print('POS staging base-path build PASS; unchanged validation and source')
