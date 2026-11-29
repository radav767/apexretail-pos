"""Only synthetic fixture SMTP job; stdout goes to the private browser-test pipe."""
import asyncio,json,os,ssl,sys
from pathlib import Path
from uuid import UUID
from unittest.mock import patch
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.models import BusinessEmailOutbox
from app.communications.worker import once,configured_transport
from app.core.config import get_settings

async def main():
    settings=get_settings();company=UUID(sys.argv[1]);path=Path(os.environ['SMTP_FIXTURE_CA'])
    assert settings.app_env=='production' and settings.business_email_mode=='smtp' and settings.business_email_smtp_host=='127.0.0.1'
    assert settings.database_url.startswith('postgresql+asyncpg://apex_user@/apexretail_phase7c_test_phase7e?host=/tmp/apex-phase11-permissions-pg-') and settings.database_url.endswith('port=55445')
    assert str(path).startswith('/tmp/apex-phase11-unpriv-home-')
    engine=create_async_engine(settings.database_url,pool_size=1,max_overflow=0);factory=async_sessionmaker(engine,expire_on_commit=False)
    box=Fernet(settings.business_email_key.get_secret_value().encode())
    try:
        async with factory() as db:
            row=(await db.execute(select(BusinessEmailOutbox).where(BusinessEmailOutbox.company_id==company,BusinessEmailOutbox.delivery_channel=='smtp',BusinessEmailOutbox.status=='queued'))).scalar_one()
            original=json.loads(box.decrypt(row.ciphertext));job=row.id
            assert original['to'].endswith('@example.com') and original['reset_url'].startswith('https://backoffice.apexpos.cloud/#reset=')
        original_factory=ssl.create_default_context
        with patch('app.communications.smtp_transport.ssl.create_default_context',lambda:original_factory(cafile=str(path))):
            status=await once(factory,transport=configured_transport(settings),box=box,origin=settings.backoffice_origin,provider_delivery_authorized=True,job_id=job)
        assert status=='submitted'
        # Synthetic link is consumed internally by Node; never printed to tool/chat/artifact logs.
        print(json.dumps({'job_id':str(job),'status':status,'reset_url':original['reset_url']}))
    finally:await engine.dispose()

if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as error:print(json.dumps({'failed':True,'error_type':type(error).__name__}));raise SystemExit(1)
