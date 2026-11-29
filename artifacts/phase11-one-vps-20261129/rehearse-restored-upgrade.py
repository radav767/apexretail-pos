"""Ordered interrupted/forward upgrade of ONLY the retained same-host restore."""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path

repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
assert os.geteuid()==0
os.umask(0o077)
restore=json.loads((out/'same-host-restore-result.json').read_text())
assert restore['scope']=='same-host' and restore['all_original_controls_match'] and not restore['production_overwritten']
cluster=Path(restore['private_restore_cluster']);assert str(cluster).startswith('/tmp/apex-phase11-actual-restore-') and not cluster.is_symlink()
backup=Path(restore['private_backup_path']);assert backup.parent==Path('/var/backups') and backup.stat().st_mode&0o777==0o700
sealed=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
source=Path('/tmp/apex-phase11-finite-candidate-257lzilw/source/backend')
assert (source/'app/main.py').read_bytes()==(repo/'backend/app/main.py').read_bytes()
assert sys.argv[1:] in [['interrupt'],['resume']]
action=sys.argv[1];url=f'postgresql+asyncpg://postgres@/apex_phase11_samehost_restore?host={cluster}&port=55447'
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'ops/phase11'),'APP_ENV':'production','JWT_SECRET':'isolated-restored-migration-import-only-not-runtime','DATABASE_URL':url,'SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled'}
base=['/usr/bin/nice','-n','10','/usr/bin/ionice','-c','3','/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()]]
started=False
def run(name,command,input_bytes=None):
    with (backup/(name+'.log')).open('x') as log:r=subprocess.run([*base,*command],cwd='/tmp',input=input_bytes,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    assert r.returncode==0,'Inspect protected '+name+' log; never downgrade/restore production'
try:
    run('upgrade-'+action+'-start',['/usr/lib/postgresql/14/bin/pg_ctl','-D',str(cluster/'data'),'-l',str(cluster/'server.log'),'-o','-k '+str(cluster)+' -c unix_socket_permissions=0700','-w','start']);started=True
    # All live source rows stay in this restored cluster. No app, providers,
    # copied LOGIN passwords or production migration runner is launched.
    code="""import sys,json,os,subprocess
from pathlib import Path
import psycopg2
from alembic.config import Config
from alembic.script import ScriptDirectory
from snapshot import capture,compare
socket,source,action=sys.argv[1:]
assert socket.startswith('/tmp/apex-phase11-actual-restore-') and os.environ['DATABASE_URL'].endswith('port=55447')
c=psycopg2.connect(dbname='apex_phase11_samehost_restore',user='postgres',host=socket,port=55447)
try:
 with c.cursor() as q:
  q.execute('SHOW data_directory');assert q.fetchone()[0]==socket+'/data'
  q.execute('SHOW listen_addresses');assert q.fetchone()[0]==''
  if action=='interrupt':
   q.execute('CREATE ROLE apex_user NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION')
   q.execute('REVOKE CONNECT ON DATABASE apex_phase11_samehost_restore FROM PUBLIC,apex_user')
   q.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user')
 c.commit();c.set_session(readonly=True,isolation_level='REPEATABLE READ')
 before=capture(c);c.rollback()
 cfg=Config(str(Path(source)/'alembic.ini'));cfg.set_main_option('script_location',str(Path(source)/'migrations'))
 graph=ScriptDirectory.from_config(cfg);ids=[r.revision for r in reversed(list(graph.iterate_revisions('p11ac_quote_refund_evidence','p10a_platform_management')))]
 assert len(ids)==29
 assert before['revision']==('p10a_platform_management' if action=='interrupt' else ids[4])
 selected=ids[:5] if action=='interrupt' else ids[5:]
 for revision in selected:
  r=subprocess.run([sys.executable,'-m','alembic','upgrade',revision],cwd=source,env=os.environ,stdout=sys.stderr,stderr=sys.stderr,timeout=120)
  assert r.returncode==0,'Ordered migration failed'
  after=capture(c,before['columns']);compare(before,after);assert after['revision']==revision;c.rollback()
 print(json.dumps({'restored_live_data_only':True,'production_migrated':False,'action':action,'completed_revisions':selected,'final_revision':selected[-1],'all_original_data_guards_preserved':True,'matched_original_tables':len(before['tables']),'application_workers_started':False,'app_connect_and_schema_create_fenced':before['app_role']=={'connect':False,'schema_create':False}}))
finally:c.rollback();c.close()
"""
    # Worker stdout is sanitized summary; stderr contains private migration logs.
    with (backup/('upgrade-'+action+'-result.json')).open('x') as result, (backup/('upgrade-'+action+'-private.log')).open('x') as log:
        r=subprocess.run([*base,python,'-c',code,str(cluster),str(source),action],cwd='/tmp',stdout=result,stderr=log,timeout=180)
    assert r.returncode==0,'Inspect protected upgrade '+action+' log; restored data retained'
    result=json.loads((backup/('upgrade-'+action+'-result.json')).read_text());(out/('upgrade-'+action+'-result.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
finally:
    if started:
        with (backup/('upgrade-'+action+'-stop.log')).open('x') as log:r=subprocess.run([*base,'/usr/lib/postgresql/14/bin/pg_ctl','-D',str(cluster/'data'),'-m','fast','-w','stop'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,timeout=30)
        assert r.returncode==0,'Exact restored cluster requires stop; no production restart'
