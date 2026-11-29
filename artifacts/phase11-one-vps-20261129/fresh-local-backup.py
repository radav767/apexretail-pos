"""Authorized live READ ONLY backup; root-only local files, never a deploy/restore."""
import contextlib,hashlib,io,json,os,re,runpy,shutil,subprocess,sys,tarfile,tempfile,time
from datetime import datetime,timezone
from pathlib import Path
import psycopg2

repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'ops/phase11'))
from permissions_preflight import database_url
from snapshot import capture
assert os.geteuid()==0,'Root-only backup custody required'
os.umask(0o077)
capacity=json.loads((Path(__file__).with_name('capacity-preflight.json')).read_text())
assert capacity['capacity_allows_bounded_same_host_test']
assert shutil.disk_usage('/var/backups').free>capacity['required_free_bytes_for_bounded_test']
root=Path(tempfile.mkdtemp(prefix='apex-phase11-current-',dir='/var/backups'));root.chmod(0o700)
def write(name,value):
    path=root/name
    with path.open('x') as f:json.dump(value,f,indent=2,default=str);f.flush();os.fsync(f.fileno())
    path.chmod(0o600)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
try:
    # Re-resolve actual runtime settings in memory; no dotenv or credential output.
    old=sys.argv;sys.argv=['production_preflight.py']
    try:
        with contextlib.redirect_stdout(io.StringIO()):runtime=runpy.run_path(str(repo/'artifacts/phase11-limited-release-20261127/production_preflight.py'))
    finally:sys.argv=old
    assert runtime['report']['candidate_settings_valid'] and runtime['report']['effective_signer_matches_active_ring_key']
    files={Path(item['path']) for item in capacity['configuration_files']}
    assert all(path.is_file() for path in files)
    # Follow only explicit local TLS/include dependencies from the active nginx config.
    files.add(Path('/etc/nginx/nginx.conf'))
    for path in list(files):
        if '/nginx/' not in str(path):continue
        for match in re.finditer(r'^\s*(?:ssl_certificate|ssl_certificate_key|ssl_dhparam|include)\s+(/[^;]+);',path.read_text(),re.M):
            name=match[1].strip()
            if any(c in name for c in '*?['):
                parent=Path(name).parent
                files.update(p for p in parent.glob(Path(name).name) if p.is_file())
            elif Path(name).is_file():files.add(Path(name))
    source=Path(runtime['report']['runtime_source'])
    for name in ['app','migrations']:
        files.update(p for p in (source/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts and not p.is_symlink())
    for name in ['alembic.ini','requirements.txt','requirements-runtime.lock']:
        if (source/name).is_file():files.add(source/name)
    for site in runtime['report']['nginx_sites']:
        for location in site['roots']:
            path=Path(location)
            if not path.is_dir():continue
            for index,p in enumerate(path.rglob('*')):
                assert index<100000,'Static inventory limit'
                if p.is_file():files.add(p)
    media=Path(runtime['candidate'].product_image_root)
    if media.exists():
        assert media.is_dir() and not media.is_symlink()
        files.update(p for p in media.rglob('*') if p.is_file() and not p.is_symlink())
    inventory=[]
    for path in sorted(files):
        assert path.is_absolute() and path.is_file()
        assert path.stat().st_size<64*1024**2,'Unexpected file size; explicit review required'
        inventory.append({'path':str(path),'resolved':str(path.resolve()),'sha256':digest(path),'bytes':path.stat().st_size,'uid':path.stat().st_uid,'gid':path.stat().st_gid,'mode':oct(path.stat().st_mode&0o777)})
    assert sum(i['bytes'] for i in inventory)<512*1024**2,'Backup file bound exceeded'
    write('files.json',inventory)
    with tarfile.open(root/'config-source-media.tar','x') as archive:
        for item in inventory:
            path=Path(item['path']);info=archive.gettarinfo(str(path.resolve()),arcname=item['path'].lstrip('/'))
            info.mode=0o600;info.uid=0;info.gid=0;info.uname='root';info.gname='root'
            assert info.isfile(),'Only regular backup members allowed'
            with path.open('rb') as f:archive.addfile(info,f)
    (root/'config-source-media.tar').chmod(0o600)
    assert all(digest(Path(i['path']))==i['sha256'] for i in inventory),'Files changed during capture; preserve partial copy and recapture'
    url=database_url()
    connection=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or url.query.get('host','/var/run/postgresql'),port=url.port or url.query.get('port',5432),connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=30000 -c lock_timeout=2000')
    started=datetime.now(timezone.utc).isoformat()
    try:
        connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
        with connection.cursor() as q:
            q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
            q.execute('SELECT current_database(),current_user');assert q.fetchone()==('apexretail_pos','apex_user')
            q.execute('SELECT pg_export_snapshot()');snapshot=q.fetchone()[0]
            q.execute('SELECT extname FROM pg_extension');assert {r[0] for r in q}<= {'plpgsql','pgcrypto'},'Unreviewed extension'
            for query in ['SELECT count(*) FROM pg_foreign_server','SELECT count(*) FROM pg_event_trigger']:
                q.execute(query);assert q.fetchone()[0]==0,'Unreviewed restore execution surface'
        sealed_root=Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
        plan=json.loads((Path((sealed_root/'latest-guard.txt').read_text())/'plan.json').read_text())
        worker=plan['python'];assert digest(Path(worker))==plan['python_sha256']
        owner_env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'ops/phase11')}
        control_code="""import sys,json,psycopg2
from snapshot import capture
c=psycopg2.connect(dbname='apexretail_pos',user='postgres',host='/var/run/postgresql',port=5432,options='-c default_transaction_read_only=on -c statement_timeout=30000 -c lock_timeout=2000')
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
 with c.cursor() as q:
  q.execute('SET TRANSACTION SNAPSHOT %s',(sys.argv[1],));q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute('SELECT current_database(),current_user');assert q.fetchone()==('apexretail_pos','postgres')
 print(json.dumps(capture(c),default=str))
finally:c.rollback();c.close()
"""
        with (root/'controls.json').open('x') as controls_file, (root/'owner-controls.log').open('x') as control_log:
            checked=subprocess.run(['/usr/sbin/runuser','-u','postgres','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in owner_env.items()],worker,'-c',control_code,snapshot],cwd='/tmp',stdout=controls_file,stderr=control_log,timeout=120)
        assert checked.returncode==0,'Owner read-only control capture failed; inspect protected log'
        controls=json.loads((root/'controls.json').read_text())
        assert (url.host or url.query.get('host','/var/run/postgresql')) in ['localhost','127.0.0.1','/var/run/postgresql'] and (url.port or 5432)==5432
        # Existing owner peer identity: no new grants or credential changes. Parent
        # holds all root-only output descriptors, so postgres need not enter backup dir.
        dump_env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PGHOST':'/var/run/postgresql','PGPORT':'5432','PGUSER':'postgres','PGOPTIONS':'-c default_transaction_read_only=on -c statement_timeout=30000 -c lock_timeout=2000'}
        with (root/'pg-dump.log').open('x') as log, (root/'database.dump').open('xb') as dump:
            result=subprocess.run(['/usr/bin/nice','-n','10','/usr/bin/ionice','-c','3','/usr/sbin/runuser','-u','postgres','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in dump_env.items()],'/usr/lib/postgresql/14/bin/pg_dump','--no-password','--format=custom','--snapshot='+snapshot,'--lock-wait-timeout=2000','apexretail_pos'],cwd='/tmp',stdout=dump,stderr=log,timeout=120)
        assert result.returncode==0,'Inspect protected pg-dump log; no live changes'
    finally:connection.rollback();connection.close()
    assert all(digest(Path(i['path']))==i['sha256'] for i in inventory),'Configuration/media changed across snapshot; recapture required'
    for path in root.iterdir():assert path.is_file() and not path.is_symlink();path.chmod(0o600)
    write('capture.json',{'source_database':'apexretail_pos','capture_started_utc':started,'capture_completed_utc':datetime.now(timezone.utc).isoformat(),'exported_snapshot_and_controls_match':True,'runtime':runtime['report'],'configured_media':{'path':str(media),'exists':media.exists()},'file_inventory_verified_stable':True,'live_sales_paused':False,'final_predeployment_recovery_point':False,'local_encryption':False,'root_only_permissions':True,'same_host_restore_verified':False,'independent_disaster_recovery':False,'limitations':'Local root-only copy shares VPS/disk failure domain. Configuration file stability checked, not a write-pause assertion; recapture during genuine predeployment pause.'})
    summary={'capture_started_utc':started,'capture_completed_utc':datetime.now(timezone.utc).isoformat(),'protected_backup_path':str(root),'database_dump_sha256':digest(root/'database.dump'),'configuration_archive_sha256':digest(root/'config-source-media.tar'),'controls_sha256':digest(root/'controls.json'),'private_inventory_sha256':digest(root/'files.json'),'database_dump_bytes':(root/'database.dump').stat().st_size,'configuration_archive_bytes':(root/'config-source-media.tar').stat().st_size,'configured_media_present':media.exists(),'source_tables':len(controls['tables']),'root_directory_mode':'0700','file_modes':'0600','source_database_modified':False,'final_predeployment_recovery_point':False,'independent_disaster_recovery':False}
    Path('/tmp/phase11-one-vps-backup-state.json').write_text(json.dumps(summary,indent=2)+'\n');Path('/tmp/phase11-one-vps-backup-state.json').chmod(0o600)
    print(json.dumps(summary))
except Exception as error:
    # Private exceptions/logs may contain object names; never echo live rows/DSNs.
    write('FAILED.json',{'error_type':type(error).__name__,'preserve_partial':True,'production_changed':False})
    print(json.dumps({'backup_complete':False,'error_type':type(error).__name__,'protected_partial_path':str(root),'details':'inspect private logs; no production change'}));raise SystemExit(1)
