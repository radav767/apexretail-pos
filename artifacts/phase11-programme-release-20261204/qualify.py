"""New synthetic peer-isolated guarded interruption/forward rehearsal only."""
import hashlib,json,os,pwd,secrets,shutil,subprocess,tempfile,sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
os.umask(0o077);assert os.geteuid()==0
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()==subprocess.check_output(['git','rev-parse','5187aee'],cwd=repo,text=True).strip()
assert not (repo/'backend/.env').exists()
assert not Path('/tmp/phase11-programme-release-state.json').exists(),'Existing rehearsal state requires explicit operator inspection; never provision blindly'
CANDIDATE=Path('/tmp/apexpos-phase11/ops/phase11')
CANDIDATE_HASHES={'release_guard.py':'97f560b9a82796d6a768f4683af7a64fbc333ee378006141b226b1985399de45','owner_worker.py':'034bf36dfe0c017c09855f0422b2140f890af02a598c421ea0e45484e84a57ba','snapshot.py':'fc11a5568852736c28def7130823189938cc75182ca49ebf8174185c48dbefa4'}
for name,digest in CANDIDATE_HASHES.items():
 assert hashlib.sha256((CANDIDATE/name).read_bytes()).hexdigest()==digest,'Frozen shared owner candidate changed; obtain reviewed hashes before execution'
pg='/usr/lib/postgresql/14/bin/';dump=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/synthetic.dump');assert hashlib.sha256(dump.read_bytes()).hexdigest()=='ff382ca5ac6ba53def869a6c4155f60a59b1d167afdf5cec4e319a72e7052830'
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');old=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=old['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==old['python_sha256']
# Existing sealed library files are verified without changing/recopying them.
sealed=Path(old['payload']);sealed_manifest=sealed/'PAYLOAD.sha256';assert hashlib.sha256(sealed_manifest.read_bytes()).hexdigest()==old['manifest_sha256'];sealed_count=0
for line in sealed_manifest.read_text().splitlines():
 digest,name=line.split('  ',1);p=sealed/name;assert not Path(name).is_absolute() and '..' not in Path(name).parts and not p.is_symlink() and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022 and hashlib.sha256(p.read_bytes()).hexdigest()==digest;sealed_count+=1
for command in [['/usr/bin/ss','-ltn'],['/usr/bin/ss','-lx']]:
 r=subprocess.run(command,capture_output=True,text=True,check=True);assert ':55443' not in r.stdout and '.s.PGSQL.55443' not in r.stdout,'Rehearsal port/socket is already in use; do not touch it'
private=Path(tempfile.mkdtemp(prefix='apex-phase11-release-evidence-'));private.chmod(0o700)
cluster=Path(tempfile.mkdtemp(prefix='apex-phase11-release-pg-'));cluster.chmod(0o770);os.chown(cluster,pwd.getpwnam('postgres').pw_uid,65534)
home=Path(tempfile.mkdtemp(prefix='apex-phase11-release-app-'));home.chmod(0o700);os.chown(home,65534,65534)
payload=Path(tempfile.mkdtemp(prefix='apex-phase11-release-payload-'));payload.chmod(0o755)
database='apex_phase11_release_programme_'+secrets.token_hex(4);state={'synthetic_only':True,'database':database,'socket':str(cluster),'port':55443,'app_home':str(home),'private_evidence':str(private),'payload':str(payload),'python':python,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()}
statefile=home/'state.json';statefile.write_text(json.dumps(state,indent=2));statefile.chmod(0o600);os.chown(statefile,65534,65534)
Path('/tmp/phase11-programme-release-state.json').write_text(json.dumps(state,indent=2));Path('/tmp/phase11-programme-release-state.json').chmod(0o600)
started=False

def command(args,name,*,user=None,env=None,expect=0,timeout=180):
 prefix=[] if user is None else ['/usr/sbin/runuser','-u',user,*(['-g','nogroup'] if user=='postgres' else []),'--']
 runenv={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1',**(env or {})}
 log=private/(name+'.log')
 with log.open('x') as stream:r=subprocess.run([*prefix,'/usr/bin/env','-i',*[k+'='+v for k,v in runenv.items()],*args],cwd='/tmp',stdout=stream,stderr=subprocess.STDOUT,timeout=timeout)
 assert r.returncode==expect,f'{name} failed ({r.returncode}); inspect PRIVATE evidence, no production action/old restore permitted'
 return log

def sql(statement,name,*,role='postgres',user='postgres',expect=0):
 return command([pg+'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',str(cluster),'-p','55443','-U',role,'-d',database,'-c',statement],name,user=user,expect=expect)

def guard_snapshot(name):
 code="""import json,sys,psycopg2
from snapshot import capture
s=json.load(open(sys.argv[1]));c=psycopg2.connect(dbname=s['database'],host=s['socket'],port=55443,user='postgres',options='-c default_transaction_read_only=on')
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
with c.cursor() as q:q.execute('SHOW data_directory');assert q.fetchone()[0]==s['socket']+'/data'
a=capture(c);c.rollback();c.close();print(json.dumps(a,default=str))
"""
 # Owner peer principal reads an owner-readable separate public metadata state.
 metadata=cluster/'guard-state.json';metadata.write_text(json.dumps({k:state[k] for k in ['database','socket']}));metadata.chmod(0o640);os.chown(metadata,pwd.getpwnam('postgres').pw_uid,65534)
 p=command([python,'-c',code,str(metadata)],name,user='postgres',env={'PYTHONPATH':str(repo/'ops/phase11')});return json.loads(p.read_text())

try:
 command([pg+'initdb','-D',str(cluster/'data'),'--auth-local=peer','--auth-host=reject','--username=postgres','--encoding=UTF8','--locale=C'],'initdb',user='postgres')
 for name,body in [('pg_hba.conf','local all all peer map=phase11_rehearsal\nhost all all 0.0.0.0/0 reject\nhost all all ::0/0 reject\n'),('pg_ident.conf','phase11_rehearsal postgres postgres\nphase11_rehearsal nobody apex_user\n')]:
  p=cluster/'data'/name;p.write_text(body);p.chmod(0o600);os.chown(p,pwd.getpwnam('postgres').pw_uid,65534)
 command([pg+'pg_ctl','-D',str(cluster/'data'),'-l',str(cluster/'server.log'),'-o',f'-k {cluster} -p 55443 -c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24','-w','start'],'start',user='postgres');started=True
 command([pg+'psql','-X','-v','ON_ERROR_STOP=1','-h',str(cluster),'-p','55443','-d','postgres','-c','CREATE ROLE apex_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS','-c','CREATE DATABASE '+database+' OWNER postgres'],'database-bootstrap',user='postgres')
 command([pg+'pg_restore','-h',str(cluster),'-p','55443','-d',database,'--no-owner','--exit-on-error',str(dump)],'restore-SYNTHETIC-AQ',user='postgres')
 verify=sql("SELECT current_database(),current_user,current_setting('data_directory'),current_setting('server_encoding'),datcollate,datctype FROM pg_database WHERE datname=current_database()",'destination-identity');v=verify.read_text().strip().split('|');assert v==[database,'postgres',str(cluster/'data'),'UTF8','C','C']
 assert sql('SELECT version_num FROM alembic_version','restored-head').read_text().strip()=='p11aq_supplier_match_source'
 sql('REVOKE CONNECT,TEMPORARY ON DATABASE '+database+' FROM PUBLIC,apex_user; REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user','initial-connection-DDL-fence')
 sql('SELECT current_user','deny-nobody-as-owner',role='postgres',user='nobody',expect=2)
 sql('SELECT current_user','deny-postgres-as-app',role='apex_user',user='postgres',expect=2)
 sql('SELECT current_user','deny-root-as-owner',role='postgres',user=None,expect=2)
 # App must also fail the connection fence with its correct peer principal.
 sql('SELECT current_user','deny-app-while-fenced',role='apex_user',user='nobody',expect=2)
 paths=subprocess.check_output(['git','ls-files','backend/app','backend/migrations','backend/alembic.ini','backend/requirements-runtime.lock','backend/requirements-documents.lock'],cwd=repo,text=True).splitlines()
 for name in paths:
  target=payload/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(repo/name,target);target.chmod(0o644)
 for name in CANDIDATE_HASHES:
  target=payload/'ops/phase11'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(CANDIDATE/name,target);target.chmod(0o644)
 for p in payload.rglob('*'):
  if p.is_dir():p.chmod(0o755)
 manifest=payload/'PAYLOAD.sha256';manifest.write_text('\n'.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(payload)) for p in sorted(payload.rglob('*')) if p.is_file())+'\n');manifest.chmod(0o644)
 graph_code="""import sys,json
from alembic.config import Config
from alembic.script import ScriptDirectory
c=Config(sys.argv[1]+'/backend/alembic.ini');c.set_main_option('script_location',sys.argv[1]+'/backend/migrations');g=ScriptDirectory.from_config(c);assert g.get_heads()==['p11at_print_bridge_grants'];nodes=list(g.walk_revisions());assert len(nodes)==96;ordered=[r.revision for r in reversed(list(g.iterate_revisions('p11at_print_bridge_grants','p10a_platform_management')))];assert ordered[-3:]==['p11ar_accounting_outbox','p11as_document_mail','p11at_print_bridge_grants'];print(json.dumps({'total_nodes':len(nodes),'ordered':ordered}))
"""
 graph=json.loads(command([python,'-c',graph_code,str(payload)],'graph',env={'APP_ENV':'test','JWT_SECRET':'synthetic-graph-only-secret-not-runtime'}).read_text())
 plan={'commit':state['source_commit'],'database':database,'socket':str(cluster),'port':55443,'start':'p10a_platform_management','head':'p11at_print_bridge_grants','payload':str(payload),'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'ordered_revisions':graph['ordered']}
 for name,path in [('python',Path(python)),('runner',payload/'ops/phase11/release_guard.py'),('snapshot',payload/'ops/phase11/snapshot.py'),('owner_worker',payload/'ops/phase11/owner_worker.py')]:plan[name]=str(path);plan[name+'_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
 planfile=private/'plan.json';planfile.write_text(json.dumps(plan,indent=2));planfile.chmod(0o600);plan_sha=hashlib.sha256(planfile.read_bytes()).hexdigest()
 def run_guard(name,interrupt=None):
  snapshot=guard_snapshot(name+'-current-controls');inventory={'synthetic':True,'remote_devices_contacted':False,'database_counts_only':True,'devices':snapshot['tables']['devices']['count'],'offline_resolution_rows':snapshot['tables']['offline_sale_resolutions']['count'],'open_shifts':snapshot['open_shifts'],'retained_client_queue_sha256':hashlib.sha256((home/'retained-browser-queue.json').read_bytes()).hexdigest() if (home/'retained-browser-queue.json').exists() else None}
  inventory_file=private/(name+'-inventory.json');inventory_file.write_text(json.dumps(inventory,sort_keys=True));inventory_file.chmod(0o600)
  clearance={k:plan[k] for k in ['commit','database','manifest_sha256']};clearance.update({'expires_at':(datetime.now(timezone.utc)+timedelta(minutes=14)).isoformat(),'sales_paused':True,'open_shifts':snapshot['open_shifts'],'queue_policy':'retain-and-replay-original-context-v1','device_queue_inventory_sha256':hashlib.sha256(inventory_file.read_bytes()).hexdigest(),'revocations_must_survive':True,'synthetic':True})
  cf=private/(name+'-clearance.json');cf.write_text(json.dumps(clearance));cf.chmod(0o600);destination=private/name;destination.mkdir(mode=0o700)
  args=[python,plan['runner'],'--plan',str(planfile),'--plan-sha256',plan_sha,'--clearance',str(cf),'--output',str(destination),'--rehearse']
  if interrupt is not None:args+=['--interrupt-after',str(interrupt)]
  command(args,name,expect=75 if interrupt else 0,timeout=360)
  return destination
 first=run_guard('interrupted-after-AR',1);assert json.loads((first/'interrupted.json').read_text())['schema']=='p11ar_accounting_outbox'
 # Restore ONLY the reviewed synthetic app CONNECT right, never CREATE/owner.
 sql('GRANT CONNECT ON DATABASE '+database+' TO apex_user','app-connect-for-newer-services')
 app_identity=sql("SELECT current_user,has_schema_privilege(current_user,'public','CREATE'),r.rolsuper,r.rolcreatedb,r.rolcreaterole,r.rolbypassrls FROM pg_roles r WHERE r.rolname=current_user",'application-peer-principal',role='apex_user',user='nobody');assert app_identity.read_text().strip()=='apex_user|f|f|f|f|f'
 env={'HOME':str(home),'TMPDIR':str(home),'APP_ENV':'test','JWT_SECRET':'synthetic-rehearsal-'+secrets.token_hex(32),'DATABASE_URL':f'postgresql+asyncpg://apex_user@/{database}?host={cluster}&port=55443','PYTHONPATH':str(payload/'backend'),'BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','COLLECTION_REFUND_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DESKTOP_PRINT_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled','ENTITLEMENT_ACTIVE_KEY_ID':'synthetic-release-only','ENTITLEMENT_SIGNING_KEY_FILE':str(home/'synthetic-signing.pem'),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(home/'synthetic-keyring.json'),'PRODUCT_IMAGE_ROOT':str(home/'synthetic-media')}
 runtime_env=private/'runtime-env.json';runtime_env.write_text(json.dumps(env));runtime_env.chmod(0o600)
 newer=command([python,str(out/'newer-services.py'),str(statefile),'newer'],'newer-real-services',user='nobody',env=env,timeout=180)
 newer_result=json.loads(newer.read_text());assert newer_result['actual_service_newer_state'] is True
 sql('REVOKE CONNECT,TEMPORARY ON DATABASE '+database+' FROM PUBLIC,apex_user; REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user','re-fence-before-forward')
 second=run_guard('forward-AS-AT');completed=json.loads((second/'complete.json').read_text());assert completed['completed']==['p11as_document_mail','p11at_print_bridge_grants'] and completed['preserved'] is True
 sql('GRANT CONNECT ON DATABASE '+database+' TO apex_user','app-connect-after-forward')
 forward=command([python,str(out/'newer-services.py'),str(statefile),'after'],'fresh-forward-services',user='nobody',env=env,timeout=180);forward_result=json.loads(forward.read_text());assert forward_result['forward_application_accepted'] is True
 sql('REVOKE CONNECT,TEMPORARY ON DATABASE '+database+' FROM PUBLIC,apex_user; REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user','final-synthetic-fence')
 result={'synthetic_only':True,'source_commit':state['source_commit'],'dump_sha256':hashlib.sha256(dump.read_bytes()).hexdigest(),'source_manifest_sha256':plan['manifest_sha256'],'runner_sha256':plan['runner_sha256'],'snapshot_sha256':plan['snapshot_sha256'],'owner_worker_sha256':plan['owner_worker_sha256'],'python_sha256':plan['python_sha256'],'sealed_runtime_manifest_sha256':hashlib.sha256(sealed_manifest.read_bytes()).hexdigest(),'sealed_files_verified':sealed_count,'graph_nodes':graph['total_nodes'],'head':'p11at_print_bridge_grants','initial_revision':'p11aq_supplier_match_source','interruption':'after AR (exit75)','forward_revisions':completed['completed'],'peer_mapping_owner_and_app_verified':True,'cross_principals_rejected':True,'app_superuser_DDL_bypass':False,'before_forward_original_tables':len(json.loads((second/'before.json').read_text())['tables']),'newer_service_evidence':newer_result,'forward_service_evidence':forward_result,'same_host_synthetic_only':True,'original_backup_unchanged':True,'old_restore_or_downgrade_performed':False,'production_deployed_or_changed':False,'actual_maintenance_devices_queues_clearance':False,'frozen_owner_candidate_overlay_only':True,'final_frozen_candidate_acceptance':False,'private_state_reference':'/tmp/phase11-programme-release-state.json'}
 (out/'result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps({'synthetic_guarded_forward_rehearsal':'passed','source_commit':state['source_commit'],'head':result['head'],'newer_controls':newer_result['controls'],'production_changed':False}))
finally:
 if started:
  command([pg+'pg_ctl','-D',str(cluster/'data'),'-m','fast','-w','stop'],'stop-exact-new-cluster',user='postgres',timeout=30)
  assert not (cluster/'data/postmaster.pid').exists()
  (out/'cleanup.json').write_text(json.dumps({'synthetic_only':True,'stopped_exact_new_cluster':str(cluster),'original_dump_preserved':True,'files_retained_for_review':True,'production_services_changed':False},indent=2)+'\n')
