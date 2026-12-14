"""Coordinator only: repair the exact disposable PG14 binary/library mismatch.

No application, provider, production service, migration, restore or configuration
operation. Before/after evidence contains digests/metadata, never business rows.
"""
import fcntl,hashlib,json,os,pwd,re,shlex,subprocess,tempfile,sys
from datetime import datetime,timezone
from pathlib import Path

assert len(sys.argv)<=2,'Only one exact disposable area argument is supported'
AREA=sys.argv[1] if len(sys.argv)==2 else 'documents'
SLOTS={
 'documents':('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8','55449','p11as_document_mail'),
 'integrations':('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8','55450','p11av_split_capture'),
}
assert AREA in SLOTS,'Only exact documents/integrations disposable slots are allowed'
socket_path,PORT,HEAD=SLOTS[AREA];ROOT=Path(socket_path)
DATA=ROOT/'data';DATABASE='apexretail_phase7c_test_phase7e'
BIN=Path('/usr/lib/postgresql/14/bin');PG=BIN/'postgres';CTL=BIN/'pg_ctl';PSQL=BIN/'psql'
OPTS=[str(PG),'-D',str(DATA),'-c','listen_addresses=','-c','unix_socket_permissions=0770','-c','unix_socket_group=65534','-c','shared_buffers=32MB','-c','max_connections=24','-k',str(ROOT),'-p',PORT]
ENV={'PATH':'/usr/bin:/bin','HOME':'/tmp','LC_ALL':'C','LANG':'C','PGOPTIONS':'-c default_transaction_read_only=on'}
assert os.geteuid()==0,'Coordinator root execution is required; child must not run this helper'

def ordinary(path,kind='file'):
    assert path.is_absolute() and not any(p.is_symlink() for p in [path,*path.parents]),'Exact fixture paths must not traverse symlinks'
    assert path.is_dir() if kind=='directory' else path.is_file(),f'Required exact fixture {kind} missing'

for directory in [ROOT,DATA,BIN]:ordinary(directory,'directory')
for file in [PG,CTL,PSQL,ROOT/'server.log',DATA/'PG_VERSION',DATA/'postmaster.opts',DATA/'postmaster.pid']:ordinary(file)
state_path=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw')/(AREA+'-state.json');ordinary(state_path)
state=json.loads(state_path.read_text());assert state['synthetic_only'] is True and state['area']==AREA and state['encoding']=='UTF8' and state['port']==int(PORT) and state['root']==str(ROOT) and state['database']==DATABASE
assert (DATA/'PG_VERSION').read_text().strip()=='14'
assert shlex.split((DATA/'postmaster.opts').read_text())==OPTS,'Original postmaster options differ; do not restart'
owner=pwd.getpwnam('postgres');assert ROOT.stat().st_uid==owner.pw_uid and DATA.stat().st_uid==owner.pw_uid

def command(args,timeout=60,input_text=None):
    result=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in ENV.items()],*map(str,args)],cwd='/tmp',capture_output=True,text=True,timeout=timeout,input=input_text)
    if result.returncode:raise RuntimeError('Exact fixture command failed: '+result.stdout[-2000:]+result.stderr[-2000:])
    return result.stdout

for executable in [PG,CTL,PSQL]:assert re.search(r'\b14\.25\b',command([executable,'--version'])),'Installed PG14.25 binary required'

def process():
    lines=(DATA/'postmaster.pid').read_text().splitlines();assert len(lines)>=8
    pid=int(lines[0]);assert pid>1 and lines[1]==str(DATA) and lines[3]==PORT and lines[4]==str(ROOT) and lines[5]=='' and lines[7].strip()=='ready'
    assert shlex.split((DATA/'postmaster.opts').read_text())==OPTS
    status=Path(f'/proc/{pid}/status').read_text();uids=next(line.split()[1:] for line in status.splitlines() if line.startswith('Uid:'));assert all(int(uid)==owner.pw_uid for uid in uids)
    argv=Path(f'/proc/{pid}/cmdline').read_bytes().rstrip(b'\0').split(b'\0');assert [v.decode() for v in argv]==OPTS,'Postmaster PID/arguments differ'
    return {'pid':pid,'pidfile_start_epoch':int(lines[2])}

def query(sql):
    # Every query connection is read-only by default, and also explicitly sets
    # READ ONLY before any metadata or table reads. -X excludes user psqlrc.
    # -f - emits every SELECT result from the transaction; compound -c may
    # expose only its final COMMIT result with this retained client/runtime.
    return command([PSQL,'-X','-q','-A','-t','-h',ROOT,'-p',PORT,'-d',DATABASE,'-v','ON_ERROR_STOP=1','-f','-'],timeout=180,input_text=sql+'\n')

def ident(value):return '"'+value.replace('"','""')+'"'

def inventory():
    sql="""BEGIN READ ONLY;
    SELECT json_build_object('read_only',current_setting('transaction_read_only'),'tables',COALESCE(json_agg(json_build_object('schema',n.nspname,'name',c.relname) ORDER BY n.nspname,c.relname),'[]'::json))
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p');COMMIT;"""
    value=json.loads(query(sql).strip());assert value['read_only']=='on';return value['tables']

def snapshot():
    tables=inventory();assert tables and len(tables)<300
    statements=["BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; SET LOCAL TIME ZONE 'UTC';",
      """SELECT json_build_object('kind','identity','version_num',current_setting('server_version_num')::int,'read_only',current_setting('transaction_read_only'),'database',current_database(),'database_owner',pg_get_userbyid((SELECT datdba FROM pg_database WHERE datname=current_database())),'data_directory',current_setting('data_directory'),'listen_addresses',current_setting('listen_addresses'),'socket_directories',current_setting('unix_socket_directories'),'socket_permissions',current_setting('unix_socket_permissions'),'socket_group',current_setting('unix_socket_group'),'port',current_setting('port'),'inet_address',inet_server_addr(),'start_epoch',extract(epoch from pg_postmaster_start_time())::bigint,'all_database_other_clients',(SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()),'foreign_tables',(SELECT count(*) FROM pg_class WHERE relkind='f'));
      SELECT json_build_object('kind','ownership','schema_owner',pg_get_userbyid((SELECT nspowner FROM pg_namespace WHERE nspname='public')),'tables',COALESCE(json_agg(json_build_object('schema',n.nspname,'name',c.relname,'kind',c.relkind,'owner',pg_get_userbyid(c.relowner)) ORDER BY n.nspname,c.relname),'[]'::json)) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p');
      SELECT json_build_object('kind','functions','items',COALESCE(json_agg(json_build_object('name',p.proname,'arguments',pg_get_function_identity_arguments(p.oid),'owner',pg_get_userbyid(p.proowner),'definition_sha256',encode(sha256(convert_to(pg_get_functiondef(p.oid),'UTF8')),'hex')) ORDER BY p.proname,pg_get_function_identity_arguments(p.oid)),'[]'::json)) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind IN ('f','p','w');
      SELECT json_build_object('kind','heads','items',json_agg(version_num ORDER BY version_num)) FROM public.alembic_version;"""]
    for table in tables:
        name=ident(table['schema'])+'.'+ident(table['name'])
        # Plain SQL/C builtins only: no plpgsql invocation before the library
        # mismatch is repaired, no row values are emitted, no foreign scans.
        label=json.dumps(table,separators=(',',':')).replace("'","''")
        statements.append("SELECT json_build_object('kind','table','identity','"+label+"'::json,'count',count(*),'row_hashes',COALESCE(json_agg(h ORDER BY h),'[]'::json)) FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h FROM ONLY "+name+" AS t) AS digest_rows;")
    statements.append("SELECT json_build_object('kind','final_clients','count',(SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()));COMMIT;")
    rows=[json.loads(line) for line in query('\n'.join(statements)).splitlines() if line.strip()]
    identity=next(row for row in rows if row['kind']=='identity');assert identity['read_only']=='on' and identity['database']==DATABASE and identity['data_directory']==str(DATA) and identity['database_owner']=='postgres'
    assert identity['listen_addresses']=='' and identity['inet_address'] is None and identity['socket_directories']==str(ROOT) and identity['socket_permissions']=='0770' and identity['socket_group']=='65534' and identity['port']==PORT
    assert identity['all_database_other_clients']==0 and identity['foreign_tables']==0 and rows[-1]=={'kind':'final_clients','count':0},'Other database clients or foreign tables prevent exact fixture restart'
    ownership=next(row for row in rows if row['kind']=='ownership');assert [(r['schema'],r['name']) for r in ownership['tables']]==[(r['schema'],r['name']) for r in tables],'Schema inventory changed during snapshot'
    values=[]
    for row in rows:
        if row['kind']=='table':
            hashes=row.pop('row_hashes');assert len(hashes)==row['count'] and all(re.fullmatch('[a-f0-9]{64}',h) for h in hashes)
            row['row_multiset_sha256']=hashlib.sha256(''.join(hashes).encode()).hexdigest();values.append(row)
    heads=next(row for row in rows if row['kind']=='heads');assert heads['items']==[HEAD],'Exact disposable slot schema head differs'
    return {'identity':identity,'ownership':ownership,'functions':next(row for row in rows if row['kind']=='functions'),'heads':heads,'tables':values}

# Separate evidence from browser acceptance. No overwrite or automatic rollback
# is attempted if a check fails; preserve the exact stopped/running destination.
evidence=Path(tempfile.mkdtemp(prefix='apex-phase11-documents-restart-'));evidence.chmod(0o700)
attempt_started=datetime.now(timezone.utc).isoformat()
lockfile=ROOT/'coordinator-restart.lock';assert not lockfile.is_symlink()
if lockfile.exists():ordinary(lockfile)
with lockfile.open('a') as locked:
    os.fchmod(locked.fileno(),0o600)
    fcntl.flock(locked,fcntl.LOCK_EX|fcntl.LOCK_NB)
    before_process=process();before=snapshot();assert before['identity']['version_num']==140024,'Only demonstrated running14.24→installed14.25 mismatch qualifies'
    assert abs(before['identity']['start_epoch']-before_process['pidfile_start_epoch'])<=1
    (evidence/'before.json').write_text(json.dumps({'process':before_process,**before},indent=2)+'\n');(evidence/'before.json').chmod(0o600)
    assert process()==before_process
    # Last read-only all-database client check immediately before exact stop.
    clients=query("BEGIN READ ONLY;SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid();COMMIT;").strip();assert clients=='0'
    stopped=command([CTL,'-D',DATA,'-m','fast','-w','stop']);(evidence/'stop.log').write_text(stopped)
    assert not (DATA/'postmaster.pid').exists(),'Exact fixture postmaster did not stop'
    # -D is supplied once; all remaining settings are the verified original opts.
    started=command([CTL,'-D',DATA,'-l',ROOT/'server.log','-o',shlex.join(OPTS[3:]),'-w','start']);(evidence/'start.log').write_text(started)
    after_process=process();after=snapshot();(evidence/'after.json').write_text(json.dumps({'process':after_process,**after},indent=2)+'\n');(evidence/'after.json').chmod(0o600)
    assert after['identity']['version_num']==140025 and after_process['pid']!=before_process['pid']
    assert after['identity']['start_epoch']>before['identity']['start_epoch']
    for field in ['ownership','functions','heads','tables']:assert after[field]==before[field],f'Synthetic fixture {field} differs; preserve evidence and investigate, never restore/reset'
    for field in ['database','database_owner','data_directory','listen_addresses','socket_directories','socket_permissions','socket_group','port','inet_address']:assert after['identity'][field]==before['identity'][field]
    result={'area':AREA,'attempt_started_UTC':attempt_started,'completed_UTC':datetime.now(timezone.utc).isoformat(),'synthetic_only':True,'source_version':140024,'destination_version':140025,'database':DATABASE,'socket':str(ROOT),'port':int(PORT),'all_database_other_clients_before_after':0,'public_tables':len(before['tables']),'public_functions':len(before['functions']['items']),'owners_heads_rows_function_definitions_unchanged':True,'same_original_options':True,'Unix_only':True,'provider_application_workers_started':False,'production_services_changed':False,'migration_restore_reset_performed':False,'browser_acceptance':False,'before_sha256':hashlib.sha256((evidence/'before.json').read_bytes()).hexdigest(),'after_sha256':hashlib.sha256((evidence/'after.json').read_bytes()).hexdigest()}
    (evidence/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({**result,'evidence_directory':str(evidence)},sort_keys=True))
