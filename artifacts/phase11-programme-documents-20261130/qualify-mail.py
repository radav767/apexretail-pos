"""Only new original-document SMTP API/worker fixtures; no real send/provider."""
from pathlib import Path
import json,subprocess,sys
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8' and state['database']=='apexretail_phase7c_test_phase7e'
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled';env['PYTHONPATH']=str(repo/'backend')+':'+str(repo/'backend/tests');env['APEX_PHASE7C_TEST_DATABASE_URL']=env['DATABASE_URL'];env['PYTHONDONTWRITEBYTECODE']='1'
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(repo/'backend/tests/test_phase11_document_mail.py')]
privacy=len(sys.argv)>1 and sys.argv[1]=='--privacy-only';assert not sys.argv[1:] or sys.argv[1:]==['--privacy-only']
if privacy:command+=['-k','private_command_capability_and_history']
r=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},cwd='/tmp',capture_output=True,text=True);(out/('mail-privacy-tests.log' if privacy else 'mail-tests.log')).write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
