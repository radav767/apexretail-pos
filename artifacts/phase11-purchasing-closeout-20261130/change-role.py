"""Launch guarded fixture with explicit synthetic-only, unprivileged settings."""
import json,subprocess,sys
from pathlib import Path
state=json.loads(Path('/tmp/phase11-purchase-review-ui-state.json').read_text());env=state['env'];assert env['APP_ENV']=='test' and env['PURCHASE_TERMS_MODE']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled' and env['DATABASE_URL']=='postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host=/tmp/apex-phase11-permissions-pg-4ze57fos&port=55445'
r=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],str(Path(__file__).with_name('role-fixture.py')),*sys.argv[1:]],env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);assert r.returncode==0,'Synthetic role fixture failed';print(r.stdout.strip())
