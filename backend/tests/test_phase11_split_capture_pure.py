"""New bounded contracts, no database, provider, environment inheritance or sale."""
from contextlib import nullcontext
from copy import deepcopy
from decimal import Decimal
import unittest
from uuid import UUID
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select,insert,text
from app.models import Product,InventoryBalance,AuditEvent
from app.sales.split_capture_schema import SplitCaptureReview,SplitCapture
from app.sales.split_capture_review import ReviewDB,ReviewRepository,source_json
from app.sales.split_capture_proof import canonical,digest

U=[UUID(int=i) for i in range(1,12)]
def review():
    return {'contract_version':'split-capture-review-v1','request_id':str(U[0]),'client_sale_id':str(U[1]),'company_id':str(U[2]),'branch_id':str(U[3]),'device_id':str(U[4]),'assignment_revision':1,'currency_config_version':1,'items':[{'product_id':str(U[5]),'quantity':'1'}],'tenders':[{'id':str(U[6]),'method':'cash','currency_code':'USD','applied_original':'6','tendered_original':'10'},{'id':str(U[7]),'method':'cash','currency_code':'USD','applied_original':'4','tendered_original':'4'}]}
class Contracts(unittest.TestCase):
    def test_distinct_bounded_positions_legs_methods_and_exact_decimals(self):
        SplitCaptureReview.model_validate(review())
        for change in ('duplicate-position','duplicate-leg','card','float','credit-without-customer','custom-unit','unknown'):
            with self.subTest(change=change):
                value=review()
                if change=='duplicate-position':value['items']*=2
                if change=='duplicate-leg':value['tenders'][1]['id']=value['tenders'][0]['id']
                if change=='card':value['tenders'][1]['method']='card'
                if change=='float':value['items'][0]['quantity']=1.1
                if change=='credit-without-customer':value['tenders'][1].update(method='credit',tendered_original=None)
                if change=='custom-unit':value['items'][0]['selling_unit']='case'
                if change=='unknown':value['provider_confirmed']=True
                with self.assertRaises(ValidationError):SplitCaptureReview.model_validate(value)
    def test_full_wrapper_canonical_hash_keeps_expiry_and_review_identity(self):
        base={'contract_version':'split-capture-v1','original_v2':{'client_sale_id':str(U[1])},'expected_review_sha256':'a'*64,'review_input':review(),'review_expires_at':'2026-12-06T17:00:00Z'}
        self.assertEqual(canonical(base),canonical(dict(reversed(list(base.items())))))
        for key,new in [('review_expires_at','2026-12-06T17:00:01Z'),('expected_review_sha256','b'*64)]:
            copy=deepcopy(base);copy[key]=new;self.assertNotEqual(digest(canonical(base)),digest(canonical(copy)))
        copy=deepcopy(base);copy['review_input']['request_id']=str(U[8]);self.assertNotEqual(digest(canonical(base)),digest(canonical(copy)))
    def test_resource_bound_and_stable_source_snapshots(self):
        with self.assertRaises(HTTPException):canonical({'large':'x'*524288})
        self.assertEqual(source_json({'money':Decimal('1.000'),'id':U[0]}),source_json({'money':Decimal('1'),'id':U[0]}))
    def test_stock_projection_clones_not_tracked_objects(self):
        repo=ReviewRepository(object(),None)
        product=Product(id=U[0],company_id=U[1],name='Synthetic',stock_qty=Decimal('10'),selling_price=Decimal('2'))
        original=repo.clone(product);original.stock_qty=Decimal('7')
        self.assertEqual(product.stock_qty,Decimal('10'));self.assertIs(repo.clone(product),original)
        self.assertEqual(repo.originals[(Product,U[0])]['stock_qty'],Decimal('10'))
class Facade(unittest.IsolatedAsyncioTestCase):
    async def test_only_select_and_fixed_advisory_allow_no_bootstrap_or_dml(self):
        class DB:
            no_autoflush=nullcontext()
            calls=0
            async def execute(self,*args,**kwargs):self.calls+=1;return 'read'
        raw=DB();db=ReviewDB(raw)
        self.assertEqual(await db.execute(select(Product.id)),'read')
        self.assertEqual(await db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'),{'key':'phase11-sale:synthetic'}),'read')
        for statement in (insert(Product).values(name='forbidden'),text('DELETE FROM sales'),text('SELECT dangerous_writer()')):
            with self.assertRaises(HTTPException):await db.execute(statement)
        with self.assertRaises(HTTPException):db.add(Product())
        with self.assertRaises(HTTPException):await db.flush()
        with self.assertRaises(HTTPException):await db.commit()
        db.add(AuditEvent(action='sale_discount_applied'));self.assertEqual(len(db.audit),1);self.assertEqual(raw.calls,2)

class StrictCaptureContracts(unittest.IsolatedAsyncioTestCase):
    def wrapper(self):
        from app.sales.split_schema import SplitSaleCreate
        original=review();parsed=SplitCaptureReview.model_validate(original)
        native=SplitSaleCreate(contract_version='split-v2',company_id=U[2],branch_id=U[3],device_id=U[4],assignment_revision=1,currency_config_version=1,client_sale_id=U[1],expected_total='10',items=original['items'],tenders=[{**r,'applied_base':r['applied_original'],'exchange_rate_snapshot':'1'} for r in original['tenders']])
        return {'contract_version':'split-capture-v1','original_v2':native.model_dump(mode='json'),'review_input':parsed.model_dump(mode='json'),'expected_review_sha256':'a'*64,'review_expires_at':'2030-01-01T00:00:00Z'}
    async def test_capture_rejects_unknown_raw_item_tender_native_review_and_wrapper_fields(self):
        from app.sales.split_schema import SplitSaleCreate
        body=self.wrapper();SplitCapture.model_validate(body)
        for field in ('item','tender','native','review_item','wrapper'):
            changed=deepcopy(body)
            if field=='item':changed['original_v2']['items'][0]['unknown_original_part']=True
            if field=='tender':changed['original_v2']['tenders'][0]['provider_success']=True
            if field=='native':changed['original_v2']['settled']=True
            if field=='review_item':changed['review_input']['items'][0]['unknown_review_part']=True
            if field=='wrapper':changed['offline_queue_authority']=True
            with self.subTest(field=field),self.assertRaises(ValidationError):SplitCapture.model_validate(changed)
        # Unchanged legacy DTO still has its original compatibility semantics.
        native=deepcopy(body['original_v2']);native['items'][0]['legacy_ignored']=True
        self.assertNotIn('legacy_ignored',SplitSaleCreate.model_validate(native).items[0].model_dump())
    async def test_capture_enters_existing_native_lock_boundary_before_product_reads(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock,patch
        from app.sales.split_capture_review import project
        class AtNativeBoundary(RuntimeError):pass
        events=[]
        class Service:
            def __init__(self,repo):self.repo=repo
            async def create_sale(self,*args,**kwargs):events.append('native-service-entry');raise AtNativeBoundary('Existing native begin_command precedes its product loop')
        db=SimpleNamespace(new=set(),dirty=set(),deleted=set())
        actor=SimpleNamespace(pos_session=object(),permissions={'sales_process':True})
        context={'device_id':U[4],'assignment_revision':1}
        with patch('app.sales.split_capture.current',new=AsyncMock(return_value=context)),patch('app.sales.split_capture_review.SalesService',Service),patch.object(ReviewRepository,'get_product',new=AsyncMock(side_effect=RuntimeError('product lock before native entry'))) as get_product:
            with self.assertRaises(AtNativeBoundary):await project(db,actor,SplitCaptureReview.model_validate(review()))
            get_product.assert_not_awaited()
        self.assertEqual(events,['native-service-entry'])

class NegativeZeroContract(unittest.TestCase):
    def test_legacy_native_decimal_sign_and_wrapper_evidence_remain_exact(self):
        from app.sales.commands import normalized,fingerprint
        from app.sales.split_schema import SplitSaleCreate
        self.assertEqual(normalized({'discount_amount':Decimal('-0.00'),'line_discount_amount':Decimal('-0E-4'),'ordinary_zero':Decimal('0.000')}),{'discount_amount':'-0','line_discount_amount':'-0','ordinary_zero':'0'})
        body=StrictCaptureContracts().wrapper()['original_v2']
        negative=SplitSaleCreate.model_validate({**body,'discount_amount':'-0.00','sale_discount_amount':'-0E-4'})
        positive=SplitSaleCreate.model_validate({**body,'discount_amount':'0.00','sale_discount_amount':'0.0000'})
        self.assertNotEqual(fingerprint(negative),fingerprint(positive))
        self.assertNotEqual(digest(canonical(negative)),digest(canonical(positive)))
