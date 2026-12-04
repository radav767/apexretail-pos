"""Only changed SMTP transport + new MIME tests; explicit inert synthetic config."""
from pathlib import Path
import subprocess,os
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
command=['/tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python','-m','pytest','-p','no:cacheprovider','-q',str(repo/'backend/tests/test_phase11_document_mail_transport.py'),str(repo/'backend/tests/test_phase11_smtp_transport.py'),str(repo/'backend/tests/test_phase11_smtp_tls.py')]
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend')+':'+str(repo/'backend/tests'),'APP_ENV':'test','JWT_SECRET':'synthetic-document-mail-transport-only-123456789','DATABASE_URL':'postgresql+asyncpg://synthetic@127.0.0.1:1/phase11_unreachable','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled'}
r=subprocess.run(command,env=env,cwd='/tmp',capture_output=True,text=True);(out/'transport-tests.log').write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
