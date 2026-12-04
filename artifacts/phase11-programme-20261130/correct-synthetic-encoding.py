"""Preserve idle SQL_ASCII fixture clusters; create UTF8/C replacements, never overwrite data."""
import json,os,subprocess,hashlib,pwd
from pathlib import Path
manifest_path=Path('/tmp/phase11-programme-test-areas.json');manifest=json.loads(manifest_path.read_text());assert manifest['synthetic_only'] and manifest['source_is_production'] is False
base=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw');backup=base/'synthetic.dump';assert hashlib.sha256(backup.read_bytes()).hexdigest()==manifest['source_snapshot_sha256']
pg='/usr/lib/postgresql/14/bin/';uid=pwd.getpwnam('postgres').pw_uid
log=base/'encoding-correction-private.log'
def run(args):
 result=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',*args],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 with log.open('a') as file:file.write(Path(args[0]).name+'\n'+result.stdout+result.stderr+'\n')
 log.chmod(0o600);assert result.returncode==0,'Inspect protected isolated encoding correction log';return result.stdout.strip()
def query(root,port,sql,db='apexretail_phase7c_test_phase7e'):
 return run([pg+'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',str(root),'-p',str(port),'-d',db,'-c',sql])
old={}
for area,entry in manifest['areas'].items():
 root=Path(entry['root']);port=entry['port'];assert root==base/area
 assert query(root,port,'SHOW data_directory')==str(root/'data')
 assert query(root,port,"SELECT count(*) FROM pg_stat_activity WHERE datname='apexretail_phase7c_test_phase7e' AND pid<>pg_backend_pid()",db='postgres')=='0','Area not idle; do not stop it'
 old[area]={**entry,'encoding_before':query(root,port,'SHOW server_encoding'),'head_before':query(root,port,'SELECT version_num FROM alembic_version'),'data_retained':True}
 assert old[area]['encoding_before']=='SQL_ASCII'
 state_path=Path(entry['private_state_path']);saved=base/(area+'-initial-sql-ascii-state.json');assert not saved.exists();saved.write_bytes(state_path.read_bytes());saved.chmod(0o600)
for area,entry in old.items():run([pg+'pg_ctl','-D',str(Path(entry['root'])/'data'),'-m','fast','-w','stop']);entry['stopped']=True
new={}
for area,entry in old.items():
 root=base/(area+'-utf8');assert not root.exists();root.mkdir();os.chown(root,uid,65534);root.chmod(0o770);port=entry['port']
 run([pg+'initdb','-D',str(root/'data'),'--auth-local=trust','--auth-host=reject','--username=postgres','--encoding=UTF8','--locale=C'])
 run([pg+'pg_ctl','-D',str(root/'data'),'-l',str(root/'server.log'),'-o',f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24 -k {root} -p {port}','-w','start'])
 query(root,port,'CREATE ROLE apex_user LOGIN',db='postgres');query(root,port,'CREATE DATABASE apexretail_phase7c_test_phase7e OWNER postgres',db='postgres')
 run([pg+'pg_restore','-h',str(root),'-p',str(port),'-d','apexretail_phase7c_test_phase7e','--no-owner','--exit-on-error',str(backup)])
 assert query(root,port,"SELECT pg_encoding_to_char(encoding)||'|'||datcollate||'|'||datctype FROM pg_database WHERE datname=current_database()")=='UTF8|C|C'
 assert query(root,port,"SELECT convert_to('Original — count Ω','UTF8') IS NOT NULL")=='t'
 head=query(root,port,'SELECT version_num FROM alembic_version');assert head=='p11aq_supplier_match_source'
 state_path=Path(entry['private_state_path']);state=json.loads((base/(area+'-initial-sql-ascii-state.json')).read_text());state['root']=str(root);state['encoding']='UTF8';state['collation']='C';state['old_cluster_retained']=entry['root'];url=f'postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host={root}&port={port}'
 state['env']['DATABASE_URL']=url;state['env']['APEX_PHASE7D_TEST_DATABASE_URL']=url;state_path.write_text(json.dumps(state,indent=2)+'\n');state_path.chmod(0o600)
 new[area]={'private_state_path':str(state_path),'root':str(root),'port':port,'same_synthetic_database_name':'apexretail_phase7c_test_phase7e','encoding':'UTF8','collation':'C','initial_head':head,'started':True}
manifest['initial_sql_ascii_clusters_retained']=old;manifest['areas']=new;manifest['correction']='explicit UTF8/C, verified non-ASCII conversion; original data directories retained and stopped; no production action';manifest_path.write_text(json.dumps(manifest,indent=2)+'\n');manifest_path.chmod(0o600)
Path(__file__).with_name('synthetic-test-areas-corrected.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps({'synthetic_only':True,'old_data_retained_and_stopped':True,'utf8_C_unicode_check_passed':True,'areas':new,'production_changed':False},indent=2))
