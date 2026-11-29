"""Read-only capacity/config-file metadata for the authorized one-VPS backup."""
import contextlib,io,json,os,runpy,sys,shutil
from pathlib import Path
import psycopg2

repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo/'ops/phase11'))
from permissions_preflight import database_url
url=database_url()
connection=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or url.query.get('host','/var/run/postgresql'),port=url.port or url.query.get('port',5432),connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=10000 -c lock_timeout=2000')
try:
    connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
    with connection.cursor() as q:
        q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
        q.execute('SELECT pg_database_size(current_database())');size=q.fetchone()[0]
        q.execute("SELECT setting FROM pg_settings WHERE name='data_directory'");row=q.fetchone();data_directory=row[0] if row else None
finally:connection.rollback();connection.close()
old_argv=sys.argv;sys.argv=['production_preflight.py']
try:
    with contextlib.redirect_stdout(io.StringIO()):runtime=runpy.run_path(str(repo/'artifacts/phase11-limited-release-20261127/production_preflight.py'))
finally:sys.argv=old_argv
assert runtime['report']['candidate_settings_valid'] and runtime['report']['schema']['transaction_read_only']
candidate=runtime['candidate']
paths=[runtime['dotenv'],*runtime['files']]
credential_sources=[]
for path in runtime['files']:
    if not path.is_file():continue
    for raw in path.read_text().splitlines():
        line=raw.strip()
        if line.startswith(('LoadCredential=','LoadCredentialEncrypted=')):
            value=line.split('=',1)[1]
            if ':' in value:
                name,location=value.split(':',1)
                if name==candidate.entitlement_signing_key_credential:
                    assert location.startswith('/') and '%' not in location
                    credential_sources.append(Path(location))
paths += credential_sources
if candidate.entitlement_signing_key_file:paths.append(Path(candidate.entitlement_signing_key_file))
if candidate.entitlement_public_keyring_file:paths.append(Path(candidate.entitlement_public_keyring_file))
paths += list(Path('/etc/nginx/sites-enabled').glob('*'))
def metadata(path):
    if not path.exists():return {'path':str(path),'exists':False}
    s=path.stat();return {'path':str(path),'resolved':str(path.resolve()),'exists':True,'directory':path.is_dir(),'bytes':s.st_size,'uid':s.st_uid,'gid':s.st_gid,'mode':oct(s.st_mode&0o777)}
media=Path(candidate.product_image_root);media_bytes=0;media_files=0
if media.exists():
    assert media.is_dir() and not media.is_symlink()
    for index,path in enumerate(media.rglob('*')):
        assert index<100000,'Media inventory bound exceeded'
        assert not path.is_symlink(),'Linked media requires explicit review'
        if path.is_file():media_bytes+=path.stat().st_size;media_files+=1
config_bytes=sum(p.stat().st_size for p in paths if p.is_file())
disk=shutil.disk_usage('/');memory={}
for line in Path('/proc/meminfo').read_text().splitlines():
    name,value=line.split(':',1)
    if name in ['MemTotal','MemAvailable','SwapTotal']:memory[name]=int(value.strip().split()[0])*1024
# Conservative local headroom for dump/config, separate cluster and verification;
# reserve8GiB +4*live DB size +2*media, never fill live storage to run this test.
required=8*1024**3+4*size+2*media_bytes+2*config_bytes
report={'metadata_only':True,'production_changes':False,'database_bytes':size,'production_data_directory':data_directory,'disk_total_bytes':disk.total,'disk_free_bytes':disk.free,'required_free_bytes_for_bounded_test':required,'memory':memory,'capacity_allows_bounded_same_host_test':disk.free>required and memory['MemAvailable']>1536*1024**2,'configuration_files':[metadata(p) for p in dict.fromkeys(paths) if p.exists()],'configured_media':{'path':str(media),'exists':media.exists(),'files':media_files,'bytes':media_bytes},'effective_public_ring_sha256':runtime['report']['entitlement_public_ring_sha256'],'scope':'same-host only; no independent disaster recovery'}
print(json.dumps(report,indent=2))
