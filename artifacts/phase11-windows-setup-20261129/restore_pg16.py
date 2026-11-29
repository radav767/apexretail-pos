"""Independent synthetic PG14 -> PG16 full restore; never reads production."""
import hashlib,json,os,pwd,re,subprocess,sys,tempfile
from pathlib import Path
import psycopg2
from psycopg2 import sql

repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo/'ops/phase11'))
from snapshot import capture

state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
build=json.loads(Path('/tmp/phase11-pg16-build-state.json').read_text())
assert state['synthetic_only'] and build['synthetic_only']
source=Path(state['root']);binary=Path(build['prefix'])/'bin'
assert re.fullmatch(r'/tmp/apex-phase11-permissions-pg-[a-z0-9_]+',str(source)) and state['port']==55445
assert (source/'data/PG_VERSION').read_text().strip()=='14'
assert str(binary).startswith('/tmp/apex-phase11-pg16-build-')
db='apex_phase11_release_permission_rich';targetdb='apex_phase11_restore_pg16_rich'
owner=pwd.getpwnam('postgres')
root=Path(tempfile.mkdtemp(prefix='apex-phase11-restore-pg16-'));os.chown(root,owner.pw_uid,owner.pw_gid)
out=Path(tempfile.mkdtemp(prefix='apex-phase11-restore-pg16-evidence-'))
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','LC_ALL':'C','PGCONNECT_TIMEOUT':'5'}
def step(name,args,as_postgres=False):
    if as_postgres:args=['/usr/sbin/runuser','-u','postgres','--',*args]
    with (out/(name+'.log')).open('x') as f:
        r=subprocess.run(args,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=120)
    assert r.returncode==0,name+' failed; inspect private evidence'
    print(name+': passed',flush=True)
def connect(host,port,database):
    c=psycopg2.connect(dbname=database,user='postgres',host=str(host),port=port)
    c.set_session(readonly=True,isolation_level='REPEATABLE READ');return c
assert not (source/'data/postmaster.pid').exists(),'Expected retained fixture stopped at checkpoint'
source_options="-c listen_addresses='' -c port=55445 -c unix_socket_directories="+str(source)+" -c unix_socket_group=nogroup -c unix_socket_permissions=0770"
step('source-start',['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/lib/postgresql/14/bin/pg_ctl','-D',str(source/'data'),'-l',str(source/'server.log'),'-o',source_options,'-w','start'])
try:
    with connect(source,55445,db) as c:
        before=capture(c)
        with c.cursor() as q:
            q.execute('SELECT pg_export_snapshot()');snapshot=q.fetchone()[0]
        archive=out/'synthetic.dump'
        step('dump',[str(binary/'pg_dump'),'--host='+str(source),'--port=55445','--username=postgres','--dbname='+db,'--format=custom','--no-owner','--no-acl','--snapshot='+snapshot,'--file='+str(archive)])
    step('initdb',[str(binary/'initdb'),'-D',str(root/'data'),'--username=postgres','--auth-local=peer','--auth-host=reject','--encoding=UTF8','--locale=C.UTF-8'],True)
    (root/'data/pg_hba.conf').write_text('local all all peer map=phase11_restore\n')
    (root/'data/pg_ident.conf').write_text('phase11_restore root postgres\nphase11_restore postgres postgres\n')
    for name in ['pg_hba.conf','pg_ident.conf']:os.chown(root/'data'/name,owner.pw_uid,owner.pw_gid)
    with (root/'data/postgresql.conf').open('a') as f:
        f.write("\nlisten_addresses = ''\nport = 55446\nunix_socket_directories = '"+str(root)+"'\nunix_socket_permissions = 0700\n")
    os.chown(root/'data/postgresql.conf',owner.pw_uid,owner.pw_gid)
    step('target-start',[str(binary/'pg_ctl'),'-D',str(root/'data'),'-l',str(root/'server.log'),'-w','start'],True)
    try:
        admin=psycopg2.connect(dbname='postgres',user='postgres',host=str(root),port=55446);admin.autocommit=True
        with admin.cursor() as q:
            q.execute(sql.SQL('CREATE DATABASE {} OWNER postgres TEMPLATE template0 ENCODING \'UTF8\'').format(sql.Identifier(targetdb)))
        admin.close()
        step('restore',[str(binary/'pg_restore'),'--host='+str(root),'--port=55446','--username=postgres','--dbname='+targetdb,'--no-owner','--no-acl','--exit-on-error','--single-transaction',str(archive)])
        with connect(root,55446,targetdb) as c:
            after=capture(c,before['columns'])
            with c.cursor() as q:
                q.execute('SHOW listen_addresses');assert q.fetchone()[0]==''
                q.execute('SHOW data_directory');assert q.fetchone()[0]==str(root/'data')
                q.execute("SELECT count(*) FROM pg_roles WHERE rolname='apex_user'");assert q.fetchone()[0]==0,'Production-like LOGIN must not be restored'
        for field in ['tables','numeric_controls','open_shifts','shift_enforcement']:
            assert before[field]==after[field],field+' differs across restored engine'
        assert all(t in after['triggers'] for t in before['triggers']),'Original trigger changed'
        assert before['functions']==after['functions'],'Original function bodies changed'
        (out/'source-controls.json').write_text(json.dumps(before,indent=2))
        (out/'restored-controls.json').write_text(json.dumps(after,indent=2))
        summary={'synthetic_only':True,'source_version':before['server_version_num'],'restored_version':after['server_version_num'],'revision':after['revision'],'table_count':len(before['tables']),'rows':sum(t['count'] for t in before['tables'].values()),'rows_numeric_controls_shifts_revocations_queue_and_guards_preserved':True,'source_archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'ownership_acl_mapping':'all objects restored under isolated postgres; source owners/ACL retained separately; no LOGIN copied','windows_executed':False,'production_backup_or_restore':False,'target':str(root),'evidence':str(out)}
        (out/'result.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
    finally:
        step('target-stop',[str(binary/'pg_ctl'),'-D',str(root/'data'),'-m','fast','-w','stop'],True)
finally:
    step('source-stop',['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/lib/postgresql/14/bin/pg_ctl','-D',str(source/'data'),'-m','fast','-w','stop'])
