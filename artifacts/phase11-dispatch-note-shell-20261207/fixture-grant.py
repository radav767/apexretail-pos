"""Synthetic-only opt-in grant, never a provider/production entitlement operation."""
import asyncio,json,os
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.engine import make_url
from app.db.session import SessionLocal,engine
from app.models import Company,CompanySubscription
async def main():
    url=make_url(os.environ['DATABASE_URL'])
    assert os.environ['APP_ENV']=='test' and os.environ['DISPATCH_MODE']=='test'
    assert url.database=='apexretail_phase7c_test_phase7e' and url.host is None
    assert url.query['host']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and url.query['port']=='55449'
    data=json.loads(input());company=UUID(data['company'])
    async with SessionLocal() as db:
        row=await db.get(Company,company);assert row and row.name.startswith('Synthetic dispatch-note ')
        subscription=(await db.execute(select(CompanySubscription).where(CompanySubscription.company_id==company))).scalar_one()
        terms=subscription.commercial_terms or {};assert type(terms) is dict
        subscription.commercial_terms={**terms,'features':{**terms.get('features',{}),'dispatch':True}}
        await db.commit()
    await engine.dispose()
    print('Synthetic tenant dispatch grant only; business opt-in still requires actual API')
asyncio.run(main())
