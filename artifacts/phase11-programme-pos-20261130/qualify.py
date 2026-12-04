"""Lead-provisioned dedicated synthetic socket only; no shared or production schema mutation."""
import hashlib,json,subprocess,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
repo=Path(__file__).resolve().parents[2];state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());assert state['synthetic_only'] and state['area']=='pos' and state['port']==55448 and state['database']=='apexretail_phase7c_test_phase7e'
env={**state['env'],'PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests')};assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled'
url=urlsplit(env['DATABASE_URL']);query=parse_qs(url.query);assert url.scheme=='postgresql+asyncpg' and url.hostname is None and url.path=='/'+state['database'] and query['host']==[state['root']] and query['port']==['55448'] and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and env['APEX_PHASE7D_TEST_DATABASE_URL']==env['DATABASE_URL']
selection=sys.argv[1] if len(sys.argv)>1 else 'all';assert selection in ['all','count','scope']
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(repo/'backend/tests/test_phase11_pos_count_programme.py'),*(['-k','scan_ambiguity'] if selection=='count' else ['-k','scan_scope'] if selection=='scope' else [])]
r=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);Path(__file__).with_name(('tests' if selection=='all' else 'tests-'+selection)+'.log').write_text(r.stdout);print(r.stdout);raise SystemExit(r.returncode)
