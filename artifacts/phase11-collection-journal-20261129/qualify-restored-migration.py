"""Apply only the collection refund journal revision on the private restored clone, never production."""
import hashlib,json,os,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
restore=json.loads((repo/'artifacts/phase11-one-vps-20261129/same-host-restore-result.json').read_text())
assert restore['scope']=='same-host' and restore['all_original_controls_match'] and not restore['production_overwritten']
cluster=Path(restore['private_restore_cluster']);assert str(cluster).startswith('/tmp/apex-phase11-actual-restore-') and not cluster.is_symlink()
backup=Path(restore['private_backup_path']);assert backup.parent==Path('/var/backups') and backup.stat().st_mode&0o777==0o700
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
assert not (repo/'backend/.env').exists(),'Never load recovered/live environment into clone migrations'
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'ops/phase11'),'APP_ENV':'production','JWT_SECRET':'isolated-restored-mail-migration-import-only','DATABASE_URL':f'postgresql+asyncpg://postgres@/apex_phase11_samehost_restore?host={cluster}&port=55447','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled'}
command=['/usr/bin/nice','-n','10','/usr/bin/ionice','-c','3','/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()]]
started=False
try:
 with (backup/'collection-journal-upgrade-start.log').open('x') as log:r=subprocess.run([*command,'/usr/lib/postgresql/14/bin/pg_ctl','-D',str(cluster/'data'),'-l',str(cluster/'server.log'),'-o','-k '+str(cluster)+' -c unix_socket_permissions=0700','-w','start'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,timeout=30)
 assert r.returncode==0;started=True
 code="""import sys,json,subprocess,os,psycopg2
from pathlib import Path
from snapshot import capture,compare
socket,source=sys.argv[1:];assert socket.startswith('/tmp/apex-phase11-actual-restore-')
c=psycopg2.connect(dbname='apex_phase11_samehost_restore',user='postgres',host=socket,port=55447,options='-c default_transaction_read_only=on')
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
 with c.cursor() as q:q.execute('SHOW data_directory');assert q.fetchone()[0]==socket+'/data'
 before=capture(c);c.rollback();assert before['revision']=='p11ag_collection_precision'
 revisions=['p11ah_collection_refund_journal','p11ai_collection_shift_lock']
 for revision in revisions:
  r=subprocess.run([sys.executable,'-m','alembic','upgrade',revision],cwd=source,env=os.environ,stdout=sys.stderr,stderr=sys.stderr,timeout=120)
  assert r.returncode==0
  after=capture(c,before['columns']);compare(before,after);assert after['revision']==revision;c.rollback()
 print(json.dumps({'scope':'same-host restored-data only','production_migrated':False,'application_workers_started':False,'completed_revisions':revisions,'all_original_rows_controls_guards_preserved':True,'original_tables_checked':len(before['tables']),'final_revision':revisions[-1]}))
finally:c.rollback();c.close()
"""
 with (backup/'collection-journal-upgrade-result.json').open('x') as result,(backup/'collection-journal-upgrade-private.log').open('x') as log:
  r=subprocess.run([*command,python,'-c',code,str(cluster),str(repo/'backend')],cwd='/tmp',stdout=result,stderr=log,timeout=180)
 assert r.returncode==0,'Inspect private clone migration log, never migrate/restore production'
 result=json.loads((backup/'collection-journal-upgrade-result.json').read_text());(out/'restored-migration-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
finally:
 if started:
  with (backup/'collection-journal-upgrade-stop.log').open('x') as log:r=subprocess.run([*command,'/usr/lib/postgresql/14/bin/pg_ctl','-D',str(cluster/'data'),'-m','fast','-w','stop'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,timeout=30)
  assert r.returncode==0,'Stop only the exact retained restore cluster'
