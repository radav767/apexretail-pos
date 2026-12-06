"""PostgreSQL OS-owner worker. Private pipe protocol; fixed read-only operations only."""
import json
import os
import pwd
import re
import sys

import psycopg2
from snapshot import capture

MAX_REQUEST = 8 * 1024 * 1024
MAX_RESPONSE = 128 * 1024 * 1024


class OwnerError(ValueError):
    pass


def connection_scope(value):
    if set(value) != {'scope', 'database', 'socket', 'port'}:
        raise OwnerError('Unexpected owner connection fields')
    if value['scope'] == 'production':
        valid = value['database'] == 'apexretail_pos' and value['socket'] == '/var/run/postgresql' and value['port'] == 5432
    else:
        valid = (value['scope'] == 'rehearsal'
                 and re.fullmatch(r'apex_phase11_release_[a-z0-9_]+', value['database'])
                 and re.fullmatch(r'/tmp/apex-phase11-release-pg-[a-zA-Z0-9_-]+', value['socket'])
                 and value['port'] == 55443)
    if not valid:
        raise OwnerError('Owner connection scope mismatch')
    return {key: value[key] for key in ('database', 'socket', 'port')}


def initialize(value):
    target = connection_scope(value)
    connection = psycopg2.connect(
        dbname=target['database'], user='postgres', host=target['socket'], port=target['port'],
        application_name='phase11_protected_postgres_owner', connect_timeout=5,
        options='-c default_transaction_read_only=on -c statement_timeout=180000 -c lock_timeout=5000 -c timezone=UTC',
    )
    try:
        connection.set_session(readonly=True, isolation_level='REPEATABLE READ')
        with connection.cursor() as cursor:
            cursor.execute('SHOW transaction_read_only')
            if cursor.fetchone()[0] != 'on':
                raise OwnerError('Read-only owner transaction required')
            cursor.execute('SELECT current_database(),current_user')
            if cursor.fetchone() != (target['database'], 'postgres'):
                raise OwnerError('Owner database identity mismatch')
            cursor.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()")
            if cursor.fetchone()[0] != 'postgres':
                raise OwnerError('Unexpected database owner')
            cursor.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='public'")
            if cursor.fetchone()[0] != 'postgres':
                raise OwnerError('Unexpected schema owner')
            cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")
            if cursor.fetchone()[0] != 0:
                raise OwnerError('Other database connections present')
            cursor.execute('SELECT pg_try_advisory_lock(1100110011)')
            if not cursor.fetchone()[0]:
                raise OwnerError('Another migration owns database lock')
        return connection
    except Exception:
        connection.rollback()
        connection.close()
        raise


def reply(value):
    data = json.dumps(value, separators=(',', ':')).encode() + b'\n'
    if len(data) > MAX_RESPONSE:
        raise OwnerError('Owner response resource bound exceeded')
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def main():
    if pwd.getpwuid(os.geteuid()).pw_name != 'postgres':
        raise OwnerError('PostgreSQL OS identity required')
    connection = None
    try:
        while True:
            raw = sys.stdin.buffer.readline(MAX_REQUEST + 1)
            if not raw:
                return 0
            if len(raw) > MAX_REQUEST or not raw.endswith(b'\n'):
                raise OwnerError('Owner request resource bound exceeded')
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise OwnerError('Owner request object required')
            if connection is None:
                if set(value) != {'operation', 'connection'} or value['operation'] != 'start':
                    raise OwnerError('Owner start required')
                connection = initialize(value['connection'])
                snapshot = capture(connection)
            elif value.get('operation') == 'capture' and set(value) == {'operation', 'columns'}:
                columns = value['columns']
                if not isinstance(columns, dict) or not all(isinstance(table, str) and isinstance(names, list) and all(isinstance(name, str) for name in names) for table, names in columns.items()):
                    raise OwnerError('Original column scope required')
                snapshot = capture(connection, columns)
            elif value == {'operation': 'close'}:
                reply({'closed': True})
                return 0
            else:
                raise OwnerError('Unsupported owner operation')
            connection.rollback()  # Session advisory lock remains held.
            reply({'snapshot': snapshot})
    finally:
        if connection is not None:
            connection.rollback()
            connection.close()


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Never include database row values, credentials or raw SQL exceptions.
        reply({'error': str(exc) if isinstance(exc, OwnerError) else type(exc).__name__})
        raise SystemExit(1)
