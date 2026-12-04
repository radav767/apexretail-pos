"""Bounded local operator assertions, never tracking/provider/payment confirmation."""
from copy import deepcopy
from decimal import Decimal
from fastapi import HTTPException

ACTIVE_STATES={'draft','picked','packed','assigned','dispatched','delivered'}
NEXT={'pick':('draft','picked'),'pack':('picked','packed'),'assign':('packed','assigned'),'dispatch':('assigned','dispatched'),'deliver':('dispatched','delivered')}

def advance(state,payload,data,at):
    result=deepcopy(payload)
    if data.action=='cancel':
        if state not in {'draft','picked','packed','assigned'}:raise HTTPException(409,'Only an undispatched allocation can be cancelled; delivery requires reviewed return handling')
        if not data.notes:raise HTTPException(422,'Cancellation reason is required')
        new='cancelled'
    else:
        before,new=NEXT[data.action]
        if state!=before:raise HTTPException(409,'Dispatch changed; reload the current state')
        if data.action=='assign':
            if not data.driver or not data.vehicle:raise HTTPException(422,'Operator driver and vehicle labels are required')
            result['assignment']={'driver':data.driver,'vehicle':data.vehicle}
        if data.action=='deliver':
            if not data.receiver or not data.proof_note:raise HTTPException(422,'Operator receiver and proof-of-delivery note are required')
            result['pod']={'receiver':data.receiver,'note':data.proof_note,'recorded_at':at,'evidence_kind':'operator_attestation','provider_confirmed':False}
    result['last_event']={'action':data.action,'notes':data.notes,'recorded_at':at}
    return new,result

def allocation(source,requested,other):
    by_id={line['line_id']:line for line in source['lines']}
    allocated={key:Decimal('0') for key in by_id}
    for record in other:
        if record.state in ACTIVE_STATES:
            for line in record.payload['lines']:
                if line['line_id'] not in allocated:raise HTTPException(409,'Historical source allocation requires reconciliation')
                allocated[line['line_id']]+=Decimal(line['quantity'])
    result=[]
    for line in requested:
        original=by_id.get(str(line.line_id))
        if not original:raise HTTPException(409,'Choose an original posted source position')
        if line.quantity+allocated[str(line.line_id)]>Decimal(original['quantity']):raise HTTPException(409,'Original source quantity already allocated')
        result.append({**original,'quantity':str(line.quantity)})
    return result
