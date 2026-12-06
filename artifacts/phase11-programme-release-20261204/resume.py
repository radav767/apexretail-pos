"""Bounded ROOT-executed continuation of the retained synthetic AR destination.
No provisioning, dump restore, schema reset, old-data overwrite or downgrade.
"""
import argparse,hashlib,json,os,pwd,subprocess,sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
p=argparse.ArgumentParser();p.add_argument('action',choices=['inspect','start-inspect','continue','stop']);a=p.parse_args()
assert os.geteuid()==0;os.umask(0o077)
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
pointer=Path('/tmp/phase11-programme-release-state.json');assert pointer.is_file() and not pointer.is_symlink() and pointer.stat().st_uid==0 and pointer.stat().st_mode&0o777==0o600
s=json.loads(pointer.read_text());assert s['synthetic_only'] is True and s['port']==55443 and s['database'].startswith('apex_phase11_release_programme_') and s['socket'].startswith('/tmp/apex-phase11-release-pg-')
cluster=Path(s['socket']);private=Path(s['private_evidence']);home=Path(s['app_home']);payload=Path(s['payload']);python=s['python'];pg='/usr/lib/postgresql/14/bin/'
assert not any(p.is_symlink() for p in [cluster,private,home,payload])
assert private.stat().st_uid==0 and private.stat().st_mode&0o777==0o700 and home.stat().st_uid==65534 and home.stat().st_mode&0o777==0o700
planfile=private/'plan.json';plan=json.loads(planfile.read_text());assert all(plan[k]==s[k] for k in ['database','port']) and plan['socket']==str(cluster) and plan['payload']==str(payload)
assert plan['head']=='p11at_print_bridge_grants' and plan['commit']==s['source_commit'] and plan['ordered_revisions'][-3:]==['p11ar_accounting_outbox','p11as_document_mail','p11at_print_bridge_grants']
for k in ['runner','snapshot','owner_worker','python']:assert hashlib.sha256(Path(plan[k]).read_bytes()).hexdigest()==plan[k+'_sha256']
manifest=payload/'PAYLOAD.sha256';assert hashlib.sha256(manifest.read_bytes()).hexdigest()==plan['manifest_sha256']
for line in manifest.read_text().splitlines():
 digest,name=line.split('  ',1);q=Path(name);assert not q.is_absolute() and '..' not in q.parts and not (payload/q).is_symlink() and hashlib.sha256((payload/q).read_bytes()).hexdigest()==digest
interrupted=json.loads((private/'interrupted-after-AR/interrupted.json').read_text());assert interrupted['schema']=='p11ar_accounting_outbox'
assert (cluster/'data/pg_hba.conf').read_text()=='local all all peer map=phase11_rehearsal\nhost all all 0.0.0.0/0 reject\nhost all all ::0/0 reject\n'
assert (cluster/'data/pg_ident.conf').read_text()=='phase11_rehearsal postgres postgres\nphase11_rehearsal nobody apex_user\n'

def write(path,value):
 with path.open('x') as f:json.dump(value,f,sort_keys=True,indent=2);f.write('\n')
 path.chmod(0o600)
def command(args,name,*,user=None,env=None,expect=0,timeout=180):
 prefix=[] if user is None else ['/usr/sbin/runuser','-u',user,*(['-g','nogroup'] if user=='postgres' else []),'--']
 clean={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1',**(env or {})};log=private/(name+'.log')
 with log.open('x') as f:r=subprocess.run([*prefix,'/usr/bin/env','-i',*[k+'='+v for k,v in clean.items()],*args],cwd='/tmp',stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
 assert r.returncode==expect,(name,r.returncode,'Inspect private evidence only; no reset/restore permitted')
 return log

def sql(value,name):return command([pg+'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',str(cluster),'-p','55443','-d',s['database'],'-c',value],name,user='postgres')

def snapshot(name,columns=None):
 metadata=cluster/'resume-owner-metadata.json';metadata.write_text(json.dumps({'database':s['database'],'socket':str(cluster),'columns':columns}));metadata.chmod(0o640);os.chown(metadata,pwd.getpwnam('postgres').pw_uid,65534)
 code="""import json,sys,psycopg2
from snapshot import capture
s=json.load(open(sys.argv[1]));c=psycopg2.connect(dbname=s['database'],user='postgres',host=s['socket'],port=55443,options='-c default_transaction_read_only=on -c statement_timeout=180000 -c timezone=UTC')
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
 with c.cursor() as q:
  q.execute("SELECT current_database(),current_user,current_setting('data_directory'),current_setting('server_encoding'),current_setting('listen_addresses')");assert q.fetchone()==(s['database'],'postgres',s['socket']+'/data','UTF8','')
  q.execute(\"SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'\");assert q.fetchone()[0]==0
 a=capture(c,s['columns']);c.rollback();print(json.dumps(a,default=str))
finally:c.rollback();c.close()
"""
 return json.loads(command([python,'-c',code,str(metadata)],name,user='postgres',env={'PYTHONPATH':str(Path(plan['snapshot']).parent)}).read_text())

def equal_original(before,after,connect_transition=False):
 for field in ['tables','numeric_controls','ownership','open_shifts','shift_enforcement']:
  assert before[field]==after[field],('Original state differs',field)
 if connect_transition:
  # The first attempt explicitly granted only application CONNECT before the
  # failed bootstrap; this expected window is checked, not silently waived.
  assert before['app_role']=={'connect':False,'schema_create':False} and after['app_role']=={'connect':True,'schema_create':False}
 else:assert before['app_role']==after['app_role']
 assert all(t in after['triggers'] for t in before['triggers'])
 assert all(after['functions'].get(k)==v for k,v in before['functions'].items())

def stop(name):
 command([pg+'pg_ctl','-D',str(cluster/'data'),'-m','fast','-w','stop'],name,user='postgres',timeout=30);assert not(cluster/'data/postmaster.pid').exists()

if a.action=='inspect':
 assert not(cluster/'data/postmaster.pid').exists(),'Existing running destination requires coordination, not a second start'
 assert not(home/'ids.json').exists() and not(home/'newer-proof.json').exists(),'Partial application evidence must be reviewed before any seed retry'
 code="""import json,sys,hashlib
from pathlib import Path
from cryptography.hazmat.primitives import serialization
h=Path(sys.argv[1]);k=h/'synthetic-signing.pem';r=h/'synthetic-keyring.json'
assert k.stat().st_mode&0o777==0o600 and r.stat().st_mode&0o777==0o600
key=serialization.load_pem_private_key(k.read_bytes(),password=None);pub=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode();ring=json.loads(r.read_text());assert ring['keys']==[{'kid':'synthetic-release-only','public_key_pem':pub}]
print(json.dumps({'existing_private_key_and_public_ring_match':True,'public_keyring_sha256':hashlib.sha256(r.read_bytes()).hexdigest()}))
"""
 keys=json.loads(command([python,'-c',code,str(home)],'resume-existing-key-review',user='nobody').read_text())
 result={'synthetic_only':True,'stopped_exact_retained_cluster':True,'source_revision_evidence':'p11ar_accounting_outbox','actual_SQL_review_still_required':True,'original_key_material_reused_not_rotated':True,**keys}
 (out/'resume-inspect.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));sys.exit(0)

if a.action=='start-inspect':
 assert (out/'resume-inspect.json').exists() and not(cluster/'data/postmaster.pid').exists()
 command([pg+'pg_ctl','-D',str(cluster/'data'),'-l',str(cluster/'server.log'),'-o',f'-k {cluster} -p 55443 -c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24','-w','start'],'resume-start-exact-cluster',user='postgres',timeout=30)
 passed=False
 try:
  before=json.loads((private/'interrupted-after-AR/before.json').read_text());current=snapshot('resume-original-columns-review',before['columns']);assert current['revision']=='p11ar_accounting_outbox';equal_original(before,current,True)
  assert sql('SELECT (SELECT count(*) FROM accounting_mapping_versions),(SELECT count(*) FROM accounting_outbox_intents)','resume-AR-empty-review').read_text().strip()=='0|0'
  assert not(home/'ids.json').exists() and not(home/'newer-proof.json').exists()
  full=snapshot('resume-full-inspection');write(private/'resume-start-proof.json',full)
  result={'synthetic_only':True,'exact_retained_cluster_started_for_next_reviewed_step':True,'revision':'p11ar_accounting_outbox','failed_bootstrap_left_original_rows_controls_unchanged':True,'original_tables_checked':len(before['tables']),'AR_preparation_tables_empty':True,'owner_peer_and_read_only_verified':True,'original_keys_unchanged':True,'production_changed':False}
  (out/'resume-start-inspect.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));passed=True
 finally:
  if not passed:stop('resume-start-inspection-failure-stop')
 sys.exit(0)

if a.action=='stop':
 assert cluster/'data' != Path('/var/lib/postgresql')
 if (cluster/'data/postmaster.pid').exists():stop('resume-explicit-stop')
 print(json.dumps({'exact_synthetic_cluster_stopped':True,'production_changed':False}));sys.exit(0)

# Continue only the stopped-failure's reviewed existing AR state. Root must have
# explicitly started/inspected it with the preceding separate command.
assert (cluster/'data/postmaster.pid').exists() and (private/'resume-start-proof.json').exists()
try:
 before=json.loads((private/'resume-start-proof.json').read_text());current=snapshot('resume-before-newer-review',before['columns']);equal_original(before,current);assert current['revision']=='p11ar_accounting_outbox'
 assert not(home/'ids.json').exists() and not(home/'newer-proof.json').exists()
 env=json.loads((private/'runtime-env.json').read_text());assert env['APP_ENV']=='test' and env['DATABASE_URL']==f"postgresql+asyncpg://apex_user@/{s['database']}?host={cluster}&port=55443"
 for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DESKTOP_PRINT_MODE','ACCOUNTING_PREPARATION_MODE']:assert env[key]=='disabled'
 newer=json.loads(command([python,str(out/'newer-services.py'),str(home/'state.json'),'newer'],'resume-newer-real-services',user='nobody',env=env).read_text());assert newer['actual_service_newer_state'] is True
 sql('REVOKE CONNECT,TEMPORARY ON DATABASE '+s['database']+' FROM PUBLIC,apex_user; REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user','resume-re-fence-before-forward')
 baseline=snapshot('resume-current-newer-controls');assert baseline['revision']=='p11ar_accounting_outbox' and baseline['app_role']=={'connect':False,'schema_create':False}
 inventory={'synthetic':True,'remote_devices_contacted':False,'database_counts_only':True,'devices':baseline['tables']['devices']['count'],'offline_resolution_rows':baseline['tables']['offline_sale_resolutions']['count'],'open_shifts':baseline['open_shifts'],'retained_client_queue_sha256':hashlib.sha256((home/'retained-browser-queue.json').read_bytes()).hexdigest()}
 inventory_file=private/'resume-forward-inventory.json';write(inventory_file,inventory)
 clearance={k:plan[k] for k in ['commit','database','manifest_sha256']};clearance.update(expires_at=(datetime.now(timezone.utc)+timedelta(minutes=14)).isoformat(),sales_paused=True,open_shifts=baseline['open_shifts'],queue_policy='retain-and-replay-original-context-v1',device_queue_inventory_sha256=hashlib.sha256(inventory_file.read_bytes()).hexdigest(),revocations_must_survive=True,synthetic=True)
 cf=private/'resume-forward-clearance.json';write(cf,clearance);destination=private/'resume-forward-AS-AT';destination.mkdir(mode=0o700)
 command([python,plan['runner'],'--plan',str(planfile),'--plan-sha256',hashlib.sha256(planfile.read_bytes()).hexdigest(),'--clearance',str(cf),'--output',str(destination),'--rehearse'],'resume-actual-protected-forward',timeout=360)
 completed=json.loads((destination/'complete.json').read_text());assert completed['completed']==['p11as_document_mail','p11at_print_bridge_grants'] and completed['preserved'] is True
 sql('GRANT CONNECT ON DATABASE '+s['database']+' TO apex_user','resume-app-connect-after-forward')
 accepted=json.loads(command([python,str(out/'newer-services.py'),str(home/'state.json'),'after'],'resume-fresh-forward-services',user='nobody',env=env).read_text());assert accepted['forward_application_accepted'] is True
 sql('REVOKE CONNECT,TEMPORARY ON DATABASE '+s['database']+' FROM PUBLIC,apex_user; REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user','resume-final-synthetic-fence')
 result={'synthetic_only':True,'source_commit':s['source_commit'],'head':'p11at_print_bridge_grants','graph_nodes':96,'first_interruption':'after AR exit75 under genuine strict owner peer','original_failed_fixture_retained':True,'original_AQ_dump_restored_again':False,'old_restore_or_downgrade_performed':False,'forward_revisions':completed['completed'],'newer_state_tables_preserved':len(baseline['tables']),'owner_worker_sha256':plan['owner_worker_sha256'],'runner_sha256':plan['runner_sha256'],'snapshot_sha256':plan['snapshot_sha256'],'payload_manifest_sha256':plan['manifest_sha256'],'application_peer_principal':'OSnobody / DBapex_user','owner_peer_principal':'OSpostgres / DBpostgres','root_owner_mapping_added':False,'newer_service_evidence':newer,'fresh_forward_service_evidence':accepted,'production_changed':False,'final_frozen_candidate_acceptance':False,'actual_live_maintenance_devices_queues_clearance':False}
 (out/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps({'synthetic_interrupted_forward_rehearsal':'passed','head':result['head'],'newer_controls':newer['controls'],'production_changed':False}))
finally:
 stop('resume-final-stop-exact-cluster')
 (out/'resume-cleanup.json').write_text(json.dumps({'synthetic_only':True,'stopped_exact_retained_cluster':str(cluster),'data_logs_original_keys_retained':True,'production_changed':False},indent=2)+'\n')
