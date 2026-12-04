"""Inspect only the guarded synthetic first-party persisted fixtures, no rerun or mutations."""
import json,subprocess
from pathlib import Path
state=json.loads(Path('/tmp/phase11-purchase-review-ui-state.json').read_text());env=state['env'];assert env['APP_ENV']=='test' and env['DATABASE_URL']=='postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host=/tmp/apex-phase11-permissions-pg-4ze57fos&port=55445'
r=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],str(Path(__file__).with_name('persisted-audit.py'))],env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
Path(__file__).with_name('persisted-audit.log').write_text(r.stderr);assert r.returncode==0,'Inspect bounded synthetic persisted-audit.log';result=json.loads(r.stdout);Path(__file__).with_name('persisted-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'read_only_synthetic_audit_passed':True,'complete_fixture_companies':len(result['companies_with_complete_native_workflows']),'no_browser_rerun':True}))
