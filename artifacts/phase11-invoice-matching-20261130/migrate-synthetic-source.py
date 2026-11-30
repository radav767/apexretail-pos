"""Forward migration of the explicitly identified synthetic cluster only; no application workers."""
import hashlib,json,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e' and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
assert not (repo/'backend/.env').exists()
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','DATABASE_URL':f"postgresql+asyncpg://postgres@/{state['database']}?host={state['root']}&port=55445",'APP_ENV':'test','JWT_SECRET':'synthetic-migration-import-only','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled'}
code="""import psycopg2,sys,subprocess,os,json
c=psycopg2.connect(dbname=sys.argv[1],user='postgres',host=sys.argv[2],port=55445,options='-c default_transaction_read_only=on')
with c.cursor() as q:
 q.execute('SHOW data_directory');assert q.fetchone()[0]==sys.argv[2]+'/data'
 q.execute('SELECT version_num FROM alembic_version');assert q.fetchone()[0]=='p11ap_partial_supplier_invoices'
c.close()
r=subprocess.run([sys.executable,'-m','alembic','upgrade','p11aq_supplier_match_source'],cwd=sys.argv[3],env=os.environ);assert r.returncode==0
print(json.dumps({'synthetic_only':True,'start':'p11ap_partial_supplier_invoices','head':'p11aq_supplier_match_source','application_workers_started':False}))
"""
command=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],python,'-c',code,state['database'],state['root'],str(repo/'backend')]
r=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=120)
(out/'synthetic-source-migration.log').write_text(r.stdout);print(r.stdout);raise SystemExit(r.returncode)
