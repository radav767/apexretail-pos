"""Read only proof identities for the exact failing synthetic browser fixture."""
import hashlib,json,re,subprocess
from pathlib import Path
out=Path(__file__).parent
text=(out/'chromium-failure-text.txt').read_text();matches=re.findall(r'Synthetic issued supplier · approved · ([a-f0-9]{8})',text);assert len(matches)==1
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text());assert state['synthetic_only'] and state['port']==55445 and state['database']=='apexretail_phase7c_test_phase7e'
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
code='''import json,sys,psycopg2
s=json.loads(sys.stdin.read());c=psycopg2.connect(dbname=s['database'],user='apex_user',host=s['root'],port=55445,options='-c default_transaction_read_only=on')
try:
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute("SELECT id,company_id FROM workflow_records WHERE id::text LIKE %s AND kind='po' AND payload->>'supplier_name'='Synthetic issued supplier'",(s['prefix']+'%',));rows=q.fetchall();assert len(rows)==1;po,company=rows[0]
  q.execute("SELECT kind,request_id::text,result->>'request_id',result->>'id',result->>'state' FROM workflow_commands WHERE record_id=%s AND company_id=%s ORDER BY created_at",(po,company))
  print(json.dumps({'synthetic_only':True,'verified_read_only':True,'proof_identities':[list(r) for r in q.fetchall()]}))
finally:c.rollback();c.close()
'''
r=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',python,'-c',code],input=json.dumps({**state,'prefix':matches[0]}),capture_output=True,text=True,cwd='/tmp');assert r.returncode==0,'Inspect failed; no data changes';value=json.loads(r.stdout);(out/'approval-proof-debug.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(value))
