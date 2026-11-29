"""Mirror actual production metadata, then narrow only the private synthetic DB."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
import psycopg2
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'ops/phase11'))
from permissions_preflight import capture as permissions
from permission_profile import apply_profile,compare_effective
from snapshot import capture as snapshot
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());source=json.loads(Path('/tmp/phase11-production-permissions-20261128.json').read_text());out=Path(state['output']);assert state['synthetic_only'] and state['port']==55445
py='/tmp/apex-phase11-release-qualified-311/bin/python';url=f'postgresql+asyncpg://postgres@/{state["database"]}?host={state["root"]}&port=55445'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','JWT_SECRET':'synthetic-private-permission-fixture-secret-not-production','DATABASE_URL':url}
if '--probe-only' not in sys.argv:
 with (out/'baseline.log').open('x') as log:r=subprocess.run([py,'-m','alembic','upgrade','p10a_platform_management'],cwd=repo/'backend',env=env,stdout=log,stderr=subprocess.STDOUT)
 assert r.returncode==0,'Private baseline migration failed'
 def connect():return psycopg2.connect(dbname=state['database'],user='postgres',host=state['root'],port=55445)
 def read_permissions():
  with connect() as c:
   c.set_session(readonly=True,isolation_level='REPEATABLE READ')
   with c.cursor() as q:q.execute('SET LOCAL ROLE apex_user')
   return permissions(c,'apex_user')
 for stage in ['mirror','narrow']:
  with connect() as c:
   apply_profile(c,source,state,stage)
  actual=read_permissions();compare_effective(source,actual,stage)
  (out/(stage+'-permissions.json')).write_text(json.dumps(actual,indent=2))
  print(stage+': source-effective DML/column authority verified',flush=True)
 with connect() as c:
  c.set_session(readonly=True,isolation_level='REPEATABLE READ');before=snapshot(c)
 # Candidate ordered additive migrations as database owner, never app role.
 with (out/'head-migrations.log').open('x') as log:r=subprocess.run([py,'-m','alembic','upgrade','head'],cwd=repo/'backend',env=env,stdout=log,stderr=subprocess.STDOUT)
 assert r.returncode==0,'Private head migration failed'
 with connect() as c:
  c.set_session(readonly=True,isolation_level='REPEATABLE READ');after=snapshot(c,before['columns'])
 for field in ['tables','numeric_controls','ownership','triggers','functions','open_shifts','shift_enforcement','app_role']:
  if field in ['functions','triggers']:
   assert all(x in after[field] for x in before[field]),field
   if field=='functions':assert all(after[field][n]==h for n,h in before[field].items()),field
  else:assert before[field]==after[field],field
# Denials run under the actual unprivileged OS identity + peer app role.
probe=Path(state['app_home'])/'probe.py';probe.write_text('''import psycopg2,json,os
c=psycopg2.connect(dbname="apexretail_phase7c_test_phase7e",user="apex_user",host=os.environ["SYNTHETIC_SOCKET"],port=55445)
checks=[]
for query in ["CREATE TABLE public.forbidden_ddl(id int)","ALTER TABLE public.sales ADD COLUMN forbidden_column int","ALTER FUNCTION reject_expense_mutation() RENAME TO forbidden_function","UPDATE alembic_version SET version_num=version_num","TRUNCATE sales","SET ROLE postgres"]:
 try:
  with c.cursor() as q:q.execute(query)
 except psycopg2.errors.InsufficientPrivilege:checks.append(True)
 else:raise AssertionError("Structural/admin authority unexpectedly accepted")
 finally:c.rollback()
with c.cursor() as q:q.execute("SELECT current_user");assert q.fetchone()[0]=="apex_user"
c.close()
try:psycopg2.connect(dbname="apexretail_phase7c_test_phase7e",user="postgres",host=os.environ["SYNTHETIC_SOCKET"],port=55445,connect_timeout=3)
except psycopg2.OperationalError:owner_denied=True
else:raise AssertionError("Unprivileged OS user reached owner connection")
print(json.dumps({"uid":os.getuid(),"role":"apex_user","denied_structural_and_admin_actions":len(checks),"owner_connection_denied":owner_denied}))
''');os.chown(probe,65534,65534);probe.chmod(0o600)
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');sealed=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());worker_python=sealed['python'];assert worker_python.startswith('/tmp/apex-phase11-guard-payload-') and hashlib.sha256(Path(worker_python).read_bytes()).hexdigest()==sealed['python_sha256']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i','PATH=/usr/local/bin:/usr/bin:/bin','HOME='+state['app_home'],'PYTHONDONTWRITEBYTECODE=1','SYNTHETIC_SOCKET='+state['root'],worker_python,str(probe)]
with (out/('unprivileged-denials-final.log' if '--probe-only' in sys.argv else 'unprivileged-denials.log')).open('x') as log:r=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
assert r.returncode==0,'Unprivileged structural denial probe failed'
print('Head data/security preservation and actual unprivileged principal denials passed')
