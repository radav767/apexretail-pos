"""Read-only owner-peer discovery; an explicitly allowed lab mapping is not production proof."""
import hashlib,json,os,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['peer_map_enforces_principal'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e' and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
assert os.geteuid()==0
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
code='''import json,os,psycopg2,sys
assert os.geteuid()==0
state=json.loads(sys.stdin.read())
try:
 c=psycopg2.connect(dbname=state['database'],user='postgres',host=state['root'],port=55445,application_name='phase11_owner_peer_reproduction',connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=5000')
except psycopg2.OperationalError as exc:
 denied='peer authentication failed' in str(exc).lower()
 print(json.dumps({'synthetic_only':True,'root_to_postgres_peer_denied':denied,'credentials_or_hba_changed':False,'production_contacted':False}))
 raise SystemExit(0 if denied else 2)
else:
 with c.cursor() as cursor:
  cursor.execute("SELECT current_user,current_setting('transaction_read_only')");identity,readonly=cursor.fetchone()
 assert identity=='postgres' and readonly=='on'
 c.rollback();c.close()
 print(json.dumps({'synthetic_only':True,'root_to_postgres_peer_denied':False,'root_to_postgres_peer_explicit_mapping_allows':True,'verified_read_only':True,'credentials_or_hba_changed':False,'production_contacted':False}))
'''
r=subprocess.run(['/usr/bin/env','-i','PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',python,'-c',code],input=json.dumps(state),text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/tmp')
if r.returncode:
 print(json.dumps({'reproduction_returncode':r.returncode,'valid_sanitized_result':r.stdout.startswith('{'),'interpreter_import_failure':'ModuleNotFoundError' in r.stderr,'stderr_sha256':hashlib.sha256(r.stderr.encode()).hexdigest()}))
assert r.returncode==0,'Reproduction differs; no credentials or database changes performed'
value=json.loads(r.stdout);Path(__file__).with_name('reproduction.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(value))
