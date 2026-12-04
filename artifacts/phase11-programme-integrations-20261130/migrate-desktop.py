"""Only the lead-provisioned synthetic integrations destination, never production."""
import json,subprocess,hashlib
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='integrations' and state['port']==55450 and state['database']=='apexretail_phase7c_test_phase7e' and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8'
assert not (repo/'backend/.env').exists()
assert hashlib.sha256((repo/'backend/migrations/versions/p11as_document_mail.py').read_bytes()).hexdigest()=='04bb1225273318273843efc01eaa4f18299a8b745f6aa20047fad4bd586eef54'
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','DATABASE_URL':f"postgresql+asyncpg://postgres@/{state['database']}?host={state['root']}&port=55450",'APP_ENV':'test','JWT_SECRET':'synthetic-migration-import-only','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled'}
code="""import psycopg2,sys,subprocess,os,json
c=psycopg2.connect(dbname=sys.argv[1],user='postgres',host=sys.argv[2],port=55450,options='-c default_transaction_read_only=on')
with c.cursor() as q:
 q.execute('SHOW data_directory');assert q.fetchone()[0]==sys.argv[2]+'/data'
 q.execute('SHOW server_encoding');assert q.fetchone()[0]=='UTF8'
 q.execute('SELECT version_num FROM alembic_version');assert q.fetchone()[0]=='p11ar_accounting_outbox'
c.close()
r=subprocess.run([sys.executable,'-m','alembic','upgrade','p11as_document_mail'],cwd=sys.argv[3],env=os.environ);assert r.returncode==0
r=subprocess.run([sys.executable,'-m','alembic','upgrade','p11at_print_bridge_grants'],cwd=sys.argv[3],env=os.environ);assert r.returncode==0
print(json.dumps({'synthetic_only':True,'area':'integrations','start':'p11ar_accounting_outbox','prerequisite':'p11as_document_mail','head':'p11at_print_bridge_grants','application_workers_started':False,'production_changed':False}))
"""
r=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-c',code,state['database'],state['root'],str(repo/'backend')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=120)
(out/'desktop-migration.log').write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
