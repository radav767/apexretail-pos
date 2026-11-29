"""Bounded synthetic-only date/controls helper; never accepts a production URL."""
import asyncio,hashlib,json,os,sys
from datetime import datetime,timedelta,timezone
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.models import CompanySubscription,Sale,SaleItem,InventoryMovement,InventoryBalance,User
async def main():
 url=os.environ['DATABASE_URL'];u=make_url(url)
 assert u.database=='apexretail_phase7c_test_phase7e' and u.query['port']=='55445' and u.query['host'].startswith('/tmp/apex-phase11-permissions-pg-')
 company=UUID(sys.argv[1]);action=sys.argv[2];assert action in ['approaching','expired','controls']
 engine=create_async_engine(url);factory=async_sessionmaker(engine,expire_on_commit=False)
 try:
  async with factory() as db:
   if action!='controls':
    row=(await db.execute(select(CompanySubscription).where(CompanySubscription.company_id==company).with_for_update())).scalar_one();assert row.provider is None
    row.status='trial' if action=='approaching' else 'expired';row.trial_ends_at=datetime.now(timezone.utc)+timedelta(days=6);await db.commit();print(json.dumps({'synthetic_only':True,'date_fixture_set':action}))
   else:
    result={}
    for model in [Sale,InventoryMovement,InventoryBalance,User]:
     rows=(await db.execute(select(model).where(model.company_id==company).order_by(model.id))).scalars().all()
     serialized=[{column.name:str(getattr(row,column.name)) for column in model.__table__.columns} for row in rows]
     result[model.__tablename__]={'count':len(rows),'sha256':hashlib.sha256(json.dumps(serialized,sort_keys=True).encode()).hexdigest()}
    sale_ids=(await db.execute(select(Sale.id).where(Sale.company_id==company))).scalars().all()
    rows=(await db.execute(select(SaleItem).where(SaleItem.sale_id.in_(sale_ids)).order_by(SaleItem.id))).scalars().all()
    result['sale_items']={'count':len(rows),'sha256':hashlib.sha256(json.dumps([{c.name:str(getattr(row,c.name)) for c in SaleItem.__table__.columns} for row in rows],sort_keys=True).encode()).hexdigest()}
    print(json.dumps(result))
 finally:await engine.dispose()
asyncio.run(main())
