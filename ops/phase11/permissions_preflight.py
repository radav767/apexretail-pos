"""Production metadata-only permission capture. Never outputs credentials/rows.

Read the established unit/cwd dotenv and live process DB override in memory;
connect with readonly transaction defaults and assert before metadata queries.
"""
import json,os,shlex,hashlib
from pathlib import Path
from datetime import datetime,timezone
from dotenv import dotenv_values
from sqlalchemy.engine import make_url
import psycopg2

def database_url():
 unit=Path('/etc/systemd/system/apexpos.service');paths=[unit,*sorted(Path(str(unit)+'.d').glob('*.conf'))]
 values={};overrides={};envfiles=[]
 for path in paths:
  section=''
  for raw in path.read_text().splitlines():
   line=raw.strip()
   if line.startswith('['):section=line
   if section!='[Service]' or '=' not in line or line.startswith('#'):continue
   key,value=line.split('=',1)
   if key=='WorkingDirectory':values[key]=value
   elif key=='EnvironmentFile':envfiles.extend(shlex.split(value)) if value else envfiles.clear()
   elif key=='Environment':
    for assignment in shlex.split(value):
     if assignment.startswith('DATABASE_URL='):overrides['DATABASE_URL']=assignment.split('=',1)[1]
 dotenv=Path(values['WorkingDirectory'])/'.env';url=dotenv_values(dotenv).get('DATABASE_URL')
 for name in envfiles:
  p=Path(name.lstrip('-'))
  if p.is_file():url=dotenv_values(p).get('DATABASE_URL',url)
 url=overrides.get('DATABASE_URL',url);matches=0
 for process in Path('/proc').iterdir():
  if not process.name.isdigit():continue
  try:
   if str((process/'cwd').resolve())!=values['WorkingDirectory']:continue
   if not any(b'uvicorn' in part for part in (process/'cmdline').read_bytes().split(b'\0')):continue
   matches+=1
   for part in (process/'environ').read_bytes().split(b'\0'):
    if part.startswith(b'DATABASE_URL='):url=part.split(b'=',1)[1].decode()
  except (OSError,UnicodeDecodeError):continue
 if matches!=1:raise RuntimeError('Exactly one established runtime identity required')
 parsed=make_url(url)
 if parsed.database!='apexretail_pos' or parsed.username!='apex_user':raise RuntimeError('Unexpected production DB binding')
 return parsed

def capture(connection,role):
 result={'captured_utc':datetime.now(timezone.utc).isoformat(),'metadata_only':True,'role':role}
 with connection.cursor() as c:
  c.execute('SHOW transaction_read_only')
  if c.fetchone()[0]!='on':raise RuntimeError('Verified read-only transaction required')
  c.execute('SELECT current_database(),current_user');database,user=c.fetchone()
  if user!=role:raise RuntimeError('Unexpected resolved database role')
  result['database']=database
  c.execute('SELECT version_num FROM alembic_version');result['revision']=c.fetchone()[0]
  c.execute('SELECT rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,rolcanlogin,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=%s',(role,));row=c.fetchone()
  result['role_attributes']=dict(zip(['name','superuser','inherit','create_role','create_database','login','replication','bypass_rls'],row))
  c.execute("SELECT parent.rolname,m.admin_option FROM pg_auth_members m JOIN pg_roles parent ON parent.oid=m.roleid JOIN pg_roles member ON member.oid=m.member WHERE member.rolname=%s ORDER BY parent.rolname",(role,));result['memberships']=[{'role':r,'admin_option':a} for r,a in c]
  c.execute("SELECT pg_get_userbyid(datdba),datacl::text,has_database_privilege(%s,oid,'CONNECT'),has_database_privilege(%s,oid,'CREATE'),has_database_privilege(%s,oid,'TEMPORARY') FROM pg_database WHERE datname=current_database()",(role,role,role));owner,acl,connect,create,temp=c.fetchone();result['database_privileges']={'owner':owner,'acl':acl,'connect':connect,'create':create,'temporary':temp}
  c.execute("SELECT pg_get_userbyid(nspowner),nspacl::text,has_schema_privilege(%s,oid,'USAGE'),has_schema_privilege(%s,oid,'CREATE') FROM pg_namespace WHERE nspname='public'",(role,role));owner,acl,usage,create=c.fetchone();result['public_schema']={'owner':owner,'acl':acl,'usage':usage,'create':create}
  c.execute("SELECT c.oid,c.relname,pg_get_userbyid(c.relowner),c.relacl::text,c.relrowsecurity,c.relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' ORDER BY c.relname");tables=c.fetchall();result['tables']=[]
  for oid,name,owner,acl,rls,force in tables:
   privileges={}
   for privilege in ['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']:
    c.execute('SELECT has_table_privilege(%s,%s,%s)',(role,oid,privilege));privileges[privilege]=c.fetchone()[0]
   c.execute('SELECT attname,attacl::text FROM pg_attribute WHERE attrelid=%s AND attnum>0 AND NOT attisdropped ORDER BY attnum',(oid,));columns=[]
   for col,colacl in c.fetchall():
    grants={}
    for privilege in ['SELECT','INSERT','UPDATE','REFERENCES']:
     c.execute('SELECT has_column_privilege(%s,%s,%s,%s)',(role,oid,col,privilege));grants[privilege]=c.fetchone()[0]
    columns.append({'name':col,'acl':colacl,'effective':grants})
   result['tables'].append({'name':name,'owner':owner,'acl':acl,'rls':rls,'force_rls':force,'effective':privileges,'columns':columns})
  c.execute("SELECT c.oid,c.relname,pg_get_userbyid(c.relowner),c.relacl::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='S' ORDER BY c.relname");sequences=c.fetchall();result['sequences']=[]
  for oid,name,owner,acl in sequences:
   grants={}
   for privilege in ['SELECT','UPDATE','USAGE']:
    c.execute('SELECT has_sequence_privilege(%s,%s,%s)',(role,oid,privilege));grants[privilege]=c.fetchone()[0]
   result['sequences'].append({'name':name,'owner':owner,'acl':acl,'effective':grants})
  c.execute("SELECT p.oid,p.oid::regprocedure::text,pg_get_userbyid(p.proowner),p.prosecdef,p.proacl::text FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f' ORDER BY p.oid::regprocedure::text");functions=c.fetchall();result['functions']=[]
  for oid,name,owner,definer,acl in functions:
   c.execute('SELECT has_function_privilege(%s,%s,\'EXECUTE\')',(role,oid));result['functions'].append({'name':name,'owner':owner,'security_definer':definer,'acl':acl,'execute':c.fetchone()[0]})
  c.execute("SELECT pg_get_userbyid(d.defaclrole),n.nspname,d.defaclobjtype,d.defaclacl::text FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace ORDER BY d.defaclrole,d.defaclnamespace,d.defaclobjtype");result['default_acls']=[{'owner':o,'schema':n,'object_type':t,'acl':a} for o,n,t,a in c]
 return result
if __name__=='__main__':
 connection=None
 try:
  url=database_url()
  connection=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or url.query.get('host','/var/run/postgresql'),port=url.port or url.query.get('port',5432),application_name='phase11_permission_metadata',connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=30000 -c lock_timeout=2000')
  connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
  report=capture(connection,url.username);connection.rollback();print(json.dumps(report,indent=2))
 except Exception as exc:print(json.dumps({'metadata_only':True,'verified':False,'error_type':type(exc).__name__,'details':'withheld; no DSN, secret or database row output'}));raise SystemExit(1)
 finally:
  if connection:connection.close()
