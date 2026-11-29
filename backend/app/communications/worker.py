"""Explicit operator worker entry; no import/startup auto-send or test-sink promotion."""
import argparse,asyncio,json,sys
from uuid import UUID
from cryptography.fernet import Fernet
from app.core.config import get_settings,resolve_database_urls
from .smtp_transport import SMTPConfig,SMTPTransport
from .reset_outbox import claim_one,submit_claim,recover_stale_claims

def configured_transport(settings):
    if settings.business_email_mode!='smtp':raise RuntimeError('An explicitly configured SMTP channel is required')
    return SMTPTransport(SMTPConfig(settings.business_email_smtp_host,settings.business_email_smtp_port,
        settings.business_email_smtp_security,settings.business_email_sender,
        settings.business_email_smtp_username.get_secret_value(),settings.business_email_smtp_password.get_secret_value()))

async def once(factory,*,transport,box,origin,provider_delivery_authorized=False,job_id=None):
    if provider_delivery_authorized is not True:raise PermissionError('Explicit provider-delivery authorization required')
    async with factory() as db:
        # Stale sending is quarantined as uncertain, never automatically resent.
        await recover_stale_claims(db,job_id=job_id)
        claim=await claim_one(db,config=transport.config,box=box,origin=origin,job_id=job_id)
        if claim is None:return 'no_eligible_job'
        return await submit_claim(db,claim,transport=transport,box=box,origin=origin,provider_delivery_authorized=True)

async def run(args):
    from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
    settings=get_settings();transport=configured_transport(settings)
    box=Fernet(settings.business_email_key.get_secret_value().encode())
    engine=create_async_engine(resolve_database_urls(explicit_url=settings.database_url).async_url,pool_size=1,max_overflow=0)
    factory=async_sessionmaker(engine,expire_on_commit=False)
    try:
        while True:
            result=await once(factory,transport=transport,box=box,origin=settings.backoffice_origin,
                provider_delivery_authorized=True,job_id=args.job)
            # No recipients, bodies, secrets, exception messages or provider replies.
            print(json.dumps({'worker':'business_reset_email','state':result}),flush=True)
            if not args.loop:return
            await asyncio.sleep(5)
    finally:await engine.dispose()

def main():
    parser=argparse.ArgumentParser(description='Configured recovery-email worker; actual sending requires prior explicit approval')
    parser.add_argument('--allow-configured-provider-delivery',action='store_true')
    parser.add_argument('--job',type=UUID,help='Restrict an approved test send to this existing SMTP job')
    parser.add_argument('--loop',action='store_true',help='Commissioned worker only; not enabled/installed by this command source')
    args=parser.parse_args()
    if not args.allow_configured_provider_delivery:parser.error('Explicit provider-delivery approval is required; no job was sent')
    if args.loop and args.job:parser.error('A specific approved job is one-shot only')
    try:asyncio.run(run(args))
    except Exception as error:
        print(json.dumps({'worker':'business_reset_email','failed':True,'error_type':type(error).__name__,'details':'withheld; inspect protected configuration/status'}),file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
