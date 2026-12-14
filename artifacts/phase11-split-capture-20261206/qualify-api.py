"""COORDINATOR ROOT ONLY: genuine AT→frozen AU→AV in reserved synthetic55450.
Preserves existing rows/guards/data; no restore, reset, stamp, downgrade or role edit.
"""
import ast,hashlib,json,os,pwd,shutil,subprocess,sys,tempfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
assert os.geteuid()==0,'Root coordinator must inspect and execute'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent
main=Path('/tmp/apexpos-phase11');pointer=Path('/tmp/phase11-split-capture-state.json')
private=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json').read_text())
root=Path(private['root']);pg='/usr/lib/postgresql/14/bin/'
assert private['synthetic_only'] and private['area']=='integrations' and private['port']==55450 and private['database']=='apexretail_phase7c_test_phase7e' and str(root)=='/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8' and private['encoding']=='UTF8'
# Verify the retained on-disk destination; never follow or repair an alternate
# data/root symlink and never change owner, role, HBA, configuration or mode.
postgres=pwd.getpwnam('postgres');data=root/'data'
assert root.resolve(strict=True)==root and not root.is_symlink() and root.is_dir()
assert data.resolve(strict=True)==data and not data.is_symlink() and data.is_dir()
assert root.stat().st_uid==postgres.pw_uid and data.stat().st_uid==postgres.pw_uid,'Reserved root/data must already belong to OSpostgres'
assert (data/'PG_VERSION').read_text().strip()=='14'
u=urlsplit(private['env']['DATABASE_URL']);q=parse_qs(u.query)
assert u.hostname is None and u.path=='/'+private['database'] and q['host']==[str(root)] and q['port']==['55450']
assert private['env']['DATABASE_URL']==private['env']['APEX_PHASE7D_TEST_DATABASE_URL']
planbase=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((planbase/'latest-guard.txt').read_text())/'plan.json').read_text())
assert private['python']==plan['python'] and hashlib.sha256(Path(private['python']).read_bytes()).hexdigest()==plan['python_sha256']
manifest=json.loads((out/'SOURCE.json').read_text())
for name,digest in manifest['files'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,'Owned source drift: '+name
base=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--']
def cmd(args,check=True):
 r=subprocess.run(args,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 if check:assert r.returncode==0,'Isolated command failed; inspect retained private diagnostics'
 return r
def no_reserved_workers():
 # Inspect only whether a process owns this exact synthetic environment. Never
 # print/save any environment value, command line, credential or customer data.
 for process in Path('/proc').glob('[0-9]*'):
  if int(process.name)==os.getpid():continue
  try:environment=(process/'environ').read_bytes().split(b'\0')
  except (FileNotFoundError,PermissionError,ProcessLookupError):continue
  for part in environment:
   key,separator,value=part.partition(b'=')
   if not separator:continue
   if key==b'PGHOST' and value==str(root).encode():raise AssertionError('Reserved synthetic environment has another active process; do not control/migrate')
   if key==b'PGPORT' and value==b'55450':raise AssertionError('Reserved synthetic port environment has another active process; do not control/migrate')
   if key.endswith(b'DATABASE_URL'):
    # Handles literal or URL-encoded Unix-socket hosts without exposing the DSN.
    try:
     process_query=parse_qs(urlsplit(value.decode()).query)
     uses_reserved=process_query.get('host')==[str(root)] or process_query.get('port')==['55450']
    except (ValueError,UnicodeDecodeError):uses_reserved=str(root).encode() in value
    assert not uses_reserved,'Reserved synthetic DB environment has another active process; do not control/migrate'
 return True
no_reserved_workers()
status=cmd(base+[pg+'pg_ctl','-D',str(root/'data'),'status'],False)
assert status.returncode in (0,3),'Unexpected reserved cluster state'
action=sys.argv[1] if len(sys.argv)>1 else 'inspect';assert action in {'prepare','inspect','migrate','tests','stop'}
if action=='prepare':
 assert not pointer.exists(),'Existing capture state: inspect; no automatic overwrite'
 assert not (main/'backend/.env').exists() and not (repo/'backend/.env').exists()
 assert shutil.disk_usage(root).free>5*1024**3
 source=Path(tempfile.mkdtemp(prefix='apex-phase11-split-capture-source-'));source.chmod(0o755)
 names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend'],cwd=main).decode().split('\0')
 baseline={}
 for name in sorted(set(filter(None,names))):
  original=main/name
  assert not Path(name).is_absolute() and '..' not in Path(name).parts and '.env' not in Path(name).parts and not original.is_symlink()
  if not original.is_file():continue
  target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
  baseline[name]=hashlib.sha256(target.read_bytes()).hexdigest()
 for name in manifest['files']:
  if name.startswith('backend/'):
   target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/name,target)
 finance=Path('/tmp/apexpos-phase11-programme-finance/backend/migrations/versions/p11au_split_credit_refunds.py')
 assert hashlib.sha256(finance.read_bytes()).hexdigest()=='3d1318654e9c526d1d6001f421a7ac74058bc95f54a5e06a8a10c73b603b9ae4'
 target_au=source/'backend/migrations/versions'/finance.name
 if target_au.exists():assert target_au.read_bytes()==finance.read_bytes(),'Root AU differs from qualified final source'
 else:shutil.copy2(finance,target_au)
 patches={
  'backend/app/main.py':('\napp.include_router(split_checkout_router, prefix="/api")','\nfrom app.sales.split_capture import router as split_capture_router\napp.include_router(split_capture_router, prefix="/api")\napp.include_router(split_checkout_router, prefix="/api")'),
  'backend/app/models/__init__.py':None,
  'backend/app/sales/commands.py':('    subscription = await require_new_write(db, data.company_id)','    from .split_capture_proof import native_new_command_fence\n    await native_new_command_fence(db,data,actor)\n    subscription = await require_new_write(db, data.company_id)')}
 for name,patch in patches.items():
  target=source/name;text=target.read_text()
  if patch:
   assert text.count(patch[0])==1,'Shared patch anchor changed: '+name;text=text.replace(*patch)
  else:
   assert 'SplitCaptureOrigin' not in text;text+='\nfrom .split_capture import SplitCaptureOrigin\n'
  target.write_text(text)
 state={'synthetic_only':True,'source':str(source),'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=main,text=True).strip(),'baseline':baseline,'working_tree_overlay':True,'initial_running':status.returncode==0,'started_here':False,'private':tempfile.mkdtemp(prefix='apex-phase11-split-capture-diagnostics-'),'owned_manifest_sha256':hashlib.sha256((out/'SOURCE.json').read_bytes()).hexdigest(),'shared':{name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in patches}}
 Path(state['private']).chmod(0o700);pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
 print('Prepared isolated source overlay only; no DB/service/migration action');raise SystemExit()
assert pointer.exists(),'Prepare and inspect explicit source overlay first'
state=json.loads(pointer.read_text());source=Path(state['source']);diagnostics=Path(state['private'])
assert state['synthetic_only'] and str(source).startswith('/tmp/apex-phase11-split-capture-source-') and state['owned_manifest_sha256']==hashlib.sha256((out/'SOURCE.json').read_bytes()).hexdigest()
for name,digest in manifest['files'].items():
 if name.startswith('backend/'):assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,'Runtime owned source drift'
for name,digest in state['shared'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
assert not (source/'backend/.env').exists()
def execute(args,label):
 r=cmd(args,False);log=diagnostics/(label+'.log');assert not log.exists(),'Preserve original diagnostics before retry';log.write_text(r.stdout+r.stderr);log.chmod(0o600);assert r.returncode==0,'Isolated step failed; private diagnostic '+label
 return r.stdout.strip()
def query(sql):
 return cmd(base+[pg+'psql','-h',str(root),'-p','55450','-d',private['database'],'-At','-v','ON_ERROR_STOP=1','-c',sql]).stdout.strip()
def controls():
 tables={}
 names=query("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version' ORDER BY tablename").splitlines()
 for table in names:
  assert table.replace('_','').isalnum()
  digest,count=query('SELECT md5(COALESCE(string_agg(to_jsonb(t)::text,E\'\\n\' ORDER BY to_jsonb(t)::text),\'\')),count(*) FROM public."'+table+'" t').split('|');tables[table]={'rows':int(count),'md5':digest}
 functions=json.loads(query("SELECT COALESCE(jsonb_object_agg(identity,md5(body)),'{}') FROM (SELECT p.oid::regprocedure::text identity,pg_get_functiondef(p.oid) body FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f') s"))
 return {'tables':tables,'functions':functions}
def preflight():
 no_reserved_workers()
 assert query("SELECT current_setting('data_directory')||'|'||current_setting('listen_addresses')||'|'||current_setting('port')||'|'||current_setting('unix_socket_directories')||'|'||current_setting('unix_socket_permissions')||'|'||current_setting('unix_socket_group')||'|'||current_setting('shared_buffers')||'|'||current_setting('max_connections')")==str(data)+'||55450|'+str(root)+'|0770|65534|32MB|24','Running reserved cluster options differ; no silent restart/configuration change'
 assert query("SELECT current_database()||'|'||current_user||'|'||current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype')")=='apexretail_phase7c_test_phase7e|postgres|UTF8|C|C'
 assert query("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()")=='postgres'
 assert query("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")=='0','Other clients active: do not migrate'
 return query('SELECT version_num FROM alembic_version')
if action=='inspect':
 print(json.dumps({'reserved_synthetic_port':55450,'running':status.returncode==0,'head':preflight() if status.returncode==0 else 'not inspected while stopped','source_lead_head':state['lead_head'],'database_changed':False}));raise SystemExit()
if action=='migrate':
 assert not (out/'AV-attempt.json').exists(),'Existing attempt: inspect, no automatic repeat'
 (out/'AV-attempt.json').write_text(json.dumps({'synthetic_only':True,'reserved_port':55450,'retained_destination':str(root),'source_lead_head':state['lead_head'],'private_diagnostics':str(diagnostics),'restore_reset_stamp_downgrade':False},indent=2)+'\n')
 if status.returncode==3:
  no_reserved_workers()
  ss=shutil.which('ss',path='/usr/bin:/bin');assert ss,'Socket availability inspection tool missing; do not start'
  assert not cmd([ss,'-H','-ltn','sport = :55450']).stdout.strip(),'Reserved port already has a TCP listener; do not start'
  assert not (root/'.s.PGSQL.55450').exists() and not (root/'.s.PGSQL.55450.lock').exists(),'Reserved socket/lock remains; inspect without deleting'
  options=f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24 -k {root} -p 55450'
  execute(base+[pg+'pg_ctl','-D',str(data),'-l',str(root/'server.log'),'-o',options,'-w','-t','30','start'],'start-exact-reserved-cluster');state['started_here']=True;pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
 assert preflight()=='p11at_print_bridge_grants'
 before=controls();(out/'AV-before.json').write_text(json.dumps(before,indent=2)+'\n')
 env={**private['env'],'DATABASE_URL':f'postgresql+asyncpg://postgres@/{private["database"]}?host={root}&port=55450','PYTHONPATH':str(source/'backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test'}
 for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[name]='disabled'
 heads=[]
 for target in ['p11au_split_credit_refunds','p11av_split_capture']:
  r=subprocess.run(base+['/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','alembic','-c',str(source/'backend/alembic.ini'),'upgrade',target],cwd=source/'backend',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
  log=diagnostics/(target+'.log');log.write_text(r.stdout+r.stderr);log.chmod(0o600);assert r.returncode==0,'Genuine migration failed; inspect retained private diagnostics'
  assert preflight()==target;heads.append(target)
 after=controls();(out/'AV-after.json').write_text(json.dumps(after,indent=2)+'\n')
 assert all(after['tables'].get(k)==v for k,v in before['tables'].items()),'Original populated rows changed'
 assert all(after['functions'].get(k)==v for k,v in before['functions'].items()),'Original guard/function changed'
 (out/'AV-result.json').write_text(json.dumps({'synthetic_only':True,'source_lead_head':state['lead_head'],'genuine_heads':heads,'original_tables_preserved':len(before['tables']),'original_functions_preserved':len(before['functions']),'candidate_AV_sha256':manifest['files']['backend/migrations/versions/p11av_split_capture.py'],'candidate_AU_sha256':'3d1318654e9c526d1d6001f421a7ac74058bc95f54a5e06a8a10c73b603b9ae4','retained_data':True,'same_host_only':True,'no_production_provider_changes':True},indent=2)+'\n')
 print('Genuine reserved syntheticAT→AU→AV preserves original populated tables/guards; retained destination')
elif action=='tests':
 assert status.returncode==0 and preflight()=='p11av_split_capture'
 env={**private['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'disabled','COLLECTION_REFUND_MODE':'disabled','SPLIT_COLLECTION_REFUND_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DISPATCH_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled'}
 result=cmd(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','pytest','-p','no:cacheprovider','-q',str(source/'backend/tests/test_phase11_split_capture_api.py')],False)
 log=out/'api-tests.log';assert not log.exists(),'Preserve original test evidence before retry';log.write_text(result.stdout+result.stderr);print(result.stdout+result.stderr);raise SystemExit(result.returncode)
elif action=='stop':
 assert state['started_here'],'Do not stop an originally running or unowned cluster'
 assert preflight()=='p11av_split_capture'
 execute(base+[pg+'pg_ctl','-D',str(root/'data'),'stop','-m','fast'],'stop-exact-owned-reserved-cluster');print('Stopped only exact runner-started synthetic cluster; data retained')
