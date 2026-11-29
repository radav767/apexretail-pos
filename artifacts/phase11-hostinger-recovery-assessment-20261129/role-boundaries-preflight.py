"""Read-only production role/ACL metadata. No business rows or password fields."""
import json,sys
from datetime import datetime,timezone
from pathlib import Path
import psycopg2
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ops/phase11'))
from permissions_preflight import database_url

connection=None
try:
    url=database_url()
    connection=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host or url.query.get('host','/var/run/postgresql'),port=url.port or url.query.get('port',5432),connect_timeout=5,application_name='phase11_role_boundaries_metadata',options='-c default_transaction_read_only=on -c statement_timeout=30000 -c lock_timeout=2000')
    connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
    with connection.cursor() as cursor:
        cursor.execute('SHOW transaction_read_only');assert cursor.fetchone()[0]=='on'
        cursor.execute('SELECT current_database(),current_user');assert cursor.fetchone()==('apexretail_pos','apex_user')
        cursor.execute("SELECT rolname,rolcanlogin,rolsuper,rolinherit,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls FROM pg_roles WHERE rolname !~ '^pg_' ORDER BY rolname")
        names=['name','login','superuser','inherit','create_role','create_database','replication','bypass_rls']
        roles=[dict(zip(names,row)) for row in cursor.fetchall()]
        cursor.execute('SELECT parent.rolname,member.rolname,m.admin_option FROM pg_auth_members m JOIN pg_roles parent ON parent.oid=m.roleid JOIN pg_roles member ON member.oid=m.member ORDER BY parent.rolname,member.rolname')
        memberships=[{'parent':p,'member':m,'admin_option':a} for p,m,a in cursor.fetchall()]
        cursor.execute("SELECT c.relname,pg_get_userbyid(c.relowner),c.relacl::text FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','S') ORDER BY c.relname")
        objects=[{'name':n,'owner':o,'acl':a} for n,o,a in cursor.fetchall()]
        cursor.execute("SELECT pg_get_userbyid(nspowner),nspacl::text FROM pg_namespace WHERE nspname='public'")
        owner,acl=cursor.fetchone()
        cursor.execute("SELECT p.oid::regprocedure::text,pg_get_userbyid(p.proowner),p.prosecdef,EXISTS(SELECT 1 FROM aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE') FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f' ORDER BY p.oid::regprocedure::text")
        functions=[{'name':n,'owner':o,'security_definer':d,'PUBLIC_execute':e} for n,o,d,e in cursor.fetchall()]
        for role in roles:
            cursor.execute("SELECT has_database_privilege(%s,current_database(),'CONNECT'),has_schema_privilege(%s,'public','USAGE'),has_schema_privilege(%s,'public','CREATE')",(role['name'],)*3)
            connect,usage,create=cursor.fetchone();role['database_connect']=connect;role['schema_usage']=usage;role['schema_create']=create
        result={'captured_utc':datetime.now(timezone.utc).isoformat(),'metadata_only':True,'transaction_read_only':True,'business_rows_read':False,'production_changes':False,'roles':roles,'memberships':memberships,'public_schema':{'owner':owner,'acl':acl},'objects':objects,'functions':functions,'other_non_system_roles':[r['name'] for r in roles if r['name'] not in ['postgres','apex_user']]}
        print(json.dumps(result,indent=2))
except Exception as error:
    print(json.dumps({'metadata_only':True,'verified':False,'error_type':type(error).__name__,'details':'withheld; no DSN, password or business-row output'}));raise SystemExit(1)
finally:
    if connection:connection.rollback();connection.close()
