"""Original financial/stock evidence validation; no inferred historical values."""
import unittest
from types import SimpleNamespace as N
from decimal import Decimal as D
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.workflows.presentation_sources import validate_financials,validate_movements,number
from app.workflows.presentation_schema import PresentationInput
class BusinessEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.sale=N(company_id=uuid4(),branch_id=uuid4(),base_currency_code='USD',total_amount=D('10'),subtotal_amount=D('9'),tax_amount=D('1'),tax_inclusive=False,discount_amount=D('1'),sale_discount_amount=D(0),receipt_number='Synthetic original')
        self.item=N(product_id=uuid4(),variant_id=None,variant_name_snapshot=None,quantity=D(1),tax_rate_snapshot=D('11.1111'),tax_exempt_snapshot=False,tax_amount=D(1),selling_unit='crate',product_name='Original frozen item',line_total=D(9),line_discount_amount=D(1))
        self.movement=N(id=uuid4(),company_id=self.sale.company_id,branch_id=self.sale.branch_id,product_id=self.item.product_id,variant_id=None,movement_type='sale',quantity=D(2),before_qty=D(10),after_qty=D(8),reference=self.sale.receipt_number)
    def test_unknown_legacy_tax_discount_and_ambiguous_positions_never_become_zero(self):
        validate_financials(self.sale,[self.item],refund=False)
        for target,field,value in [(self.sale,'discount_amount',None),(self.item,'line_discount_amount',None),(self.item,'tax_amount',None),(self.item,'tax_exempt_snapshot',None),(self.sale,'total_amount',D('11')),(self.item,'quantity',D(0))]:
            with self.subTest(field=field):
                old=getattr(target,field);setattr(target,field,value)
                with self.assertRaises(HTTPException):validate_financials(self.sale,[self.item],refund=False)
                setattr(target,field,old)
        with self.assertRaises(HTTPException):validate_financials(self.sale,[self.item,self.item],refund=False)
        for value in [None,'NaN','Infinity','-Infinity']:
            with self.assertRaises(HTTPException):number(value)
    def test_custom_entered_units_are_not_reconstructed_from_current_catalog(self):
        proof=validate_movements(self.sale,[self.item],[self.movement],refund=False);self.assertEqual(proof[0]['quantity'],'2');self.assertEqual(self.item.quantity,1);self.assertEqual(self.item.selling_unit,'crate')
        for field,value in [('after_qty',D(9)),('branch_id',uuid4()),('movement_type','refund'),('reference','Another source'),('quantity',D(0))]:
            old=getattr(self.movement,field);setattr(self.movement,field,value)
            with self.subTest(field=field),self.assertRaises(HTTPException):validate_movements(self.sale,[self.item],[self.movement],refund=False)
            setattr(self.movement,field,old)
        with self.assertRaises(HTTPException):validate_movements(self.sale,[self.item],[self.movement,self.movement],refund=False)
    def test_separate_contract_and_purpose_source_pairs(self):
        body={'company_id':uuid4(),'request_id':uuid4(),'contract_version':'business-document-copy-v1','purpose':'customer_invoice_copy','source_kind':'sale','source_id':uuid4(),'template_id':uuid4()};self.assertEqual(PresentationInput(**body).source_kind,'sale')
        for values in [{'contract_version':'legacy'},{'source_kind':'refund'},{'html':'<script>'},{'number':'official-invoice'}]:
            with self.subTest(values=values),self.assertRaises(ValidationError):PresentationInput(**{**body,**values})
