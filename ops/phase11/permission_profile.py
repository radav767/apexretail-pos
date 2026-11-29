"""Explicit least-privilege profile preparation on synthetic peer-auth fixtures only.

No production connection/action is supported. Mirror effective p10 privileges,
then move owned objects to postgres and retain current runtime DML/column rights.
No security-definer ownership change or privilege broadening is accepted.
"""
import json,re
from psycopg2 import sql
TABLE_DML=('SELECT','INSERT','UPDATE','DELETE')
def runtime_dml(table,stage):
    if stage=='narrow' and table['name']=='alembic_version':return {'SELECT':table['effective']['SELECT']}
    return table['effective'] if stage=='mirror' else {p:table['effective'][p] for p in TABLE_DML}
COLUMN_DML=('SELECT','INSERT','UPDATE')
class ProfileError(RuntimeError):pass

def function_signature(name):
    match=re.fullmatch(r'(?:public\.)?([a-z_][a-z0-9_]*)\(([a-z ,\[\]]*)\)',name)
    if not match:raise ProfileError('Unsupported function signature; review required')
    args=match[2]
    if args and any(t not in {'bytea','text','integer','text[]'} for t in args.split(',')):raise ProfileError('Unsupported argument type')
    return sql.SQL('public.{}({})').format(sql.Identifier(match[1]),sql.SQL(args))

def assert_fixture(connection,state):
    if state.get('synthetic_only') is not True or state['port']!=55445 or not state['root'].startswith('/tmp/apex-phase11-permissions-pg-'):
        raise ProfileError('Only owned private synthetic permission cluster allowed')
    with connection.cursor() as c:
        c.execute('SELECT current_database(),current_user,current_setting(\'port\')');database,user,port=c.fetchone()
        if database not in {'apexretail_phase7c_test_phase7e','apex_phase11_release_permission_rich'} or user!='postgres' or port!='55445':raise ProfileError('Wrong fixture database/principal')
        c.execute("SHOW data_directory")
        if c.fetchone()[0]!=state['root']+'/data':raise ProfileError('Wrong fixture cluster')

def apply_profile(connection,source,state,stage):
    assert_fixture(connection,state)
    if stage not in {'mirror','narrow'}:raise ProfileError('Unknown stage')
    if source['revision']!='p10a_platform_management' or source['role']!='apex_user' or source['memberships']:
        raise ProfileError('Unexpected source policy; explicit review required')
    if source['role_attributes']!={'name':'apex_user','superuser':False,'inherit':True,'create_role':False,'create_database':False,'login':True,'replication':False,'bypass_rls':False}:
        raise ProfileError('Unexpected source role attributes')
    if source['default_acls']:raise ProfileError('Default ACLs require explicit policy review')
    if any(f['security_definer'] and f['owner']=='apex_user' for f in source['functions']):
        raise ProfileError('Security-definer ownership change is not authorized')
    with connection.cursor() as c:
        c.execute("SELECT relname FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public' AND relkind='r'")
        if {r[0] for r in c}!={t['name'] for t in source['tables']}:raise ProfileError('Exact source schema/table set required')
        for table in source['tables']:
            if table['owner'] not in {'postgres','apex_user'}:raise ProfileError('Unknown owner')
            name=sql.Identifier(table['name'])
            c.execute(sql.SQL('ALTER TABLE public.{} OWNER TO postgres').format(name))
            c.execute(sql.SQL('REVOKE ALL PRIVILEGES ON TABLE public.{} FROM PUBLIC,apex_user').format(name))
            for col in table['columns']:
                for privilege in ('SELECT','INSERT','UPDATE','REFERENCES'):
                    c.execute(sql.SQL('REVOKE {} ({}) ON TABLE public.{} FROM PUBLIC,apex_user').format(sql.SQL(privilege),sql.Identifier(col['name']),name))
            allowed=runtime_dml(table,stage)
            for privilege,granted in allowed.items():
                if granted:c.execute(sql.SQL('GRANT {} ON TABLE public.{} TO apex_user').format(sql.SQL(privilege),name))
            for col in table['columns']:
                for privilege in (('SELECT',) if table['name']=='alembic_version' and stage=='narrow' else ('SELECT','INSERT','UPDATE','REFERENCES') if stage=='mirror' else COLUMN_DML):
                    if col['effective'][privilege] and not allowed.get(privilege,False):
                        c.execute(sql.SQL('GRANT {} ({}) ON TABLE public.{} TO apex_user').format(sql.SQL(privilege),sql.Identifier(col['name']),name))
            if stage=='mirror' and table['owner']=='apex_user':
                c.execute(sql.SQL('ALTER TABLE public.{} OWNER TO apex_user').format(name))
        for sequence in source['sequences']:
            name=sql.Identifier(sequence['name']);owner=sequence['owner'] if stage=='mirror' else 'postgres'
            if owner not in {'postgres','apex_user'}:raise ProfileError('Unknown sequence owner')
            c.execute(sql.SQL('ALTER SEQUENCE public.{} OWNER TO postgres').format(name))
            c.execute(sql.SQL('REVOKE ALL PRIVILEGES ON SEQUENCE public.{} FROM PUBLIC,apex_user').format(name))
            for privilege,granted in sequence['effective'].items():
                if granted:c.execute(sql.SQL('GRANT {} ON SEQUENCE public.{} TO apex_user').format(sql.SQL(privilege),name))
            c.execute(sql.SQL('ALTER SEQUENCE public.{} OWNER TO {}').format(name,sql.Identifier(owner)))
        for function in source['functions']:
            signature=function_signature(function['name']);owner=function['owner'] if stage=='mirror' else 'postgres'
            if owner not in {'postgres','apex_user'}:raise ProfileError('Unknown function owner')
            c.execute(sql.SQL('ALTER FUNCTION {} OWNER TO postgres').format(signature))
            c.execute(sql.SQL('REVOKE ALL PRIVILEGES ON FUNCTION {} FROM PUBLIC,apex_user').format(signature))
            if function['execute']:c.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {} TO apex_user').format(signature))
            c.execute(sql.SQL('ALTER FUNCTION {} OWNER TO {}').format(signature,sql.Identifier(owner)))
        c.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC,apex_user')
        if stage=='mirror' and source['public_schema']['create']:c.execute('GRANT CREATE ON SCHEMA public TO apex_user')
        if source['public_schema']['usage']:c.execute('GRANT USAGE ON SCHEMA public TO apex_user')
        c.execute('REVOKE CREATE ON DATABASE apexretail_phase7c_test_phase7e FROM PUBLIC,apex_user')
        if source['database_privileges']['create'] and stage=='mirror':c.execute('GRANT CREATE ON DATABASE apexretail_phase7c_test_phase7e TO apex_user')
    # Caller owns the transaction and must compare data and metadata before commit.

def compare_effective(source,actual,stage):
    if stage not in {'mirror','narrow'}:raise ProfileError('Unknown stage')
    if source['role_attributes']!=actual['role_attributes'] or source['memberships']!=actual['memberships']:raise ProfileError('Role authority changed')
    byname={t['name']:t for t in actual['tables']}
    for old in source['tables']:
        new=byname[old['name']]
        if new['owner']!=(old['owner'] if stage=='mirror' else 'postgres'):raise ProfileError('Unexpected table owner')
        if any(new['effective'][p]!=runtime_dml(old,stage).get(p,False) for p in TABLE_DML):raise ProfileError('Existing table DML changed')
        columns={c['name']:c for c in new['columns']}
        for col in old['columns']:
            if any(columns[col['name']]['effective'][p]!=(col['effective'][p] if old['name']!='alembic_version' or stage!='narrow' or p=='SELECT' else False) for p in COLUMN_DML):raise ProfileError('Existing column DML changed')
        if stage=='mirror' and new['effective']!=old['effective']:raise ProfileError('Mirror differs from source effective privileges')
        if stage=='narrow' and any(new['effective'][p] for p in ('TRUNCATE','REFERENCES','TRIGGER')):raise ProfileError('Runtime structural privilege retained')
        if old['rls']!=new['rls'] or old['force_rls']!=new['force_rls']:raise ProfileError('RLS policy state changed')
    if actual['public_schema']['create']!=(source['public_schema']['create'] if stage=='mirror' else False):raise ProfileError('Schema CREATE mismatch')
    if any(f['owner']!='postgres' or f['security_definer'] for f in actual['functions']) and stage=='narrow':raise ProfileError('Unsafe narrowed function ownership')
