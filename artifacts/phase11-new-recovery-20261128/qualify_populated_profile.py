"""New populated p10 permission mirror/narrow/upgrade and real unprivileged API flows."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
import psycopg2
from psycopg2 import sql
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'ops/phase11'))
from permission_profile import apply_profile,compare_effective
from permissions_preflight import capture as permissions
from snapshot import capture as snapshot
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['port']==55445
source=json.loads(Path('/tmp/phase11-production-permissions-20261128.json').read_text());db='apex_phase11_release_permission_rich';root=Path(state['output']);out=root/'populated';out.mkdir(mode=0o700)
py='/tmp/apex-phase11-release-qualified-311/bin/python';url=f'postgresql+asyncpg://postgres@/{db}?host={state["root"]}&port=55445'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','JWT_SECRET':'synthetic-private-permission-fixture-secret-not-production','DATABASE_URL':url}
admin=psycopg2.connect(dbname='postgres',user='postgres',host=state['root'],port=55445);admin.autocommit=True
with admin.cursor() as c:c.execute(sql.SQL('CREATE DATABASE {} OWNER postgres TEMPLATE template0').format(sql.Identifier(db)))
admin.close()
def step(name,args,cwd=repo,runenv=env):
 with (out/(name+'.log')).open('x') as log:r=subprocess.run(args,cwd=cwd,env=runenv,stdout=log,stderr=subprocess.STDOUT)
 assert r.returncode==0,name
 print(name+': passed',flush=True)
def connect(readonly=False):
 c=psycopg2.connect(dbname=db,user='postgres',host=state['root'],port=55445)
 if readonly:c.set_session(readonly=True,isolation_level='REPEATABLE READ')
 return c
def snap(columns=None):
 with connect(True) as c:return snapshot(c,columns)
def perm():
 with connect(True) as c:
  with c.cursor() as q:q.execute('SET LOCAL ROLE apex_user')
  return permissions(c,'apex_user')
step('baseline',[py,'-m','alembic','upgrade','p10a_platform_management'],repo/'backend')
step('seed',[py,str(Path(__file__).with_name('seed_permission_rich.py')),'seed'])
before=snap();counts={'initial_rows':sum(t['count'] for t in before['tables'].values()),'tables':len(before['tables'])}
for stage in ['mirror','narrow']:
 with connect() as c:apply_profile(c,source,state,stage)
 actual=perm();compare_effective(source,actual,stage);after=snap(before['columns'])
 for field in ['tables','numeric_controls','open_shifts','shift_enforcement','triggers','functions']:assert before[field]==after[field],(stage,field)
 print(stage+': populated data, function bodies and existing runtime DML preserved',flush=True)
headbefore=snap();step('head',[py,'-m','alembic','upgrade','head'],repo/'backend');headafter=snap(headbefore['columns'])
for field in ['tables','numeric_controls','ownership','open_shifts','shift_enforcement','app_role']:assert headbefore[field]==headafter[field],field
assert all(headafter['functions'][k]==v for k,v in headbefore['functions'].items())
assert all(t in headafter['triggers'] for t in headbefore['triggers'])
step('controls',[py,str(Path(__file__).with_name('seed_permission_rich.py')),'controls'])
# Copy synthetic IDs only into the isolated unprivileged home; no production settings.
appdir=Path(state['app_home'])/'permission-rich';appdir.mkdir(mode=0o700);os.chown(appdir,65534,65534);shutil.copy2(root/'rich/ids.json',appdir/'ids.json');os.chown(appdir/'ids.json',65534,65534);(appdir/'ids.json').chmod(0o600)
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');sealed=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());worker=sealed['python'];assert hashlib.sha256(Path(worker).read_bytes()).hexdigest()==sealed['python_sha256']
appenv={**env,'HOME':state['app_home'],'TMPDIR':state['app_home'],'PYTHONPATH':str(repo/'backend'),'DATABASE_URL':url.replace('://postgres@','://apex_user@')}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in appenv.items()],worker,str(Path(__file__).with_name('unprivileged_rich_flow.py'))]
step('real-app-before',[*command,'before']);step('real-app-after',[*command,'after'])
with connect(True) as c:
 with c.cursor() as q:
  q.execute('SELECT count(*),sum(total_amount)::text FROM sales');sale_count,net=q.fetchone();assert sale_count==4 and net=='35.00'
  q.execute('SELECT sum(quantity)::text FROM inventory_balances');stock=q.fetchone()[0];assert stock=='97.000'
  q.execute('SELECT session_version FROM users');assert q.fetchone()[0]==1
  q.execute("SELECT count(*) FROM pos_sessions WHERE revoked_at IS NOT NULL");assert q.fetchone()[0]==1
  q.execute("SELECT count(*) FROM print_jobs WHERE status='pending'");assert q.fetchone()[0]==1
  q.execute("SELECT count(*) FROM offline_sale_resolutions WHERE action='retain_quarantined'");assert q.fetchone()[0]==1
queue=root/'rich/retained-browser-queue.json';counts.update({'synthetic_only':True,'newer_sales':sale_count,'net_sales':net,'stock':stock,'user_epoch':1,'original_revoked_pos_session':True,'original_pending_print':True,'original_quarantine':True,'queue_sha256':hashlib.sha256(queue.read_bytes()).hexdigest(),'actual_unprivileged_api_role':'apex_user','production_changed':False});(out/'result.json').write_text(json.dumps(counts,indent=2));print(json.dumps(counts))
