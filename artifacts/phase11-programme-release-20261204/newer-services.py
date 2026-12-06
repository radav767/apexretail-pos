"""Application-service evidence in the NEW synthetic peer-bound destination only."""
import asyncio,hashlib,json,os,sys
from pathlib import Path
from uuid import uuid4,UUID
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
home=Path(os.environ['HOME']);state=json.loads(Path(sys.argv[1]).read_text());action=sys.argv[2]
assert state['synthetic_only'] is True and state['database'].startswith('apex_phase11_release_programme_') and state['socket'].startswith('/tmp/apex-phase11-release-pg-') and state['port']==55443 and os.getuid()==65534
assert home==Path(state['app_home']) and home.stat().st_mode&0o777==0o700
if action=='newer':
    assert not (home/'ids.json').exists() and not (home/'newer-proof.json').exists(),'Partial newer evidence requires operator review; never recreate/overwrite it blindly'
    keyfile=home/'synthetic-signing.pem';ringfile=home/'synthetic-keyring.json'
    assert keyfile.exists()==ringfile.exists(),'Partial synthetic key setup needs review'
    if keyfile.exists():
        assert keyfile.stat().st_mode&0o777==0o600 and ringfile.stat().st_mode&0o777==0o600
        private=serialization.load_pem_private_key(keyfile.read_bytes(),password=None)
        public=private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        ring=json.loads(ringfile.read_text());assert ring['keys']==[{'kid':'synthetic-release-only','public_key_pem':public}]
    else:
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        keyfile.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));keyfile.chmod(0o600)
        public=private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        ringfile.write_text(json.dumps({'version':1,'max_token_lifetime_seconds':43200,'max_offline_grace_seconds':259200,'keys':[{'kid':'synthetic-release-only','public_key_pem':public}]}));ringfile.chmod(0o600)
import httpx
from sqlalchemy import select,func,text
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.main import app
from app.core.config import get_settings
from app.db.session import get_db
from app.auth.security import create_access_token,hash_session_token,hash_password,decode_entitlement_token
from app.models import Company,Shop,Branch,Device,Employee,User,Product,InventoryBalance,CompanyCurrency,CompanySetting,PosSession,Customer,Sale,SaleItem,CreditReceivable,CreditSettlement,InventoryMovement,CashierShift,PrintJob,OfflineSaleResolution
from app.employees.permissions import normalize_permissions
from app.subscriptions.service import SubscriptionService
settings=get_settings();assert all(getattr(settings,n)=='disabled' for n in ['business_email_mode','document_delivery_mode','document_email_mode','split_checkout_mode','collection_refund_mode','purchase_terms_mode','quotation_pricing_mode'])
assert settings.entitlement_private_key is None and settings.entitlement_public_key is None
assert os.environ['DATABASE_URL']==f"postgresql+asyncpg://apex_user@/{state['database']}?host={state['socket']}&port=55443"

def write(name,value):p=home/name;p.write_text(json.dumps(value,sort_keys=True,default=str,indent=2)+'\n');p.chmod(0o600)
def read(name):return json.loads((home/name).read_text())
async def main():
    engine=create_async_engine(os.environ['DATABASE_URL']);factory=async_sessionmaker(engine,expire_on_commit=False)
    async def override():
        async with factory() as db:yield db
    app.dependency_overrides[get_db]=override
    try:
        if action=='newer':
            async with factory() as db:
                c=Company(name='Synthetic interrupted programme',owner_email=f'{uuid4()}@example.invalid',business_type='Retail');db.add(c);await db.flush()
                u=User(company_id=c.id,email=c.owner_email,password_hash='not-a-login-credential',role='owner');shop=Shop(company_id=c.id,name='Synthetic new shop');db.add_all([u,shop]);await db.flush()
                b=Branch(company_id=c.id,shop_id=shop.id,name='Synthetic branch');db.add(b);await db.flush()
                d=Device(company_id=c.id,shop_id=shop.id,branch_id=b.id,name='Synthetic current till',device_key=uuid4().hex,status='active',platform='web',assignment_revision=1)
                e=Employee(company_id=c.id,shop_id=shop.id,branch_id=b.id,name='Synthetic manager cashier',pin=hash_password('6197'),role='manager',permissions=normalize_permissions('manager',{}));db.add_all([d,e]);await db.flush()
                p=Product(company_id=c.id,name='Synthetic stock Ω',selling_price=12,cost_price=3,stock_qty=100,track_inventory=True,product_type='standard',units_per_purchase=1);cur=CompanyCurrency(company_id=c.id,code='USD',display_name='Synthetic dollar',symbol='$',decimal_places=2,active=True,is_base=True,cash_accepted=True);db.add_all([p,cur]);await db.flush()
                db.add(InventoryBalance(company_id=c.id,shop_id=shop.id,branch_id=b.id,product_id=p.id,quantity=100,reorder_level=0))
                db.add(CompanySetting(company_id=c.id,base_currency_id=cur.id,currency_code='USD',currency_symbol='$',tax_rate=0,shift_enforcement_enabled=True,reporting_timezone='UTC'))
                customer=Customer(company_id=c.id,customer_code='SYN-'+uuid4().hex[:8],name='Synthetic debtor',credit_enabled=True,unlimited_credit=False,credit_limit=100,credit_terms_days=30);db.add(customer)
                opaque='synthetic-rehearsal-pos-'+uuid4().hex;session=PosSession(company_id=c.id,shop_id=shop.id,branch_id=b.id,device_id=d.id,employee_id=e.id,token_hash=hash_session_token(opaque),expires_at=datetime.now(timezone.utc)+timedelta(hours=1),session_version=e.session_version);db.add(session)
                await SubscriptionService(db).get_or_create_trial(c.id,commit=False);await db.commit()
                ids={k:str(v) for k,v in {'company':c.id,'user':u.id,'shop':shop.id,'branch':b.id,'device':d.id,'employee':e.id,'product':p.id,'customer':customer.id,'session':session.id}.items()};ids.update(email=u.email,device_key=d.device_key,opaque=opaque)
            write('ids.json',ids)
        ids=read('ids.json');old=create_access_token(ids['user'],ids['email']);owner={'Authorization':'Bearer '+old};cashier={'Authorization':'Bearer '+ids['opaque']}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://synthetic-rehearsal.invalid') as client:
            async def post(path,body,headers=owner,status=200):
                r=await client.post('/api'+path,json=body,headers=headers);assert r.status_code==status,(path,r.status_code);return r
            async def get(path,headers=owner,status=200):
                r=await client.get('/api'+path,headers=headers);assert r.status_code==status,(path,r.status_code);return r
            common={'company_id':ids['company'],'branch_id':ids['branch'],'device_id':ids['device'],'assignment_revision':1,'device_key':ids['device_key']}
            async def controls():
                async with factory() as db:
                    co=UUID(ids['company']);value={}
                    for key,model,column in [('sales',Sale,Sale.id),('stock_movements',InventoryMovement,InventoryMovement.id),('collections',CreditSettlement,CreditSettlement.id),('print_jobs',PrintJob,PrintJob.id),('retained_queues',OfflineSaleResolution,OfflineSaleResolution.id)]:value[key]=(await db.execute(select(func.count(column)).where(model.company_id==co))).scalar_one()
                    value['stock']=str((await db.execute(select(InventoryBalance.quantity).where(InventoryBalance.company_id==co,InventoryBalance.product_id==UUID(ids['product'])))).scalar_one())
                    value['net_revenue']=str((await db.execute(select(func.sum(Sale.total_amount)).where(Sale.company_id==co))).scalar_one())
                    value['debt']=str((await db.execute(select(func.sum(CreditReceivable.outstanding_balance)).where(CreditReceivable.company_id==co))).scalar_one())
                    value['collections_amount']=str((await db.execute(select(func.sum(CreditSettlement.amount)).where(CreditSettlement.company_id==co))).scalar_one())
                    return value
            if action=='newer':
                opening={'opening_balances':[{'currency_code':'USD','amount':'20'}],'idempotency_key':str(uuid4()),'opening_note':'Synthetic confirmed float'}
                opened=(await post('/shifts/open',opening,cashier)).json()
                movement={'movement_type':'cash_in','currency_code':'USD','amount':'5','reason':'Synthetic explicit float','idempotency_key':str(uuid4())}
                movement_result=(await post('/shifts/'+opened['id']+'/cash-movements',movement,cashier)).json()
                cash={**common,'client_sale_id':str(uuid4()),'payment_method':'cash','amount_received':'30','items':[{'product_id':ids['product'],'quantity':'2'}]}
                sold=(await post('/sales',cash,cashier)).json()
                async with factory() as db:item=(await db.execute(select(SaleItem).where(SaleItem.sale_id==UUID(sold['id'])))).scalar_one();item_id=str(item.id)
                refund={**common,'request_id':str(uuid4()),'original_sale_id':sold['id'],'reason':'Synthetic partial return','items':[{'sale_item_id':item_id,'quantity':'.5'}]}
                returned=(await post('/sales/refunds',refund,cashier)).json()
                credit={**common,'client_sale_id':str(uuid4()),'payment_method':'credit','customer_id':ids['customer'],'items':[{'product_id':ids['product'],'quantity':'1'}]}
                credited=(await post('/sales',credit,cashier)).json()
                async with factory() as db:debt=(await db.execute(select(CreditReceivable).where(CreditReceivable.sale_id==UUID(credited['id'])))).scalar_one();debt_id=str(debt.id)
                collect={'company_id':ids['company'],'branch_id':ids['branch'],'receivable_id':debt_id,'amount':'4','payment_method':'cash','idempotency_key':str(uuid4())}
                collected=(await post('/credit/settlements',collect,cashier)).json()
                lease=(await get('/subscriptions/'+ids['company']+'?lease_nonce='+str(uuid4()),cashier)).json()['current']['snapshot']['snapshot_token'];lease_claims=decode_entitlement_token(lease,expected_company_id=ids['company']);assert lease_claims['offline_actor']['actions']['sale'] is True
                # Original client queue remains UNPOSTED; source time/shift proof
                # precedes original shift closure. Never actually submit this sale.
                queued={**common,'client_sale_id':str(uuid4()),'employee_id':ids['employee'],'shift_id':opened['id'],'offline_shift_token':opened['offline_shift_token'],'client_created_at':datetime.now(timezone.utc).isoformat(),'payment_method':'cash','amount_received':'20','items':[{'product_id':ids['product'],'quantity':'1'}]}
                write('retained-browser-queue.json',{'state':'quarantined','acknowledged':False,'original_request':queued,'original_offline_actor_lease':lease})
                closed=(await post('/shifts/'+opened['id']+'/close',{'counted_balances':[{'currency_code':'USD','amount':'47'}],'idempotency_key':str(uuid4()),'confirmed':True},cashier)).json()
                assert Decimal(closed['currencies'][0]['expected_cash'])==47 and Decimal(closed['currencies'][0]['variance'])==0
                resolution={'action':'retain_quarantined','reason':'Synthetic preserve original offline queue after close','idempotency_key':str(uuid4()),'sale':queued}
                retained=(await post('/shifts/offline-resolutions',resolution)).json()
                nextshift=(await post('/shifts/open',{'opening_balances':[{'currency_code':'USD','amount':'0'}],'idempotency_key':str(uuid4())},cashier)).json()
                template=(await post('/inventory/workflows/templates',{'company_id':ids['company'],'request_id':str(uuid4()),'branch_id':ids['branch'],'paper':'80mm','blocks':[{'kind':'title','text':'Synthetic original recovery Ω'},{'kind':'items'},{'kind':'totals'}]})).json()
                doc=(await post('/inventory/workflows/documents',{'company_id':ids['company'],'request_id':str(uuid4()),'template_id':template['id'],'source_kind':'sale','source_id':sold['id']})).json()
                output=(await post('/inventory/workflows/outputs',{'company_id':ids['company'],'request_id':str(uuid4()),'document_id':doc['id'],'format':'pdf'})).json()
                download=f"/inventory/workflows/outputs/{ids['company']}/{output['id']}/download";pdf=(await get(download)).content;assert pdf.startswith(b'%PDF');(home/'original.pdf').write_bytes(pdf);(home/'original.pdf').chmod(0o600)
                station=(await post('/printing/stations',{'shop_id':ids['shop'],'branch_id':ids['branch'],'device_id':ids['device'],'name':'Synthetic retained queue','purpose':'receipt','transport':'system','address':'','paper_width':'80mm','active':True,'auto_print':False})).json()
                job_body={'sale_id':sold['id'],'request_key':str(uuid4()),'kind':'receipt'};job=(await post('/printing/station/'+station['id']+'/jobs',job_body)).json()
                receipt=(await get(f"/sales/receipt/{ids['company']}/{sold['id']}?mark_reprint=false")).json()
                await post('/employees/session/logout',{'cached_user_token':old},cashier)
                await get('/subscriptions/'+ids['company'],owner,401);await get('/subscriptions/'+ids['company'],cashier,401)
                value=await controls();assert Decimal(value['stock'])==Decimal('97.5') and Decimal(value['net_revenue'])==30 and Decimal(value['debt'])==8 and Decimal(value['collections_amount'])==4;assert value['sales']==3 and value['stock_movements']==3 and value['collections']==1 and value['retained_queues']==1
                saved={'cash_body':cash,'cash_id':sold['id'],'refund_body':refund,'refund_id':returned['id'],'credit_body':credit,'credit_id':credited['id'],'collection_body':collect,'collection_id':collected['id'],'closed_shift_id':opened['id'],'open_shift_id':nextshift['id'],'resolution_body':resolution,'resolution_id':retained['id'],'station_id':station['id'],'job_body':job_body,'job':job,'receipt':receipt,'download':download,'pdf_sha256':hashlib.sha256(pdf).hexdigest(),'queue_sha256':hashlib.sha256((home/'retained-browser-queue.json').read_bytes()).hexdigest(),'controls':value}
                write('newer-proof.json',saved);print(json.dumps({'synthetic_only':True,'actual_service_newer_state':True,'controls':value,'closed_shift_cash':'47.00','immutable_pdf_sha256':saved['pdf_sha256'],'retained_queue_sha256':saved['queue_sha256'],'old_owner_and_cashier_credentials_rejected':True,'real_provider_or_print_actions':False}))
            else:
                saved=read('newer-proof.json');await get('/subscriptions/'+ids['company'],owner,401);await get('/subscriptions/'+ids['company'],cashier,401)
                fresh={'Authorization':'Bearer '+create_access_token(ids['user'],ids['email'],session_version=1)}
                assert (await get(f"/sales/receipt/{ids['company']}/{saved['cash_id']}?mark_reprint=false",fresh)).json()==saved['receipt']
                assert (await get(saved['download'],fresh)).content==(home/'original.pdf').read_bytes()
                assert hashlib.sha256((home/'retained-browser-queue.json').read_bytes()).hexdigest()==saved['queue_sha256']
                original_job=(await post('/printing/station/'+saved['station_id']+'/jobs',saved['job_body'],fresh)).json();assert original_job['payload']==saved['job']['payload'] and original_job['payload_hash']==saved['job']['payload_hash'] and original_job['status']=='pending'
                # A genuine fresh PIN login yields a NEW current opaque session;
                # the revoked credential remains rejected, never resurrected.
                login=(await post('/employees/pin-login',{'company_id':ids['company'],'branch_id':ids['branch'],'device_id':ids['device'],'device_key':ids['device_key'],'pin':'6197'})).json();current={'Authorization':'Bearer '+login['access_token']};assert login['access_token']!=ids['opaque']
                async with factory() as db:
                    original_session=await db.get(PosSession,UUID(ids['session']));new_session=(await db.execute(select(PosSession).where(PosSession.token_hash==hash_session_token(login['access_token'])))).scalar_one()
                    assert original_session.revoked_at is not None and new_session.id!=original_session.id and new_session.revoked_at is None
                await get('/subscriptions/'+ids['company'],cashier,401)
                assert (await post('/sales',saved['cash_body'],current)).json()['id']==saved['cash_id']
                assert (await post('/sales/refunds',saved['refund_body'],current)).json()['id']==saved['refund_id']
                assert (await post('/credit/settlements',saved['collection_body'],current)).json()['id']==saved['collection_id']
                assert (await post('/shifts/offline-resolutions',saved['resolution_body'],fresh)).json()['id']==saved['resolution_id']
                value=await controls();assert value==saved['controls']
                print(json.dumps({'synthetic_only':True,'forward_application_accepted':True,'newer_sale_refund_collection_replay_exact':True,'stock_finance_controls_unchanged':True,'immutable_output_and_original_print_payload_identical':True,'retained_queue_bytes_identical':True,'old_owner_and_cashier_credentials_still_rejected':True,'fresh_PIN_session_does_not_resurrect_revoked_session':True,'controls':value,'production_changed':False}))
    finally:app.dependency_overrides.clear();await engine.dispose()
asyncio.run(main())
