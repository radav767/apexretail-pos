"""No DB/network; sealed test runtime and explicit unreachable synthetic settings."""
from pathlib import Path
import subprocess
repo=Path(__file__).resolve().parents[2];out=repo/'artifacts/phase11-programme-business-documents-20261204'
cmd=['/tmp/apex-phase11-guard-payload-_jbxgmaq/venv/bin/python','-m','pytest','-p','no:cacheprovider','-q',str(repo/'backend/tests/test_phase11_business_document_bounds.py')]
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','TMPDIR':'/tmp','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(repo/'backend'),'APP_ENV':'test','JWT_SECRET':'synthetic-design-test-only-12345678901234567890','DATABASE_URL':'postgresql+asyncpg://synthetic@127.0.0.1:1/phase11_unreachable','BUSINESS_EMAIL_MODE':'disabled','DOCUMENT_DELIVERY_MODE':'disabled'}
r=subprocess.run(cmd,env=env,cwd=repo,capture_output=True,text=True);(out/'bounds-tests.log').write_text(r.stdout+r.stderr);print(r.stdout+r.stderr);raise SystemExit(r.returncode)
