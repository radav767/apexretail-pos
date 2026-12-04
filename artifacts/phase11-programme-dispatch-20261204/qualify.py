"""Only the assigned synthetic UTF8 cluster, no migrations/providers/production."""
import json,subprocess,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
repo=Path(__file__).resolve().parents[2];state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());root=Path(state['root'])
assert state['synthetic_only'] and state['area']=='pos' and state['port']==55448 and state['database']=='apexretail_phase7c_test_phase7e' and str(root)=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and state['encoding']=='UTF8'
env={**state['env'],'PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests')};assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled'
url=urlsplit(env['DATABASE_URL']);query=parse_qs(url.query);assert url.scheme=='postgresql+asyncpg' and url.hostname is None and url.path=='/'+state['database'] and query['host']==[str(root)] and query['port']==['55448'] and env['APEX_PHASE7D_TEST_DATABASE_URL']==env['DATABASE_URL']
action=sys.argv[1] if len(sys.argv)>1 else 'tests';assert action in {'start','stop','tests','proof'}
if action in {'start','stop'}:
    cmd=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/lib/postgresql/14/bin/pg_ctl','-D',str(root/'data')]
    cmd+=['-l',str(root/'server.log'),'-o',f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group=65534 -c shared_buffers=32MB -c max_connections=24 -k {root} -p 55448','-w','start'] if action=='start' else ['-m','fast','-w','stop']
else:cmd=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(repo/'backend/tests/test_phase11_dispatch_persistence.py'),*(['-k','actual_sale_exact or actual_transfer_pair'] if action=='proof' else [])]
r=subprocess.run(cmd,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);Path(__file__).with_name(action+'.log').write_text(r.stdout);print(r.stdout);raise SystemExit(r.returncode)
