"""Actual frozen AR→AS order, only lead-provisioned synthetic UTF8 documents DB."""
import json,subprocess,hashlib
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['database']=='apexretail_phase7c_test_phase7e' and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8'
assert hashlib.sha256((repo/'backend/migrations/versions/p11ar_accounting_outbox.py').read_bytes()).hexdigest()=='6b871269573cd1e7e51c77dc72a494a7ed6d4e14bca58dd8b6c2178cd39f4221'
assert not (repo/'backend/.env').exists()
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','DATABASE_URL':f"postgresql+asyncpg://postgres@/{state['database']}?host={state['root']}&port=55449",'APP_ENV':'test','JWT_SECRET':'synthetic-document-migration-import-only','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled'}
code="""import psycopg2,sys,subprocess,os,json
c=psycopg2.connect(dbname=sys.argv[1],user='postgres',host=sys.argv[2],port=55449,options='-c default_transaction_read_only=on')
with c.cursor() as q:
 q.execute('SHOW data_directory');assert q.fetchone()[0]==sys.argv[2]+'/data'
 q.execute('SHOW server_encoding');assert q.fetchone()[0]=='UTF8'
 q.execute('SELECT version_num FROM alembic_version');assert q.fetchone()[0]=='p11aq_supplier_match_source'
c.close()
r=subprocess.run([sys.executable,'-m','alembic','upgrade','p11as_document_mail'],cwd=sys.argv[3],env=os.environ);assert r.returncode==0
print(json.dumps({'synthetic_only':True,'area':'documents','start':'p11aq_supplier_match_source','head':'p11as_document_mail','frozen_AR_parent_applied_in_order':True,'application_workers_started':False,'production_changed':False}))
"""
r=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-c',code,state['database'],state['root'],str(repo/'backend')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=120)
(out/'document-mail-migration.log').write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
