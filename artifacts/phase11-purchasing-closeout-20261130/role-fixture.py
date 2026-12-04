"""Synthetic-only legacy-role change; never an application administration endpoint."""
import json,os,sys,subprocess
from pathlib import Path
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.models import Company,User
from uuid import UUID
import asyncio
async def main():
 url=make_url(os.environ['DATABASE_URL']);assert os.environ['APP_ENV']=='test' and url.database=='apexretail_phase7c_test_phase7e' and not url.host and url.query['host']=='/tmp/apex-phase11-permissions-pg-4ze57fos' and url.query['port']=='55445'
 c,u,role=UUID(sys.argv[1]),UUID(sys.argv[2]),sys.argv[3];assert role in ['cashier','owner']
 engine=create_async_engine(url);factory=async_sessionmaker(engine,expire_on_commit=False)
 try:
  async with factory() as db:
   company=await db.get(Company,c);user=await db.get(User,u);assert company and company.name=='Synthetic purchasing acceptance' and user and user.company_id==c and user.email.startswith('purchase-') and user.email.endswith('@example.com')
   user.role=role;await db.commit();print(json.dumps({'synthetic_only':True,'role_updated':role}))
 finally:await engine.dispose()
asyncio.run(main())
