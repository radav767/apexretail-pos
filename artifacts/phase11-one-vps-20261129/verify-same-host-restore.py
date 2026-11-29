"""Restore live backup into a new private cluster ONLY; no recovered app/workers."""
import hashlib,json,os,pwd,shutil,subprocess,sys,tarfile,tempfile,time
from datetime import datetime,timezone
from pathlib import Path

assert os.geteuid()==0
os.umask(0o077)
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/phase11-one-vps-backup-state.json').read_text())
backup=Path(state['protected_backup_path'])
assert backup.parent==Path('/var/backups') and backup.name.startswith('apex-phase11-current-')
assert backup.stat().st_uid==0 and backup.stat().st_mode&0o777==0o700 and not backup.is_symlink()
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for name,field in [('database.dump','database_dump_sha256'),('config-source-media.tar','configuration_archive_sha256'),('controls.json','controls_sha256'),('files.json','private_inventory_sha256')]:
    p=backup/name;assert not p.is_symlink() and p.stat().st_uid==0 and p.stat().st_mode&0o777==0o600 and digest(p)==state[field]
assert shutil.disk_usage('/tmp').free>8*1024**3
available=next(int(v.split()[1])*1024 for v in Path('/proc/meminfo').read_text().splitlines() if v.startswith('MemAvailable:'))
assert available>1536*1024**2,'Unsafe available memory for isolated cluster'
sealed=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert digest(Path(python))==plan['python_sha256']
pguid=pwd.getpwnam('postgres').pw_uid
cluster=Path(tempfile.mkdtemp(prefix='apex-phase11-actual-restore-'));cluster.chmod(0o700);os.chown(cluster,pguid,65534)
database='apex_phase11_samehost_restore';port=55447;data=cluster/'data'
environment={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1'}
base=['/usr/bin/nice','-n','10','/usr/bin/ionice','-c','3','/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in environment.items()]]
started=False;begin=time.monotonic();steps=[]
def run(name,command,input_file=None):
    with (backup/(name+'.log')).open('x') as log:
        r=subprocess.run([*base,*command],cwd='/tmp',stdin=input_file,stdout=log,stderr=subprocess.STDOUT,timeout=120)
    steps.append({'step':name,'exit':r.returncode});assert r.returncode==0,'Inspect protected '+name+' log'
try:
    run('restore-initdb',['/usr/lib/postgresql/14/bin/initdb','-D',str(data),'--encoding=UTF8','--no-locale','--auth-local=peer','--auth-host=reject'])
    config=data/'postgresql.conf'
    with config.open('a') as f:f.write("\nlisten_addresses=''\nport=55447\nshared_buffers='16MB'\nwork_mem='1MB'\nmaintenance_work_mem='16MB'\nmax_connections=8\nmax_worker_processes=0\nmax_wal_senders=0\nwal_level=minimal\nautovacuum=off\n")
    run('restore-start',['/usr/lib/postgresql/14/bin/pg_ctl','-D',str(data),'-l',str(cluster/'server.log'),'-o','-k '+str(cluster)+' -c unix_socket_permissions=0700','-w','start']);started=True
    run('restore-createdb',['/usr/lib/postgresql/14/bin/createdb','-h',str(cluster),'-p',str(port),'-U','postgres','--template=template0',database])
    with (backup/'database.dump').open('rb') as f:
        run('restore-database',['/usr/lib/postgresql/14/bin/pg_restore','-h',str(cluster),'-p',str(port),'-U','postgres','--exit-on-error','--single-transaction','--no-owner','--no-acl','-d',database],f)
    # Controls cross a private pipe, never command-line arguments or public output.
    code="""import sys,json,psycopg2
from pathlib import Path
sys.path.insert(0,sys.argv[3]);from snapshot import capture
before=json.load(sys.stdin)
assert sys.argv[1].startswith('/tmp/apex-phase11-actual-restore-') and sys.argv[2]=='apex_phase11_samehost_restore'
c=psycopg2.connect(dbname=sys.argv[2],user='postgres',host=sys.argv[1],port=55447,options='-c default_transaction_read_only=on')
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute('SHOW listen_addresses');assert q.fetchone()[0]==''
  q.execute('SHOW data_directory');assert q.fetchone()[0]==sys.argv[1]+'/data'
 after=capture(c,before['columns'])
 for field in ['tables','numeric_controls','triggers','functions','open_shifts','shift_enforcement','revision']:
  assert before[field]==after[field],field+' restore mismatch'
 assert all(v['owner']=='postgres' for v in after['ownership'].values())
 print(json.dumps({'all_original_controls_match':True,'matched_tables':len(after['tables']),'all_guards_match':True,'ownership_mapping':'isolated postgres; original owners/ACL retained in private source metadata','application_workers_started':False,'production_overwritten':False}))
finally:c.rollback();c.close()
"""
    with (backup/'controls.json').open('rb') as f:
        run('restore-compare',[python,'-c',code,str(cluster),database,str(repo/'ops/phase11')],f)
    compared=json.loads((backup/'restore-compare.log').read_text())
    destination=backup/'restore-files';destination.mkdir(mode=0o700)
    expected=json.loads((backup/'files.json').read_text());names={i['path'].lstrip('/') for i in expected}
    with tarfile.open(backup/'config-source-media.tar') as archive:
        members=archive.getmembers();assert {m.name for m in members}==names and len(members)==len(names)
        for m in members:
            rel=Path(m.name);assert m.isfile() and not rel.is_absolute() and '..' not in rel.parts
            target=destination/rel;assert target.is_relative_to(destination)
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with archive.extractfile(m) as src,target.open('xb') as dst:shutil.copyfileobj(src,dst)
            target.chmod(0o600)
    assert all(digest(destination/i['path'].lstrip('/'))==i['sha256'] for i in expected)
    result={'scope':'same-host','source_dump_sha256':state['database_dump_sha256'],'config_media_archive_sha256':state['configuration_archive_sha256'],**compared,'configuration_file_count':len(expected),'all_file_hashes_match':True,'actual_restore_duration_seconds':round(time.monotonic()-begin,3),'completed_utc':datetime.now(timezone.utc).isoformat(),'private_backup_path':str(backup),'private_restore_cluster':str(cluster),'independent_disaster_recovery':False,'provider_restore_tested':False,'final_predeployment_recovery_point':False,'steps':steps}
    (backup/'same-host-restore.json').write_text(json.dumps(result,indent=2)+'\n');(backup/'same-host-restore.json').chmod(0o600)
    (out/'same-host-restore-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
finally:
    if started:
        with (backup/'restore-stop.log').open('x') as log:r=subprocess.run([*base,'/usr/lib/postgresql/14/bin/pg_ctl','-D',str(data),'-m','fast','-w','stop'],cwd='/tmp',stdout=log,stderr=subprocess.STDOUT,timeout=30)
        assert r.returncode==0,'Stop only the exact retained restore cluster; inspect private log'
