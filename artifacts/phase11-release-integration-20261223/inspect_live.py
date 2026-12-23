"""Read-only metadata/source identity. No business rows, secret output or changes."""
from pathlib import Path
import subprocess,json,hashlib,importlib.util
from datetime import datetime,timezone
repo=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('preflight',repo/'ops/phase11/permissions_preflight.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
url=m.database_url()
c=m.psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or url.query.get('host','/var/run/postgresql'),port=url.port or url.query.get('port',5432),application_name='phase11_release_identity_readonly',connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=1000')
try:
 c.set_session(readonly=True,isolation_level='REPEATABLE READ')
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute("SELECT current_database(),current_user,current_setting('server_version'),current_setting('server_version_num')");db,user,version,number=q.fetchone();assert db=='apexretail_pos' and user=='apex_user'
  q.execute('SELECT version_num FROM alembic_version');revision=q.fetchall()
  q.execute("SELECT pg_get_userbyid(c.relowner),count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' GROUP BY c.relowner ORDER BY 1");owners=dict(q.fetchall())
  q.execute("SELECT rolsuper,rolcreaterole,rolcreatedb,rolbypassrls FROM pg_roles WHERE rolname=current_user");role=dict(zip(['superuser','create_role','create_database','bypass_rls'],q.fetchone()))
  q.execute("SELECT has_schema_privilege(current_user,'public','CREATE')");create=q.fetchone()[0]
 c.rollback()
finally:c.close()
props=subprocess.check_output(['systemctl','show','apexpos.service','--property=MainPID,User,WorkingDirectory,FragmentPath'],text=True)
unit=dict(line.split('=',1) for line in props.splitlines() if '=' in line);pid=int(unit['MainPID']);assert pid>0
proc=Path('/proc')/str(pid);exe=(proc/'exe').resolve();cwd=(proc/'cwd').resolve();assert cwd==Path('/root/apexretail-pos/backend')
args=[v.decode() for v in (proc/'cmdline').read_bytes().split(b'\0') if v];app_dir=Path(args[args.index('--app-dir')+1]);assert str(app_dir).startswith('/opt/apexpos-migration-runners/') and app_dir.is_dir()
active_source={str(p.relative_to(app_dir)):sha(p) for folder in ['app','migrations'] for p in (app_dir/folder).rglob('*.py') if '__pycache__' not in p.parts}
assert active_source
config_paths=[Path('/etc/systemd/system/apexpos.service'),*sorted(Path('/etc/systemd/system/apexpos.service.d').glob('*.conf')),cwd/'.env']
config_hashes={str(p):sha(p) for p in config_paths if p.is_file()}
flags={}
for part in (proc/'environ').read_bytes().split(b'\0'):
 if b'=' not in part:continue
 key,value=part.split(b'=',1);name=key.decode(errors='replace')
 if name=='APP_ENV' or name.endswith('_MODE'):flags[name]=value.decode(errors='replace')
root=Path('/root/apexretail-pos');commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip();status=subprocess.check_output(['git','status','--short'],cwd=root,text=True)
changed=subprocess.check_output(['git','diff','--name-only','-z','HEAD'],cwd=root).decode().split('\0');hashes={p:sha(root/p) for p in changed if p and (root/p).is_file()}
info={'captured_utc':datetime.now(timezone.utc).isoformat(),'verified_read_only':True,'business_rows_read':False,'production_changed':False,'database':db,'role':user,'postgres':version,'server_version_num':number,'schema_heads':[r[0] for r in revision],'table_owner_counts':owners,'application_role':role,'application_can_create_public_schema_objects':create,'service':unit,'live_interpreter_path':str(exe),'live_interpreter_sha256':sha(exe),'python_version':subprocess.check_output([str(exe),'--version'],text=True).strip(),'live_cwd':str(cwd),'effective_app_dir':str(app_dir),'invoked_interpreter':args[0],'active_source_sha256':active_source,'configuration_file_sha256':config_hashes,'explicit_process_mode_overrides':flags,'root_checkout_commit':commit,'root_checkout_dirty':bool(status),'tracked_modification_sha256':hashes,'loaded_python_module_bytes_identity':'active --app-dir source fingerprinted; Python loaded bytes not attested by root Git HEAD; dirty root is not the app-dir','nginx_config_sha256':sha(Path('/etc/nginx/sites-enabled/apexretail.conf'))}
(out/'live-identity.json').write_text(json.dumps(info,indent=2)+'\n');(out/'root-status.txt').write_text(status)
print(json.dumps({k:info[k] for k in ['captured_utc','verified_read_only','schema_heads','postgres','python_version','root_checkout_commit','root_checkout_dirty','production_changed']}))
