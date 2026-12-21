"""Fixed owner-only protocol INSERT; no arbitrary SQL/config/provider access."""
import hashlib,json,re

COLUMNS=('generation','previous_sha256','database_name','synthetic','protocol','profile_sha256','activation_sha256',
    'release_marker_sha256','source_commit','schema_head','code_sha256','artifact_sha256','runtime_lock_sha256',
    'public_ring_sha256','configuration_sha256','plan_sha256','full_scope_review_sha256')

def record(value):
    if type(value) is not dict or set(value)!=set(COLUMNS):raise ValueError('Exact protocol publication fields required')
    if type(value['generation']) is not int or not 1<=value['generation']<=2147483647:raise ValueError('Invalid activation generation')
    if type(value['synthetic']) is not bool or value['protocol'] not in {'admission-required-v2','legacy-reviewed-v1'}:raise ValueError('Invalid protocol publication')
    if type(value['database_name']) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,99}',value['database_name']):raise ValueError('Invalid database target')
    if type(value['schema_head']) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,62}',value['schema_head']):raise ValueError('Invalid schema target')
    if type(value['source_commit']) is not str or not re.fullmatch('[a-f0-9]{40}',value['source_commit']):raise ValueError('Invalid source target')
    if value['previous_sha256'] is not None and (type(value['previous_sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',value['previous_sha256'])):raise ValueError('Invalid activation predecessor')
    for name in COLUMNS[5:]:
        if name in {'source_commit','schema_head'}:continue
        if type(value[name]) is not str or not re.fullmatch('[a-f0-9]{64}',value[name]):raise ValueError('Invalid publication digest')
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    return {**value,'record_json':raw,'record_sha256':hashlib.sha256(raw.encode()).hexdigest()}

def publish(connection,value):
    """Private root→postgres pipe operation AFTER root release gates pass.

    Worker independently verifies owner/schema/write fence, not root review
    contents. Explicitly synthetic fixtures can never target production.
    """
    prepared=record(value)
    connection.rollback()
    try:
        connection.set_session(readonly=False,isolation_level='READ COMMITTED')
        with connection.cursor() as c:
            c.execute('SELECT current_database(),current_user,(SELECT version_num FROM alembic_version)')
            if c.fetchone()!=(value['database_name'],'postgres',value['schema_head']):raise ValueError('Protocol owner target differs')
            c.execute("SELECT NOT has_database_privilege('apex_user',current_database(),'CONNECT'),NOT has_schema_privilege('apex_user','public','CREATE'),(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend')")
            if c.fetchone()!=(True,True,0):raise ValueError('Application write/DDL fence required')
            if not value['synthetic'] and (value['database_name']!='apexretail_pos' or value['protocol']!='admission-required-v2'):raise ValueError('Production requires mandatory protocol')
            if value['synthetic'] and value['database_name']=='apexretail_pos':raise ValueError('Synthetic publication cannot target production')
            fields=(*COLUMNS,'record_json','record_sha256')
            c.execute('INSERT INTO public.pos_checkout_protocol_activations ('+','.join(fields)+') VALUES ('+','.join(['%s']*len(fields))+')',[prepared[n] for n in fields])
        connection.commit()
        return {'protocol_published':True,'generation':value['generation'],'record_sha256':prepared['record_sha256']}
    except Exception:
        connection.rollback();raise
    finally:connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
