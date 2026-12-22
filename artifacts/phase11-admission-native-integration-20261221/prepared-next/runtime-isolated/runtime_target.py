"""Protected-environment target validation, independent of APP_ENV/mode flags."""
from pathlib import PurePosixPath
import re
from release_intent import canonical
PRODUCTION='production'
ISOLATED='isolated-production-qualification'
ENVIRONMENTS=frozenset({PRODUCTION,ISOLATED})
def isolated_environment(value):
    if type(value) is not str or value not in ENVIRONMENTS:raise ValueError('Protected environment required')
    return value==ISOLATED

def validate_target(observed,connection,environment,schema_head,actual_host):
    isolated=isolated_environment(environment)
    if type(connection) is not dict or set(connection)!={'database','port','socket_directory'}:raise ValueError('Exact protected connection required')
    database=connection['database'];port=connection['port'];socket=connection['socket_directory']
    if type(database) is not str or type(port) is not str or type(socket) is not str:raise ValueError('Typed target required')
    if (observed.get('database_name'),observed.get('port'),observed.get('schema_head'),observed.get('socket_directory'),observed.get('client_address'))!=(database,port,schema_head,socket,None) or actual_host!=socket:raise ValueError('Actual Unix connection differs')
    if isolated:
        if not re.fullmatch(r'(?:apexretail_phase7c_test_|apex_phase11_release_)[a-z0-9_]+',database) or not re.fullmatch(r'554[4-9][0-9]',port):raise ValueError('Reserved synthetic target required')
        path=PurePosixPath(socket)
        if not socket.startswith('/tmp/apex') or not path.is_absolute() or any(p in {'.','..',''} for p in socket.split('/')[1:]) or socket in {'/var/run/postgresql','/run/postgresql'}:raise ValueError('Private synthetic Unix socket required')
    elif (database,port,socket)!=('apexretail_pos','5432','/var/run/postgresql'):raise ValueError('Production target differs')
    return canonical({'database':database,'port':port,'schema_head':schema_head,'socket_directory':socket,'environment_class':environment})

def verify_activation_environment(row,environment,database):
    if row is None or row.get('synthetic') is not isolated_environment(environment) or row.get('database_name')!=database:raise ValueError('Sticky activation environment differs')
