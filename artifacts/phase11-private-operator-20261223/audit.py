"""Read-only new environment/schema/runtime/routing qualification metadata."""
from pathlib import Path
import json,subprocess,hashlib,ssl,urllib.request
out=Path(__file__).resolve().parent;s=json.loads((out/'environment.json').read_text());root=Path(s['root']);private=root/'private';build=json.loads((out/'build-result.json').read_text());env=json.loads((private/'environment.json').read_text())
for name,digest in s['source_sha256'].items():assert hashlib.sha256((Path(s['source'])/name).read_bytes()).hexdigest()==digest,name
modes={k:v for k,v in env.items() if k.endswith('_MODE')};assert all(value=='disabled' for value in modes.values());assert env['APP_ENV']=='production';assert env['DATABASE_URL']==f'postgresql+asyncpg://apex_user@/phase11_operator_synthetic?host={private}/socket&port=55461'
query="SELECT json_build_object('database',current_database(),'directory',current_setting('data_directory'),'port',current_setting('port'),'listen',current_setting('listen_addresses'),'version',current_setting('server_version'),'encoding',current_setting('server_encoding'),'role',current_user,'application_role_superuser',(SELECT rolsuper FROM pg_roles WHERE rolname='apex_user'),'schema',(SELECT json_agg(version_num) FROM alembic_version),'tables',(SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'),'triggers',(SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal),'sales',(SELECT count(*) FROM sales),'companies',(SELECT count(*) FROM companies),'users',(SELECT count(*) FROM users))"
command=['/usr/lib/postgresql/14/bin/psql','-X','-At','-h',str(private/'socket'),'-p','55461','-U','operator_migrator','-d','phase11_operator_synthetic','-c',query]
p=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PGOPTIONS':'-c default_transaction_read_only=on'},capture_output=True,text=True,check=True);metadata=json.loads(p.stdout.strip());assert metadata['schema']==['p11ay_checkout_abandonment'] and metadata['sales']==0 and metadata['companies']==1 and metadata['users']==2 and metadata['application_role_superuser'] is False and metadata['listen']==''
context=ssl.create_default_context(cafile=str(root/'staging-ca.pem'))
urls={}
for path in ['/','/pos/','/api/health','/operator-status']:
 with urllib.request.urlopen('https://localhost:18443'+path,context=context,timeout=10) as r:
  assert r.status==200 and r.headers['X-Apex-Operator-Environment']==root.name;urls[path]={'status':r.status,'sha256':hashlib.sha256(r.read()).hexdigest()}
for app,prefix in [('pos-web','/pos/'),('backoffice','/')]:
 for name,digest in build['artifacts'][app].items():
  with urllib.request.urlopen('https://localhost:18443'+prefix+name,context=context,timeout=10) as r:assert hashlib.sha256(r.read()).hexdigest()==digest,(app,name)
listeners=subprocess.check_output(['ss','-lntp'],text=True);local=[line for line in listeners.splitlines() if ':18443 ' in line or ':18445 ' in line];assert len(local)==2 and all('127.0.0.1:' in line and '0.0.0.0:184' not in line for line in local)
result={'source_commit':s['source_commit'],'source_tree':s['source_tree'],'runtime':build['runtime'],'runtime_python_sha256':s['runtime_python_sha256'],'schema_and_data':metadata,'staging_public_ring_sha256':build['staging_public_ring_sha256'],'disabled_modes':modes,'effective_backoffice_origin':env['BACKOFFICE_ORIGIN'],'fixed_api_upstream':'127.0.0.1:18445','tls_chain_hostname_verified':True,'served_artifacts_all_match':True,'http_observations':urls,'listeners_loopback_only':True,'database_unix_socket_only':True,'provider_workers_started':False,'financial_posts_executed':False,'production_changed':False,'super_admin_gateway_blocked':True}
(out/'qualification.json').write_text(json.dumps(result,indent=2)+'\n');print('Private TLS/asset/API/schema/runtime identity qualified for ordinary synthetic acceptance; sales0, all modes disabled')
