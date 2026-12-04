"""Original G lifecycle/allocation boundaries, no provider or stock writer."""
import unittest
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.dispatch.schema import Create,Transition,Position
from app.dispatch.domain import advance,allocation

class DispatchDomainTests(unittest.TestCase):
    def command(self,action,**kw):return Transition(contract_version='dispatch-v1',company_id=uuid4(),request_id=uuid4(),version=1,action=action,**kw)
    def test_only_ordered_operator_flow_can_deliver_and_delivery_is_immutable(self):
        state='draft';payload={'moves_stock':False,'source':{'ownership_digest':'frozen'}}
        for action in ['pick','pack','assign','dispatch','deliver']:
            data=self.command(action,driver='Operator driver',vehicle='Operator vehicle',receiver='Synthetic receiver',proof_note='Operator witnessed receipt')
            state,payload=advance(state,payload,data,'2026-12-04T00:00:00Z')
        self.assertEqual(state,'delivered');self.assertFalse(payload['moves_stock']);self.assertEqual(payload['source']['ownership_digest'],'frozen');self.assertFalse(payload['pod']['provider_confirmed'])
        for action in ['pick','pack','assign','dispatch','deliver','cancel']:
            with self.assertRaises(HTTPException):advance(state,payload,self.command(action,notes='Cannot reopen'),'later')
    def test_skipped_states_missing_assignment_or_pod_cannot_fabricate_success(self):
        for state,action in [('draft','dispatch'),('packed','assign'),('dispatched','deliver'),('assigned','cancel')]:
            with self.assertRaises(HTTPException):advance(state,{},self.command(action),'now')
        for state in ['draft','picked','packed','assigned']:
            result,payload=advance(state,{},self.command('cancel',notes='Operator reviewed'),'now');self.assertEqual(result,'cancelled')
    def test_cumulative_fractional_capacity_cancel_release_and_final_capacity(self):
        id=uuid4();source={'lines':[{'line_id':str(id),'quantity':'1.003','name':'Original unit'}]}
        delivered=SimpleNamespace(state='delivered',payload={'lines':[{'line_id':str(id),'quantity':'0.501'}]})
        cancelled=SimpleNamespace(state='cancelled',payload={'lines':[{'line_id':str(id),'quantity':'99'}]})
        result=allocation(source,[Position(line_id=id,quantity='0.502')],[delivered,cancelled]);self.assertEqual(result[0]['name'],'Original unit')
        with self.assertRaises(HTTPException):allocation(source,[Position(line_id=id,quantity='0.503')],[delivered])
        with self.assertRaises(HTTPException):allocation(source,[Position(line_id=uuid4(),quantity='0.1')],[])
        self.assertEqual(source['lines'][0]['quantity'],'1.003')
    def test_strict_input_rejects_duplicate_negative_precision_unknown_and_control(self):
        id=uuid4();base=dict(contract_version='dispatch-v1',company_id=uuid4(),request_id=uuid4(),source_kind='sale',source_id=uuid4(),branch_id=uuid4())
        for lines in [[dict(line_id=id,quantity='1')]*2,[dict(line_id=id,quantity='0')],[dict(line_id=id,quantity='0.0001')]]:
            with self.assertRaises(ValidationError):Create(**base,lines=lines)
        with self.assertRaises(ValidationError):self.command('deliver',receiver='A\x00B')
        with self.assertRaises(ValidationError):Transition(**self.command('pick').model_dump(),paid=True)
