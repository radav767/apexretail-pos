"""Clone only the guarded synthetic acceptance DB into three separate disposable clusters."""
import json,os,subprocess,tempfile,hashlib,secrets,pwd
from pathlib import Path
source=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert source['synthetic_only'] and source['database']=='apexretail_phase7c_test_phase7e' and source['root']=='/tmp/apex-phase11-permissions-pg-4ze57fos' and source['port']==55445
pguid=pwd.getpwnam('postgres').pw_uid
pg='/usr/lib/postgresql/14/bin/';base=Path(tempfile.mkdtemp(prefix='apex-phase11-programme-tests-'));os.chown(base,pguid,65534);base.chmod(0o750)
def run(args):
 result=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',*args],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);assert result.returncode==0,'Isolated synthetic PostgreSQL command failed: '+Path(args[0]).name;return result.stdout.strip()
query=[pg+'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',source['root'],'-p','55445','-d',source['database']]
assert run([*query,'-c','SHOW data_directory'])==source['root']+'/data'
backup=base/'synthetic.dump';run([pg+'pg_dump','-h',source['root'],'-p','55445','-d',source['database'],'--format=custom','--file',str(backup)]);backup.chmod(0o440)
assert backup.is_file() and backup.stat().st_size>0
control=json.loads(Path('/tmp/phase11-purchase-review-ui-state.json').read_text());assert control['env']['APP_ENV']=='test' and control['env']['DATABASE_URL'].startswith('postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host='+source['root'])
manifest={'synthetic_only':True,'source_is_production':False,'source_snapshot_sha256':hashlib.sha256(backup.read_bytes()).hexdigest(),'source_snapshot_bytes':backup.stat().st_size,'areas':{}}
for area,port in [('pos',55448),('documents',55449),('integrations',55450)]:
 root=base/area;root.mkdir();os.chown(root,pguid,65534);root.chmod(0o770)
 home=Path(tempfile.mkdtemp(prefix='phase11-'+area+'-app-',dir=base));os.chown(home,65534,65534);home.chmod(0o700)
 started=False
 try:
  run([pg+'initdb','-D',str(root/'data'),'--auth-local=trust','--auth-host=reject','--username=postgres','--encoding=UTF8','--locale=C'])
  run([pg+'pg_ctl','-D',str(root/'data'),'-l',str(root/'server.log'),'-o',f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24 -k {root} -p {port}','-w','start']);started=True
  connection=[pg+'psql','-X','-v','ON_ERROR_STOP=1','-h',str(root),'-p',str(port),'-d','postgres']
  run([*connection,'-c','CREATE ROLE apex_user LOGIN'])
  run([*connection,'-c','CREATE DATABASE apexretail_phase7c_test_phase7e OWNER postgres'])
  run([pg+'pg_restore','-h',str(root),'-p',str(port),'-d',source['database'],'--no-owner','--exit-on-error',str(backup)])
  assert run([pg+'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',str(root),'-p',str(port),'-d',source['database'],'-c',"SELECT pg_encoding_to_char(encoding)||'|'||datcollate||'|'||datctype FROM pg_database WHERE datname=current_database()"])=='UTF8|C|C'
  env={**control['env'],'HOME':str(home),'TMPDIR':str(home),'JWT_SECRET':'synthetic-programme-'+secrets.token_hex(32),'DATABASE_URL':f'postgresql+asyncpg://apex_user@/{source["database"]}?host={root}&port={port}','APEX_PHASE7D_TEST_DATABASE_URL':f'postgresql+asyncpg://apex_user@/{source["database"]}?host={root}&port={port}','PURCHASE_TERMS_MODE':'disabled','PRODUCT_IMAGE_ROOT':str(home/'synthetic-media'),'PYTHONPATH':'/tmp/apexpos-phase11/backend'}
  state={'synthetic_only':True,'area':area,'root':str(root),'database':source['database'],'port':port,'app_home':str(home),'python':control['python'],'env':env,'production_changed':False}
  private=base/(area+'-state.json');private.write_text(json.dumps(state,indent=2)+'\n');private.chmod(0o600)
  manifest['areas'][area]={'private_state_path':str(private),'root':str(root),'port':port,'same_synthetic_database_name':source['database'],'started':True}
 except BaseException:
  if started:run([pg+'pg_ctl','-D',str(root/'data'),'-m','fast','-w','stop'])
  raise
Path('/tmp/phase11-programme-test-areas.json').write_text(json.dumps(manifest,indent=2)+'\n');Path('/tmp/phase11-programme-test-areas.json').chmod(0o600)
print(json.dumps(manifest,indent=2))
