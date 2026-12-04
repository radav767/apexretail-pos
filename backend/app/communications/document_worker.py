"""Reviewed explicit SMTP document worker entry; no import/startup side effects."""
import argparse,asyncio,json,sys
from uuid import UUID
from app.core.config import get_settings,resolve_database_urls
from .document_settings import configured
from .document_transport import SMTPDocumentTransport
from .document_outbox import claim_one,submit_claim,recover_stale_claims

async def once(factory,*,transport,box,provider_delivery_authorized=False,job_id=None):
    if provider_delivery_authorized is not True:raise PermissionError('Explicit provider-delivery authorization required')
    async with factory() as db:
        await recover_stale_claims(db,job_id=job_id)
        claim=await claim_one(db,job_id=job_id)
        if claim is None:return 'no_eligible_job'
        return await submit_claim(db,claim,transport=transport,box=box,provider_delivery_authorized=True)

async def run(args):
    from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
    settings=get_settings();config,box=configured(settings);transport=SMTPDocumentTransport(config)
    engine=create_async_engine(resolve_database_urls(explicit_url=settings.database_url).async_url,pool_size=1,max_overflow=0);factory=async_sessionmaker(engine,expire_on_commit=False)
    try:
        while True:
            result=await once(factory,transport=transport,box=box,provider_delivery_authorized=True,job_id=args.job)
            print(json.dumps({'worker':'original_document_email','state':result}),flush=True)
            if not args.loop:return
            await asyncio.sleep(5)
    finally:await engine.dispose()

def main():
    parser=argparse.ArgumentParser(description='Original-document SMTP worker; actual sending needs prior explicit approval')
    parser.add_argument('--allow-configured-provider-delivery',action='store_true');parser.add_argument('--job',type=UUID,help='Restrict one approved attempt to this existing original job');parser.add_argument('--loop',action='store_true',help='Separately commissioned worker only')
    args=parser.parse_args()
    if not args.allow_configured_provider_delivery:parser.error('Explicit provider-delivery approval is required; nothing sent')
    if args.job and args.loop:parser.error('A named approved job is one-shot only')
    try:asyncio.run(run(args))
    except Exception as error:
        print(json.dumps({'worker':'original_document_email','failed':True,'error_type':type(error).__name__,'details':'withheld; inspect protected configuration/status'}),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
