"""Delivery notes bind original immutable operator transitions, never latest state."""
import copy,re
from decimal import Decimal,InvalidOperation
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from app.models import WorkflowCommand
from app.printing.service import digest as ownership_digest
from .documents import canonical,digest
ACTIONS={'create':'draft','pick':'picked','pack':'packed','assign':'assigned','dispatch':'dispatched','deliver':'delivered','cancel':'cancelled'}
SHA=re.compile(r'^[0-9a-f]{64}$')

def invalid():raise HTTPException(409,'Original immutable dispatch transition evidence requires review')
def quantity(value):
    try:result=Decimal(value)
    except (InvalidOperation,TypeError,ValueError):invalid()
    if not result.is_finite() or result<=0:invalid()
    return result

def validated(command,record):
    result=command.result
    action=command.kind.removeprefix('dispatch_')
    if not command.kind.startswith('dispatch_') or action not in ACTIONS or not isinstance(result,dict):invalid()
    if result.get('id')!=str(command.record_id) or result.get('company_id')!=str(command.company_id) or result.get('request_id')!=str(command.request_id) or result.get('kind')!='dispatch' or result.get('branch_id')!=str(record.branch_id) or record.id!=command.record_id or record.company_id!=command.company_id or record.kind!='dispatch':invalid()
    if result.get('state')!=ACTIONS[action] or type(result.get('version')) is not int or not 1<=result['version']<=record.version or not SHA.fullmatch(command.payload_hash or ''):invalid()
    expected_version={'create':1,'pick':2,'pack':3,'assign':4,'dispatch':5,'deliver':6}
    if action=='cancel':
        if result['version'] not in {2,3,4,5}:invalid()
    elif result['version']!=expected_version[action]:invalid()
    payload=result.get('payload',{});source=payload.get('source',{});kind=source.get('source_kind')
    if payload.get('contract_version')!='dispatch-v1' or payload.get('moves_stock') is not False or kind not in {'sale','transfer'} or payload.get('stock_owner')!='original_'+kind or source.get('branch_id')!=str(record.branch_id) or not SHA.fullmatch(source.get('command_hash','')):invalid()
    original_command=source.get('original_command',{})
    try:
        for value in [source['source_id'],original_command['request_id'],original_command['actor_id']]:UUID(value)
        if original_command.get('device_id'):UUID(original_command['device_id'])
    except (KeyError,ValueError,TypeError,AttributeError):invalid()
    if original_command.get('actor_type') not in {'user','employee'}:invalid()
    frozen={key:value for key,value in source.items() if key!='ownership_digest'}
    if source.get('ownership_digest')!=ownership_digest(frozen):invalid()
    original_lines=source.get('lines',[]);lines=payload.get('lines',[]);movements=source.get('original_movements',[])
    if not 1<=len(lines)<=100 or not 1<=len(original_lines)<=100 or not 1<=len(movements)<=200:invalid()
    by_id={line.get('line_id'):line for line in original_lines};by_movement={movement.get('id'):movement for movement in movements}
    if len(by_id)!=len(original_lines) or len(by_movement)!=len(movements):invalid()
    consumed=set();used=set()
    for movement in movements:
        try:
            q=quantity(movement['quantity']);before=Decimal(movement['before']);after=Decimal(movement['after']);movement_kind=movement['type']
            if not before.is_finite() or not after.is_finite():invalid()
            outbound=movement_kind in {'sale','variant_sale','transfer_out'}
            if movement_kind not in ({'sale','variant_sale'} if kind=='sale' else {'transfer_out','transfer_in'}) or after-before!=(-q if outbound else q):invalid()
            expected_branch=str(record.branch_id) if outbound else source.get('destination_branch_id')
            if movement['branch_id']!=expected_branch:invalid()
        except (KeyError,InvalidOperation,ValueError,TypeError):invalid()
    for line in original_lines:
        try:
            quantity(line['quantity'])
            for mid in line['movement_ids']:
                movement=by_movement[mid]
                if mid in used or (movement['product_id'],movement.get('variant_id'))!=(line['product_id'],line.get('variant_id')) or quantity(movement['quantity'])!=quantity(line['quantity']):invalid()
                used.add(mid)
            if len(line['movement_ids'])!=(1 if kind=='sale' else 2):invalid()
        except (KeyError,TypeError):invalid()
    if used!=set(by_movement):invalid()
    for line in lines:
        original=by_id.get(line.get('line_id'))
        if not original or line['line_id'] in consumed or quantity(line.get('quantity'))>quantity(original['quantity']):invalid()
        if any(line.get(key)!=original.get(key) for key in ['product_id','variant_id','name','variant_name','unit','movement_ids']):invalid()
        consumed.add(line['line_id'])
    event=payload.get('last_event',{})
    if action!='create' and (event.get('action')!=action or not event.get('recorded_at')):invalid()
    pod=payload.get('pod')
    if action=='deliver':
        if not isinstance(pod,dict) or pod.get('evidence_kind')!='operator_attestation' or pod.get('provider_confirmed') is not False or not all(pod.get(key) for key in ['receiver','note','recorded_at']):invalid()
    elif pod is not None:invalid()
    if action in {'assign','dispatch','deliver'} and not all(payload.get('assignment',{}).get(key) for key in ['driver','vehicle']):invalid()
    return copy.deepcopy(result)

async def original(service,company,request_id):
    await service.current_context(company);service.authorize(company,'dispatch_manage')
    command=(await service.db.execute(select(WorkflowCommand).where(WorkflowCommand.company_id==company,WorkflowCommand.request_id==request_id))).scalar_one_or_none()
    if not command:raise HTTPException(404,'Original dispatch transition not found')
    record=await service.record(company,command.record_id,'dispatch');proof=await service.current_context(company,record.branch_id);service.authorize(company,'dispatch_manage')
    result=validated(command,record)
    return record.branch_id,proof,command,result

async def snapshot(service,company,request_id):
    branch,proof,command,result=await original(service,company,request_id);p=result['payload'];source=p['source'];reference='DN-'+str(command.request_id);pod=p.get('pod');assignment=p.get('assignment',{})
    totals={'Business copy reference':reference,'Original dispatch record':result['id'],'Exact recorded version':str(result['version']),'Recorded transition state':result['state'],'Original event request':str(command.request_id),'Dispatch command hash':command.payload_hash,'Original source type':source['source_kind'],'Original source reference':source.get('reference') or 'Not retained','Original source ID':source['source_id'],'Original stock owner':p['stock_owner'],'Ownership digest':source['ownership_digest'],'Stock movement by this note':'None','Provider delivery confirmed':'No','Recorded driver label':assignment.get('driver') or 'Not recorded at this event','Recorded vehicle label':assignment.get('vehicle') or 'Not recorded at this event'}
    if pod:totals.update({'Evidence kind':'Operator attestation only','Operator-recorded receiver':pod['receiver'],'Operator-recorded delivery note':pod['note'],'Attestation recorded at':pod['recorded_at']})
    else:totals['Delivery evidence']='No delivered operator attestation in this selected event'
    rows=[{'name':line['name']+(' / '+line['variant_name'] if line.get('variant_name') else ''),'quantity':line['quantity']+' '+line['unit'],'amount':'Original line '+line['line_id']+'; stock movements '+', '.join(line['movement_ids'])} for line in p['lines']]
    return branch,{'title':'Delivery note — recorded '+result['state'],'identity':reference,'source_id':str(command.request_id),'notice':'IMMUTABLE OPERATOR EVENT COPY. Assignment or this note does not establish delivery. A delivered event records operator attestation only, not provider/tracking confirmation. This copy creates no stock, sale, payment, fulfillment transition or payout. Later events never rewrite this selected event.','rows':rows,'totals':totals,'dispatch_transition_snapshot':result,'dispatch_result_digest':digest(canonical(result)),'original_dispatch_command_hash':command.payload_hash}
