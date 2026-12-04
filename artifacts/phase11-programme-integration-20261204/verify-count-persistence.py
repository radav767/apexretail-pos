"""Read-only reconciliation of the exact accepted synthetic shell count outputs."""
import json,hashlib,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['port']==55445 and state['root']=='/tmp/apex-phase11-permissions-pg-4ze57fos' and state['database']=='apexretail_phase7c_test_phase7e'
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
hashes=[json.loads((out/(name+'-shell-result.json')).read_text())['count_original_pdf_sha256'] for name in ['chromium','firefox']]
code="""import psycopg2,sys,json,base64,hashlib
from decimal import Decimal
c=psycopg2.connect(dbname='apexretail_phase7c_test_phase7e',host='/tmp/apex-phase11-permissions-pg-4ze57fos',port=55445,user='postgres',options='-c default_transaction_read_only=on');c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute('SHOW data_directory');assert q.fetchone()[0]=='/tmp/apex-phase11-permissions-pg-4ze57fos/data'
  results=[]
  for sha in json.loads(sys.argv[1]):
   q.execute(\"SELECT company_id,branch_id,payload FROM workflow_records WHERE kind='document_output' AND payload->>'content_digest'=%s\",[sha]);rows=q.fetchall();assert len(rows)==1;company,branch,output=rows[0];assert hashlib.sha256(base64.b64decode(output['data_base64'])).hexdigest()==sha
   q.execute('SELECT payload FROM workflow_records WHERE id=%s AND company_id=%s',[output['document_id'],company]);document=q.fetchone()[0];assert document['source_kind']=='count_sheet'
   q.execute(\"SELECT id,state,payload FROM workflow_records WHERE id=%s AND company_id=%s AND kind='count'\",[document['source_id'],company]);count,state,payload=q.fetchone();assert state=='approved' and len(payload['rows'])==1;r=payload['rows'][0];assert Decimal(r['baseline'])==100 and Decimal(r['measured'])==99
   q.execute('SELECT quantity FROM inventory_balances WHERE company_id=%s AND branch_id=%s AND product_id=%s',[company,branch,r['product_id']]);assert q.fetchone()[0]==99
   q.execute('SELECT count(*) FROM inventory_movements WHERE company_id=%s AND reference=%s',[company,'COUNT-'+str(count)]);assert q.fetchone()[0]==1
   q.execute(\"SELECT count(*) FROM workflow_commands WHERE company_id=%s AND record_id=%s AND kind='count_approve'\",[company,count]);assert q.fetchone()[0]==1
   results.append({'saved_pdf_sha256':sha,'baseline':'100','physical':'99','final_branch_stock':'99','owned_variance_movements':1,'approval_proofs':1})
 print(json.dumps({'synthetic_only':True,'transaction_read_only_verified':True,'accepted_shell_outputs':results,'production_inspected_or_changed':False}))
finally:c.rollback();c.close()
"""
r=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',python,'-c',code,json.dumps(hashes)],cwd='/tmp',capture_output=True,text=True);(out/'count-persistence.log').write_text(r.stdout+r.stderr);assert r.returncode==0,'Inspect isolated reconciliation log';data=json.loads(r.stdout);(out/'count-persistence-result.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data))
