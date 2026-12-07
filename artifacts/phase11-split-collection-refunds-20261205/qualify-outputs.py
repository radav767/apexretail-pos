"""ROOT EXECUTION ONLY: reserved synthetic55448; actual API transactions, no provider."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
assert os.geteuid()==0,'Coordinator root execution required'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;private=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-state.json').read_text());control=json.loads(Path('/tmp/phase11-split-collection-state.json').read_text());source=Path(control['source']);root=private['root']
assert private['synthetic_only'] and private['area']=='pos' and private['port']==55448 and private['database']=='apexretail_phase7c_test_phase7e' and root=='/tmp/apex-phase11-programme-tests-jvxw8_nw/pos-utf8' and private['encoding']=='UTF8' and str(source).startswith('/tmp/apex-phase11-split-collection-source-')
u=urlsplit(private['env']['DATABASE_URL']);q=parse_qs(u.query);assert u.hostname is None and u.path=='/'+private['database'] and q['host']==[root] and q['port']==['55448']
source=repo
assert not (repo/'backend/.env').exists()
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());assert private['python']==plan['python'] and hashlib.sha256(Path(private['python']).read_bytes()).hexdigest()==plan['python_sha256']
name='test_phase11_split_collection_outputs.py';fixture=repo/'backend/tests'/name;assert fixture.is_file()
env={**private['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','SPLIT_CHECKOUT_MODE':'test','SPLIT_COLLECTION_REFUND_MODE':'test','COLLECTION_REFUND_MODE':'disabled','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','PURCHASE_TERMS_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled','DISPATCH_MODE':'disabled','ACCOUNTING_PREPARATION_MODE':'disabled'}
assert env['DATABASE_URL']==env['APEX_PHASE7D_TEST_DATABASE_URL'];selection=sys.argv[1] if len(sys.argv)>1 else 'all';assert selection in {'all'}
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','pytest','-p','no:cacheprovider','-q',str(source/'backend/tests'/name),str(source/'backend/tests/test_phase11_split_collection_parent_residual_api.py')]
prefix='outputs'
for suffix in ['.log','-result.json']:
 path=out/(prefix+suffix)
 if path.exists():
  archive=out/(prefix+'.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+suffix)
  if not archive.exists():shutil.copy2(path,archive)
r=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);(out/(prefix+'.log')).write_text(r.stdout+r.stderr);(out/(prefix+'-result.json')).write_text(json.dumps({'source':str(source),'source_lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'uncommitted_source_overlay_sha256':{str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (repo/'backend/app').rglob('*.py')},'fixture_sha256':hashlib.sha256(fixture.read_bytes()).hexdigest(),'candidate_AU_sha256':control['candidate_AU'],'synthetic_function_amendment':control.get('synthetic_function_amendment'),'selection':selection,'exit_code':r.returncode,'synthetic_only':True,'provider_invoked':False,'no_production_changes':True,'first_party_shell_acceptance':False},indent=2)+'\n');print(r.stdout+r.stderr);raise SystemExit(r.returncode)
