"""Metadata-only read-only qualification. No business rows, settings secrets or writes."""
import hashlib,json,subprocess
from pathlib import Path
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
code='''import json,os,pwd,psycopg2,shlex
from pathlib import Path
assert pwd.getpwuid(os.geteuid()).pw_name=='postgres'
c=psycopg2.connect(dbname='apexretail_pos',user='postgres',host='/var/run/postgresql',port=5432,application_name='phase11_readonly_owner_metadata',connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=1000')
try:
 c.set_session(readonly=True,isolation_level='REPEATABLE READ')
 with c.cursor() as q:
  q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
  q.execute('SELECT current_database(),current_user');assert q.fetchone()==('apexretail_pos','postgres')
  q.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()");dbowner=q.fetchone()[0]
  q.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='public'");schemaowner=q.fetchone()[0]
  q.execute("SELECT type,database,user_name,auth_method,options,error FROM pg_hba_file_rules WHERE type='local' ORDER BY line_number");rules=q.fetchall()
  owner_rules=[]
  for kind,databases,users,method,options,error in rules:
   if any(x in ('all','apexretail_pos') for x in databases) and any(x in ('all','postgres') for x in users):
    maps=[x[4:] for x in (options or []) if x.startswith('map=')]
    owner_rules.append({'method':method,'has_explicit_user_map':bool(maps),'parse_error':error is not None})
  q.execute('SHOW ident_file');ident=Path(q.fetchone()[0]);triples=[];ambiguous=False
  for line in ident.read_text().splitlines():
   try:parts=shlex.split(line,comments=True)
   except ValueError:ambiguous=True;continue
   if not parts:continue
   if len(parts)!=3:ambiguous=True;continue
   if any(v.startswith('/') for v in parts[1:]):ambiguous=True
   triples.append(parts)
  rootmap=any(system=='root' and database=='postgres' for _,system,database in triples)
  q.execute('SELECT version_num FROM alembic_version');revision=q.fetchone()[0]
  result={'metadata_only':True,'verified_read_only_transaction':True,'database_owner_is_postgres':dbowner=='postgres','schema_owner_is_postgres':schemaowner=='postgres','owner_local_rules':owner_rules,'explicit_root_to_postgres_ident_mapping_present':rootmap,'ident_regex_or_parse_requires_review':ambiguous,'schema_revision':revision,'business_rows_read':False,'credentials_or_authentication_changed':False,'production_deployment_performed':False}
  print(json.dumps(result))
finally:c.rollback();c.close()
'''
r=subprocess.run(['/usr/sbin/runuser','-u','postgres','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',python,'-c',code],cwd='/tmp',text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
assert r.returncode==0,'Metadata qualification did not pass; no production changes performed'
value=json.loads(r.stdout);Path(__file__).with_name('production-metadata.json').write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(value))
