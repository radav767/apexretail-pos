"""Authorized READ ONLY device/open-shift inventory; private IDs, public totals."""
import hashlib,json,os,sys
from datetime import datetime,timezone
from pathlib import Path
import psycopg2
from psycopg2 import sql
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'ops/phase11'))
from permissions_preflight import database_url
assert os.geteuid()==0;os.umask(0o077)
state=json.loads(Path('/tmp/phase11-one-vps-backup-state.json').read_text());root=Path(state['protected_backup_path'])
assert root.parent==Path('/var/backups') and root.stat().st_mode&0o777==0o700
url=database_url();c=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or '/var/run/postgresql',port=url.port or 5432,connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=10000 -c lock_timeout=2000')
try:
 c.set_session(readonly=True,isolation_level='REPEATABLE READ')
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  collected={}
  for table,allowed in [('devices',['id','company_id','shop_id','branch_id','active','deleted','status','claimed_at','last_seen_at','deactivated_at','removed_at','assignment_revision']),('cashier_shifts',['id','company_id','shop_id','branch_id','device_id','employee_id','status','opened_at','closed_at'])]:
   q.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s",(table,));available={r[0] for r in q};fields=[n for n in allowed if n in available]
   query=sql.SQL('SELECT {} FROM public.{}').format(sql.SQL(',').join(map(sql.Identifier,fields)),sql.Identifier(table))
   if table=='cashier_shifts':query+=sql.SQL(" WHERE status='open'")
   q.execute(query);collected[table]=[dict(zip(fields,row)) for row in q.fetchall()]
  private={'captured_utc':datetime.now(timezone.utc).isoformat(),'transaction_read_only':True,**collected,'device_local_pending_counts':'unknown until observed on each device','sales_paused':False,'maintenance_clearance':False}
  path=root/'live-operations-inventory.json'
  with path.open('x') as f:json.dump(private,f,default=str,indent=2)
  active=[d for d in collected['devices'] if d.get('active') and not d.get('deleted')]
  summary={'captured_utc':private['captured_utc'],'transaction_read_only':True,'private_inventory_path':str(path),'private_inventory_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'device_rows':len(collected['devices']),'active_non_deleted_devices':len(active),'open_shifts':len(collected['cashier_shifts']),'pending_offline_transaction_counts':None,'device_local_inventory_complete':False,'sales_paused':False,'maintenance_clearance':False,'production_changes':False}
  Path(__file__).with_name('live-operations-summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
finally:c.rollback();c.close()
