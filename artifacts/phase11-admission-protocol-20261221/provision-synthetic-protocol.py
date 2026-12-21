"""Fixed isolated owner fixture; never an operational activation command."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import sys
import psycopg2

assert os.geteuid() == pwd.getpwnam('postgres').pw_uid
assert len(sys.argv) == 2 and sys.argv[1] in {'legacy-fixture', 'mandatory-fixture'}
database = 'apexretail_phase7c_test_attempts_ba_20261221'
source = Path('/tmp/apex-phase11-attempts-ba-source-ir90gq9r')
publication = source/'ops/phase11/checkout_protocol_publication.py'
assert hashlib.sha256(publication.read_bytes()).hexdigest() == '1d42504ae04c8dde15894d3f6a9b32b1d6efefca11122ee8652beeffac3f0a5c'
spec = importlib.util.spec_from_file_location('synthetic_publication', publication)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
connection = psycopg2.connect(dbname=database, user='postgres',
    host='/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8', port=55450,
    connect_timeout=5, options='-c default_transaction_read_only=on -c statement_timeout=15000 -c lock_timeout=5000')
def read(sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        result = cursor.fetchall()
    connection.rollback()
    return result
assert read("SELECT current_database(),current_user,current_setting('port'),(SELECT version_num FROM alembic_version)") == [(database,'postgres','55450','p11ba_checkout_protocol')]
assert read("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'") == [(0,)]
acl_sql = "SELECT grantor,grantee,privilege_type,is_grantable FROM pg_database d CROSS JOIN LATERAL aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) a WHERE datname=current_database() ORDER BY 1,2,3,4"
original_acl = read(acl_sql)
assert any(grantee == 0 and privilege == 'CONNECT' and not grantable for _, grantee, privilege, grantable in original_acl)
rows = read('SELECT generation,record_sha256,protocol FROM pos_checkout_protocol_activations ORDER BY generation')
legacy = sys.argv[1] == 'legacy-fixture'
assert (not rows) if legacy else (len(rows) == 1 and rows[0][2] == 'legacy-reviewed-v1')
if legacy:
    try:
        read('SELECT checkout_protocol_required()')
        raise AssertionError('Missing activation must deny')
    except psycopg2.Error as error:
        assert error.pgcode == 'P0001' and 'Protected protocol activation missing' in str(error)
        connection.rollback()
value = {name:'a'*64 for name in module.COLUMNS}
value.update(generation=1 if legacy else 2, previous_sha256=None if legacy else rows[0][1],
    database_name=database, synthetic=True,
    protocol='legacy-reviewed-v1' if legacy else 'admission-required-v2',
    source_commit='96c9857d93f401130a88b8c60d9f7335e27ad531', schema_head='p11ba_checkout_protocol')
fenced = False
try:
    connection.set_session(readonly=False, isolation_level='READ COMMITTED')
    with connection.cursor() as cursor:
        cursor.execute('REVOKE CONNECT ON DATABASE apexretail_phase7c_test_attempts_ba_20261221 FROM PUBLIC')
    connection.commit()
    fenced = True
    assert read("SELECT has_database_privilege('apex_user',current_database(),'CONNECT')") == [(False,)]
    result = module.publish(connection, value)
    assert read('SELECT checkout_protocol_required()') == [(not legacy,)]
    assert read("SELECT has_table_privilege('apex_user','pos_checkout_protocol_activations','SELECT'),has_table_privilege('apex_user','pos_checkout_protocol_activations','INSERT'),has_table_privilege('apex_user','pos_checkout_protocol_activations','UPDATE'),has_table_privilege('apex_user','pos_checkout_protocol_activations','DELETE')") == [(True,False,False,False)]
    if not legacy:
        downgrade = {**value,'generation':3,'previous_sha256':result['record_sha256'],'protocol':'legacy-reviewed-v1'}
        try:
            module.publish(connection, downgrade)
            raise AssertionError('Mandatory activation must not downgrade')
        except psycopg2.Error as error:
            assert error.pgcode == 'P0001' and 'Mandatory admission cannot downgrade' in str(error)
            connection.rollback()
        assert read('SELECT count(*) FROM pos_checkout_protocol_activations') == [(2,)]
        connection.set_session(readonly=False, isolation_level='READ COMMITTED')
        with connection.cursor() as cursor:
            cursor.execute('SELECT count(*) FROM sales')
            sale_count = cursor.fetchone()[0]
            assert sale_count > 0, 'Retained fixture sale required for late-worker test'
            cursor.execute('SAVEPOINT late_worker')
            try:
                cursor.execute("INSERT INTO sales SELECT (jsonb_populate_record(NULL::sales,to_jsonb(s)||jsonb_build_object('id',gen_random_uuid(),'client_sale_id',gen_random_uuid(),'receipt_number','SYNTHETIC-NO-ADMISSION-'||gen_random_uuid()::text))).* FROM sales s WHERE original_sale_id IS NULL LIMIT 1")
                assert cursor.rowcount == 1
                cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
                raise AssertionError('Old writer without posting link must deny')
            except psycopg2.Error as error:
                assert error.pgcode == 'P0001' and 'Actual original attempt posting required' in str(error)
                cursor.execute('ROLLBACK TO SAVEPOINT late_worker')
            cursor.execute('SELECT count(*) FROM sales')
            assert cursor.fetchone()[0] == sale_count
        connection.rollback()
finally:
    connection.rollback()
    if fenced:
        connection.set_session(readonly=False, isolation_level='READ COMMITTED')
        with connection.cursor() as cursor:
            cursor.execute('GRANT CONNECT ON DATABASE apexretail_phase7c_test_attempts_ba_20261221 TO PUBLIC')
        connection.commit()
    assert read(acl_sql) == original_acl, 'Exact effective database privileges must be restored'
    connection.close()
print(json.dumps({'synthetic_only':True,'phase':sys.argv[1],**result,
    'effective_database_privileges_preserved':True,'posting_feature_qualified':False},sort_keys=True))
