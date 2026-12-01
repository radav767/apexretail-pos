"""Only area4's new fixtures with the lead-provisioned synthetic configuration."""
import json,subprocess,sys
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json').read_text());assert state['synthetic_only'] and state['area']=='integrations' and state['port']==55450 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8'
env={**state['env'],'PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'ACCOUNTING_PREPARATION_MODE':'disabled'}
url=urlsplit(env['DATABASE_URL']);query=parse_qs(url.query);assert url.scheme=='postgresql+asyncpg' and url.netloc=='apex_user@' and url.path=='/'+state['database'] and query=={'host':[state['root']],'port':['55450']} and env['APEX_PHASE7D_TEST_DATABASE_URL']==env['DATABASE_URL']
assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled'
selected=['test_phase11_accounting_foundation.py']
r=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',*[str(repo/'backend/tests'/name) for name in selected],*(['-k','disabled_mode or legacy_unknown'] if '--new-boundaries-only' in sys.argv else [])],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=120)
(out/('accounting-new-boundary-tests.log' if '--new-boundaries-only' in sys.argv else 'accounting-and-xlsx-tests.log')).write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
