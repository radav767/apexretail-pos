"""ROOT EXECUTION ONLY: exact retained synthetic55448; never provision/stamp/reset.
Workspace preparation is separate. Root reviews/hashes this file before any action.
"""
import hashlib,json,os,pwd,re,subprocess,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent
assert os.geteuid()==0,'Coordinator root execution required'
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());root=Path(state['root']);control=json.loads(Path('/tmp/phase11-split-collection-state.json').read_text());source=Path(control['source'])
assert state['synthetic_only'] and state['area']=='pos' and state['port']==55448 and state['database']=='apexretail_phase7c_test_phase7e' and str(root)=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and state['encoding']=='UTF8'
assert root.resolve()==root and not (root/'data').is_symlink() and pwd.getpwuid((root/'data').stat().st_uid).pw_name=='postgres' and str(source).startswith('/tmp/apex-phase11-split-collection-source-')
u=urlsplit(state['env']['DATABASE_URL']);q=parse_qs(u.query);assert u.scheme=='postgresql+asyncpg' and u.hostname is None and u.path=='/'+state['database'] and q['host']==[str(root)] and q['port']==['55448']
pg='/usr/lib/postgresql/14/bin/';clean={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'}
def run(args):return subprocess.run(args,cwd='/tmp',env=clean,capture_output=True,text=True)
def sql(query):
 r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'psql','-h',str(root),'-p','55448','-d',state['database'],'-At','-v','ON_ERROR_STOP=1','-c',"SET timezone='UTC'; SET default_transaction_read_only=on; "+query]);assert r.returncode==0,'Synthetic read-only metadata/control query failed';return '\n'.join(v for v in r.stdout.splitlines() if v!='SET').strip()
def workers():
 found=0
 for process in Path('/proc').glob('[0-9]*'):
  if int(process.name)==os.getpid():continue
  try:env=(process/'environ').read_bytes()
  except (FileNotFoundError,PermissionError,ProcessLookupError):continue
  if any(part.startswith(b'DATABASE_URL=') and str(root).encode() in part for part in env.split(b'\0')):found+=1
 assert found==0,'Assigned synthetic environment is in use; do not control or migrate it'
 return found

def preflight():
 workers();data=json.loads(sql("SELECT json_build_object('encoding',current_setting('server_encoding'),'collation',current_setting('lc_collate'),'ctype',current_setting('lc_ctype'),'database',current_database(),'owner',(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()),'head',(SELECT version_num FROM alembic_version),'table_owners',(SELECT json_object_agg(tablename,tableowner) FROM pg_tables WHERE schemaname='public'),'other_sessions',(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()),'app_role',(SELECT json_build_object('superuser',rolsuper,'create_db',rolcreatedb,'create_role',rolcreaterole,'login',rolcanlogin) FROM pg_roles WHERE rolname='apex_user'))"));assert data['encoding']=='UTF8' and data['collation']=='C' and data['ctype']=='C' and data['database']==state['database'] and data['owner']=='postgres' and data['other_sessions']==0 and data['app_role']=={'superuser':False,'create_db':False,'create_role':False,'login':True};return data

def controls():
 result={};tables=sql("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version' ORDER BY tablename").splitlines()
 for name in tables:
  quoted='"'+name.replace('"','""')+'"';result[name]=json.loads(sql(f"SELECT json_build_object('rows',count(*),'sha256',encode(sha256(convert_to(COALESCE(string_agg(row_hash,'' ORDER BY row_hash),''),'UTF8')),'hex')) FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS row_hash FROM public.{quoted} t) q"))
 functions=json.loads(sql("SELECT COALESCE(json_object_agg(p.proname||'('||pg_get_function_identity_arguments(p.oid)||')',json_build_object('sha256',encode(sha256(convert_to(pg_get_functiondef(p.oid),'UTF8')),'hex'),'owner',pg_get_userbyid(p.proowner))),'{}'::json) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f'"));return {'tables':result,'functions':functions}

def migrate(target):
 for name,digest in control['genuine_predecessors'].items():assert hashlib.sha256((source/'backend/migrations/versions'/name).read_bytes()).hexdigest()==digest
 assert hashlib.sha256((source/'backend/migrations/versions/p11au_split_credit_refunds.py').read_bytes()).hexdigest()==control['candidate_AU']
 env={**state['env'],'PYTHONPATH':str(source/'backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','DATABASE_URL':f'postgresql+asyncpg://postgres@/{state["database"]}?host={root}&port=55448'}
 for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[key]='disabled'
 assert not (source/'backend/.env').exists()
 command=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','alembic','-c',str(source/'backend/alembic.ini'),'upgrade',target]
 r=subprocess.run(command,cwd=source/'backend',env=clean,capture_output=True,text=True);(out/(target+'-migration.log')).write_text(r.stdout+r.stderr);assert r.returncode==0,'Candidate migration failed; inspect its migration log; no stamp/reset'

action=sys.argv[1];assert action in {'status','start','preflight','migrateAT','migrateAU','stop'}
if action=='status':
 workers();r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'pg_ctl','-D',str(root/'data'),'status']);assert r.returncode in (0,3),'Unexpected control status';data={'running':r.returncode==0,'socket_present':(root/'.s.PGSQL.55448').exists(),'synthetic_only':True,'head_verified':False}
 if r.returncode==0:data.update(preflight());data['head_verified']=True
 (out/'status.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data))
elif action=='start':
 workers();status=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'pg_ctl','-D',str(root/'data'),'status']);assert status.returncode==3,'Start refused: retained cluster is not verified stopped'
 r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'pg_ctl','-D',str(root/'data'),'-l',str(root/'server.log'),'-o',f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24 -k {root} -p 55448','-w','start']);(out/'start.log').write_text(r.stdout+r.stderr);assert r.returncode==0,'Assigned retained cluster failed to start';print('Assigned retained synthetic cluster started; no provisioning/reset')
elif action=='stop':
 preflight();r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'pg_ctl','-D',str(root/'data'),'-m','fast','-w','stop']);(out/'stop.log').write_text(r.stdout+r.stderr);assert r.returncode==0;print('Assigned synthetic cluster stopped; data retained')
elif action=='preflight':
 data=preflight();(out/'database-preflight.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data))
else:
 data=preflight();aq=next((source/'backend/migrations/versions').glob('p11aq*.py'));required=re.search(r"revision\s*=\s*['\"]([^'\"]+)",aq.read_text())[1] if action=='migrateAT' else 'p11at_print_bridge_grants';assert data['head']==required,'Unexpected genuine starting revision; no stamp/reset'
 before=controls();(out/(action+'-before.json')).write_text(json.dumps(before,indent=2)+'\n');targets=['p11ar_accounting_outbox','p11as_document_mail','p11at_print_bridge_grants'] if action=='migrateAT' else ['p11au_split_credit_refunds']
 for target in targets:migrate(target);assert sql('SELECT version_num FROM alembic_version')==target
 after=controls();assert all(after['tables'].get(k)==v for k,v in before['tables'].items()),'Original synthetic rows changed';assert all(after['functions'].get(k)==v for k,v in before['functions'].items()),'Original AH/X/Y/Z or other existing function changed';(out/(action+'-after.json')).write_text(json.dumps(after,indent=2)+'\n');result={'start':required,'targets':targets,'final_head':preflight()['head'],'original_tables_preserved':len(before['tables']),'original_functions_preserved':len(before['functions']),'genuine_predecessors':control['genuine_predecessors'],'candidate_AU_sha256':control['candidate_AU'],'synthetic_only':True,'production_changed':False,'no_stamp_or_reset':True};(out/(action+'-result.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
