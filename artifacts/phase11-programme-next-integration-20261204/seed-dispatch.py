"""Explicit setup of one synthetic entitlement; never a public policy bypass."""
import json,subprocess,hashlib,sys
from pathlib import Path
from uuid import UUID
repo=Path(__file__).resolve().parents[2];company=str(UUID(sys.argv[1]));control=json.loads(Path('/tmp/phase11-programme-integration-private-state.json').read_text());env=control['env'];assert env['APP_ENV']=='test' and env['DISPATCH_MODE']=='test' and env['DATABASE_URL']=='postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host=/tmp/apex-phase11-permissions-pg-4ze57fos&port=55445'
base=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((base/'latest-guard.txt').read_text())/'plan.json').read_text());assert control['python']==plan['python'] and hashlib.sha256(Path(plan['python']).read_bytes()).hexdigest()==plan['python_sha256']
code="""import asyncio,sys,json
from uuid import UUID
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Company,CompanySubscription
async def main():
 async with SessionLocal() as db:
  company=await db.get(Company,UUID(sys.argv[1]));assert company and company.name=='Synthetic purchasing acceptance' and company.owner_email.startswith('purchase-') and company.owner_email.endswith('@example.com')
  sub=(await db.execute(select(CompanySubscription).where(CompanySubscription.company_id==company.id).with_for_update())).scalar_one();terms=dict(sub.commercial_terms or {});terms['features']={**terms.get('features',{}),'dispatch':True};sub.commercial_terms=terms;await db.commit()
 print(json.dumps({'synthetic_only':True,'explicit_dispatch_grant':True,'production_changed':False}))
asyncio.run(main())
"""
r=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],control['python'],'-c',code,company],cwd='/tmp',capture_output=True,text=True);assert r.returncode==0,'Synthetic explicit-grant fixture failed';print(r.stdout)
