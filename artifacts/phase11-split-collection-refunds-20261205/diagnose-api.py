"""Coordinator-only failed-case diagnostic: no raw SQL/trace values to chat/Git."""
import hashlib,json,os,pwd,shutil,subprocess,tempfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
assert os.geteuid()==0,'Coordinator root execution required'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());control=json.loads(Path('/tmp/phase11-split-collection-state.json').read_text());source=Path(control['source']);root=state['root']
assert state['synthetic_only'] and state['area']=='pos' and state['port']==55448 and state['database']=='apexretail_phase7c_test_phase7e' and root=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8';u=urlsplit(state['env']['DATABASE_URL']);q=parse_qs(u.query);assert u.hostname is None and u.path=='/'+state['database'] and q['host']==[root] and q['port']==['55448']
for path,digest in control['owned'].items():assert hashlib.sha256((source/path).read_bytes()).hexdigest()==digest and hashlib.sha256((repo/path).read_bytes()).hexdigest()==digest,'Runtime/source drift'
for name in ['test_phase11_split_collection_api.py','test_phase11_split_collection_diagnostic.py']:shutil.copy2(repo/'backend/tests'/name,source/'backend/tests'/name)
private=Path(tempfile.mkdtemp(prefix='apex-phase11-split-private-diagnostic-'));person=pwd.getpwnam('nobody');os.chown(private,person.pw_uid,person.pw_gid);private.chmod(0o700);safe=private/'safe.json'
env={**state['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'test','SPLIT_COLLECTION_REFUND_MODE':'test','COLLECTION_REFUND_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DISPATCH_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled','PHASE11_SAFE_DIAG':str(safe)}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(source/'backend/tests/test_phase11_split_collection_diagnostic.py')]
r=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);raw=private/'raw-pytest-trace.txt';raw.write_text(r.stdout+r.stderr);raw.chmod(0o600)
result={'exit_code':r.returncode,'private_trace_reference':str(raw),'synthetic_only':True,'runtime_unchanged':True,'production_changed':False}
if safe.exists():result.update(json.loads(safe.read_text()))
(out/'sanitized-diagnostic.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));raise SystemExit(0 if safe.exists() else r.returncode)
