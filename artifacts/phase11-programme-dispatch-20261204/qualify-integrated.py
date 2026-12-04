"""Copy current lead Python source + reviewed patch, isolated synthetic DB only."""
import json,shutil,runpy,subprocess,tempfile,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());assert state['synthetic_only'] and state['area']=='pos' and state['port']==55448 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and state['encoding']=='UTF8'
root=Path(tempfile.mkdtemp(prefix='apex-phase11-dispatch-integrated-'));(root/'backend').mkdir()
for directory in ['app','tests']:shutil.copytree(lead/'backend'/directory,root/'backend'/directory,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
shutil.copytree(repo/'backend/app/dispatch',root/'backend/app/dispatch',ignore=shutil.ignore_patterns('__pycache__'))
for name in ['test_phase11_dispatch_domain.py','test_phase11_dispatch_persistence.py','test_phase11_dispatch_integration.py']:shutil.copy2(repo/'backend/tests'/name,root/'backend/tests'/name)
wiring=runpy.run_path(str(repo/'artifacts/phase11-programme-dispatch-20261204/integration-patch.py'))
for path,source in wiring['files'].items():
 if path.startswith('backend/'):target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(source)
env={**state['env'],'PYTHONPATH':str(root/'backend')+':'+str(root/'backend/tests')};assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled';url=urlsplit(env['DATABASE_URL']);query=parse_qs(url.query);assert url.hostname is None and url.path=='/apexretail_phase7c_test_phase7e' and query['host']==[state['root']] and query['port']==['55448']
selection=sys.argv[1] if len(sys.argv)>1 else 'all';assert selection in {'all','wait'}
cmd=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',*[str(root/'backend/tests'/name) for name in (['test_phase11_dispatch_integration.py'] if selection=='wait' else ['test_phase11_dispatch_persistence.py','test_phase11_dispatch_integration.py'])],*(['-k','permission_removed'] if selection=='wait' else [])]
root.chmod(0o755);r=subprocess.run(cmd,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(repo/('artifacts/phase11-programme-dispatch-20261204/integrated-tests.log' if selection=='all' else 'artifacts/phase11-programme-dispatch-20261204/integrated-wait-tests.log')).write_text(r.stdout);(repo/'artifacts/phase11-programme-dispatch-20261204/integrated-source.json').write_text(json.dumps({'source':str(root),'lead_head':json.loads((repo/'artifacts/phase11-programme-dispatch-20261204/integration-baseline.json').read_text())['lead_head'],'synthetic_only':True,'schema_changed':False,'exit_code':r.returncode,'shared_worktree_edited':False},indent=2)+'\n');print(r.stdout);raise SystemExit(r.returncode)
