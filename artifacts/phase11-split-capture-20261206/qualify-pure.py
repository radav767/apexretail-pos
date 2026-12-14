"""No-DB dedicated contract checks; coordinator executes with inspected sealed Python."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l')
plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text())
python=plan['python'];assert hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'APP_ENV':'test','JWT_SECRET':'synthetic-split-capture-pure-no-transports','DATABASE_URL':'postgresql+asyncpg://invalid@127.0.0.1:1/phase11_never_connect','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled','SPLIT_CHECKOUT_MODE':'disabled','QUOTATION_PRICING_MODE':'disabled'}
selection=sys.argv[1] if len(sys.argv)>1 else 'all';assert selection in {'all','changed','negative-zero'}
command=[python,'-m','unittest',*(['test_phase11_split_capture_pure.StrictCaptureContracts','-v'] if selection=='changed' else ['test_phase11_split_capture_pure.NegativeZeroContract','-v'] if selection=='negative-zero' else ['discover','-s',str(repo/'backend/tests'),'-p','test_phase11_split_capture_pure.py','-v'])]
result=subprocess.run(command,cwd='/tmp',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
log=Path(__file__).with_name('pure-changed-tests.log' if selection=='changed' else 'pure-negative-zero-tests.log' if selection=='negative-zero' else 'pure-tests.log')
assert not log.exists(),'Preserve previous result before rerunning'
log.write_text(result.stdout);print(result.stdout);raise SystemExit(result.returncode)
