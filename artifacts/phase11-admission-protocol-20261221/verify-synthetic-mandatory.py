"""Fixed owner SQL negatives only; existing synthetic mandatory state retained."""
import hashlib, importlib.util, json, os, pwd
from pathlib import Path
import psycopg2

assert os.geteuid() == pwd.getpwnam('postgres').pw_uid
target = 'apexretail_phase7c_test_attempts_ba_20261221'
connection = psycopg2.connect(dbname=target,user='postgres',
    host='/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8',port=55450,
    options='-c default_transaction_read_only=on -c statement_timeout=15000 -c lock_timeout=5000',connect_timeout=5)
with connection.cursor() as cursor:
    cursor.execute("SELECT current_database(),current_user,current_setting('port'),(SELECT version_num FROM alembic_version),checkout_protocol_required()")
    assert cursor.fetchone() == (target,'postgres','55450','p11ba_checkout_protocol',True)
    cursor.execute('SELECT generation,record_sha256,protocol FROM pos_checkout_protocol_activations ORDER BY generation')
    rows = cursor.fetchall()
    assert len(rows) == 2 and rows[1][2] == 'admission-required-v2'
connection.rollback()
publication = Path('/tmp/apex-phase11-attempts-ba-source-ir90gq9r/ops/phase11/checkout_protocol_publication.py')
assert hashlib.sha256(publication.read_bytes()).hexdigest() == '1d42504ae04c8dde15894d3f6a9b32b1d6efefca11122ee8652beeffac3f0a5c'
spec = importlib.util.spec_from_file_location('synthetic_publication',publication)
module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
value = {name:'a'*64 for name in module.COLUMNS}
value.update(generation=3,previous_sha256=rows[1][1],database_name=target,synthetic=True,
    protocol='legacy-reviewed-v1',source_commit='96c9857d93f401130a88b8c60d9f7335e27ad531',schema_head='p11ba_checkout_protocol')
record = module.record(value)
fields = (*module.COLUMNS,'record_json','record_sha256')
checks = [
    ('downgrade', 'INSERT INTO pos_checkout_protocol_activations ('+','.join(fields)+') VALUES ('+','.join(['%s']*len(fields))+')', [record[name] for name in fields], 'Mandatory admission cannot downgrade'),
    ('update', 'UPDATE pos_checkout_protocol_activations SET protocol=protocol', None, 'Owner-only append-only protocol activation'),
    ('delete', 'DELETE FROM pos_checkout_protocol_activations', None, 'Owner-only append-only protocol activation'),
    ('late-writer', "INSERT INTO sales SELECT (jsonb_populate_record(NULL::sales,to_jsonb(s)||jsonb_build_object('id',gen_random_uuid(),'client_sale_id',gen_random_uuid(),'receipt_number','SYN-'||gen_random_uuid()::text))).* FROM sales s WHERE original_sale_id IS NULL LIMIT 1", None, 'Actual original attempt posting required'),
]
completed = []
try:
    for name,sql,args,message in checks:
        connection.set_session(readonly=False,isolation_level='READ COMMITTED')
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql,args)
                assert cursor.rowcount > 0, 'Fixture must attempt an actual row'
                cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
            raise AssertionError('Required SQL negative did not deny')
        except psycopg2.Error as error:
            assert error.pgcode == 'P0001' and message in str(error)
            completed.append(name)
        finally:
            connection.rollback()
    assert len(completed) == 4
finally:
    connection.close()
print(json.dumps({'synthetic_only':True,'checks_passed':completed,
    'new_activation_or_business_commit':False,'posting_or_release_accepted':False},sort_keys=True))
