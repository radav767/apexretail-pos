"""Read-only ordinary environment inventory; no API startup, migrations or business reads."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import json,subprocess,hashlib,ast,os,re
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
recorded=json.loads((repo/'artifacts/phase11-operator-plan-20261222/build-pair-verification.json').read_text())
result={'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'inspection':'metadata_only','frontends':recorded['build_pair'],'candidate_http_running':False,'current_candidate_access_urls':{'pos':None,'backoffice':None},'databases':[],'other_listeners':[],'services_started':False,'production_changed':False,'restricted_work_executed':False}
revisions={}
for path in (repo/'backend/migrations/versions').glob('*.py'):
 values={}
 for node in ast.parse(path.read_text()).body:
  if isinstance(node,(ast.Assign,ast.AnnAssign)):
   for target in (node.targets if isinstance(node,ast.Assign) else [node.target]):
    if isinstance(target,ast.Name) and target.id in ['revision','down_revision']:
     try:values[target.id]=ast.literal_eval(node.value)
     except (ValueError,TypeError):pass
 if values.get('revision'):revisions[values['revision']]=values.get('down_revision')
parents=set()
for parent in revisions.values():
 if isinstance(parent,str):parents.add(parent)
 elif isinstance(parent,(list,tuple)):parents.update(parent)
result['source_migration_heads']=sorted(set(revisions)-parents)
# Previously documented synthetic clusters only; never default localhost/production DB.
configs=[('/tmp/phase11-permissions-state.json',55445),('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json',55448),('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json',55449),('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json',55450)]
flags=['APP_ENV','SPLIT_CHECKOUT_MODE','QUOTATION_PRICING_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','ACCOUNTING_MODE','DISPATCH_MODE','AIRTIME_MODE']
query="SELECT json_build_object('database',current_database(),'data_directory',current_setting('data_directory'),'port',current_setting('port'),'listen_addresses',current_setting('listen_addresses'),'encoding',current_setting('server_encoding'),'server_version_num',current_setting('server_version_num'),'schema_heads',(SELECT json_agg(version_num) FROM alembic_version),'other_client_count',(SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()));"
for record,port in configs:
 row={'state_reference':record,'port':port}
 try:
  state=json.loads(Path(record).read_text());assert state['synthetic_only'] is True and state['port']==port and state['database']=='apexretail_phase7c_test_phase7e'
  root=Path(state['root']);assert str(root).startswith('/tmp/apex-phase11-') and root.is_absolute() and root.resolve()==root
  env=state.get('env',{});row['recorded_synthetic_only']=True;row['recorded_mode_flags']={name:env[name] for name in flags if name in env};row['recorded_python']=state.get('python');row['recorded_backend_path']=env.get('PYTHONPATH')
  if env.get('DATABASE_URL'):
   url=urlsplit(env['DATABASE_URL']);params=parse_qs(url.query);assert url.scheme=='postgresql+asyncpg' and url.hostname is None and params['host']==[str(root)] and params['port']==[str(port)]
  if env.get('ENTITLEMENT_PUBLIC_KEYRING_FILE'):
   public=Path(env['ENTITLEMENT_PUBLIC_KEYRING_FILE']);row['recorded_runtime_public_ring_reference']=str(public)
   if public.is_file():
    raw=public.read_bytes();row['recorded_runtime_public_ring_sha256']=hashlib.sha256(raw).hexdigest();row['recorded_runtime_public_ring_matches_frontend']=row['recorded_runtime_public_ring_sha256']==recorded['public_input_sha256']
  command=['/usr/sbin/runuser','-u','postgres','--','/usr/lib/postgresql/14/bin/psql','-X','-At','-h',str(root),'-p',str(port),'-d',state['database'],'-v','ON_ERROR_STOP=1','-c',query]
  process=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PGCONNECT_TIMEOUT':'3','PGOPTIONS':'-c default_transaction_read_only=on'},capture_output=True,text=True,timeout=15)
  row['metadata_read_exit_code']=process.returncode
  if process.returncode==0:
   metadata=json.loads(next(line.strip() for line in process.stdout.splitlines() if line.strip().startswith('{')));assert metadata['data_directory']==str(root/'data') and metadata['port']==str(port)
   row['observed']=metadata;row['matches_current_source_schema']=sorted(metadata['schema_heads'])==result['source_migration_heads']
  else:row['metadata_unavailable']=True
 except (OSError,ValueError,KeyError,AssertionError,StopIteration,subprocess.TimeoutExpired) as error:row['inspection_error']=type(error).__name__
 result['databases'].append(row)
for pid,port in [(346552,18770),(398559,18771),(2573358,8000)]:
 row={'pid':pid,'port':port,'selected_as_candidate':False}
 try:
  row['cwd']=os.readlink(f'/proc/{pid}/cwd');row['reason']='Older phase7f source' if port in [18770,18771] else 'Root checkout service behind public nginx; excluded'
  if port in [18770,18771]:
   env=dict(part.split('=',1) for part in Path(f'/proc/{pid}/environ').read_bytes().decode().split('\0') if '=' in part);row['backend_path']=env.get('PYTHONPATH')
 except OSError:row['running_at_inspection']=False
 result['other_listeners'].append(row)
# Verify existing bytes only, not software behavior or a build.
for app,item in result['frontends'].items():
 item['artifacts_still_match']=all((Path(item['dist'])/name).is_file() and hashlib.sha256((Path(item['dist'])/name).read_bytes()).hexdigest()==digest for name,digest in item['artifact_sha256'].items())
listeners=subprocess.run(['ss','-lntp'],capture_output=True,text=True,check=True)
known_ports={18139,18241,18242,5197,5198,5199,5200}
observed_ports=[]
for line in listeners.stdout.splitlines()[1:]:
 parts=line.split()
 if len(parts)>3:
  try:port=int(parts[3].rsplit(':',1)[1])
  except (ValueError,IndexError):continue
  if port in known_ports:observed_ports.append({'address':parts[3],'port':port})
result['documented_phase11_http_ports_listening']=observed_ports
result['candidate_http_running']=bool(observed_ports)
result['listener_scope']='Documented ordinary candidate/fixture ports plus separately reviewed actual host listeners. Any listener found needs independent source/config/upstream identity before it becomes an operator URL.'
result['suitable_running_integrated_environment_found']=False
result['routing_verified_safe_for_operator_use']=False
result['routing_reason']='No private candidate HTTP/reverse-proxy/browser-origin route is running. Existing public target names must not be used without isolated routing; historical Playwright interception is not a reusable operator URL.'
(out/'metadata-result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'schema_heads':result['source_migration_heads'],'databases':result['databases'],'current_candidate_access_urls':result['current_candidate_access_urls'],'suitable_running_integrated_environment_found':False},indent=2))
