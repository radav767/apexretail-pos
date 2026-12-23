"""Authorized fixture-only secondary business user; normal password validation/login remain."""
from pathlib import Path
import json,subprocess
out=Path(__file__).resolve().parent;state=json.loads((out/'environment.json').read_text());root=Path(state['root']);private=root/'private';env=json.loads((private/'environment.json').read_text())
script=r'''
import asyncio,json,sys
from pathlib import Path
from uuid import UUID
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import User
from app.auth.security import hash_password
async def main():
 root=Path(sys.argv[1]);login=json.loads((root/'private/login.json').read_text());fixture=json.loads((root/'private/fixture.json').read_text())
 async with SessionLocal() as db:
  user=(await db.execute(select(User).where(User.email==login['reviewer_email']))).scalar_one_or_none()
  if not user:
   user=User(company_id=UUID(fixture['company_id']),email=login['reviewer_email'],password_hash=hash_password(login['reviewer_password']),role='administrator');db.add(user);await db.commit()
asyncio.run(main())
'''
p=subprocess.run([state['runtime'],'-c',script,str(root)],cwd=state['source']+'/backend',env=env,capture_output=True,text=True)
if p.returncode:(private/'reviewer-seed-error.log').write_text(p.stderr);raise SystemExit('Reviewer seed failed; protected diagnostics retained')
print('Synthetic administrator reviewer provisioned in new database; no credential output')
