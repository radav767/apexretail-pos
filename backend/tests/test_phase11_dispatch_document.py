"""Historical operator-event proof only; never inferred from latest projection."""
import copy,unittest
from types import SimpleNamespace as N
from uuid import uuid4
from fastapi import HTTPException
from app.printing.service import digest
from app.workflows.dispatch_presentation import validated
class DispatchDocumentProofTests(unittest.TestCase):
    def setUp(self):
        self.company,self.branch,self.record_id,self.request_id,self.source_id,self.item,self.product,self.movement=[uuid4() for _ in range(8)]
        line={'line_id':str(self.item),'product_id':str(self.product),'variant_id':None,'name':'Café Ω','variant_name':None,'quantity':'2','unit':'each','movement_ids':[str(self.movement)]}
        source={'source_kind':'sale','source_id':str(self.source_id),'reference':'SYN-ORIGINAL','branch_id':str(self.branch),'command_hash':'a'*64,'original_command':{'request_id':str(uuid4()),'actor_type':'user','actor_id':str(uuid4()),'device_id':None,'assignment_revision':None},'lines':[line],'original_movements':[{'id':str(self.movement),'branch_id':str(self.branch),'product_id':str(self.product),'variant_id':None,'type':'sale','quantity':'2','before':'5','after':'3','reference':'SYN-ORIGINAL'}]};source['ownership_digest']=digest(source)
        result={'id':str(self.record_id),'company_id':str(self.company),'branch_id':str(self.branch),'kind':'dispatch','state':'draft','version':1,'request_id':str(self.request_id),'payload':{'contract_version':'dispatch-v1','source':source,'lines':[dict(line,quantity='1')],'stock_owner':'original_sale','moves_stock':False,'notes':'Synthetic original'}}
        self.command=N(request_id=self.request_id,record_id=self.record_id,company_id=self.company,kind='dispatch_create',payload_hash='b'*64,result=result);self.record=N(id=self.record_id,company_id=self.company,branch_id=self.branch,kind='dispatch',version=6,state='delivered',payload={'pod':{'receiver':'Later projection receiver'}})
    def test_original_draft_never_adopts_later_delivered_projection_or_MUTATES_source(self):
        before=copy.deepcopy(self.command.result);result=validated(self.command,self.record);self.assertEqual(result,before);self.assertEqual(result['state'],'draft');self.assertNotIn('pod',result['payload']);result['payload']['notes']='changed caller';self.assertEqual(self.command.result,before)
    def test_delivered_needs_exact_command_kind_state_and_explicit_operator_POD(self):
        self.command.kind='dispatch_deliver';r=self.command.result;r['state']='delivered';r['version']=6;r['payload']['last_event']={'action':'deliver','recorded_at':'2026-12-06T08:00:00+00:00'};r['payload']['assignment']={'driver':'Synthetic driver label','vehicle':'Synthetic vehicle label'};r['payload']['pod']={'receiver':'Synthetic receiver','note':'Operator assertion only','recorded_at':'2026-12-06T08:00:00+00:00','evidence_kind':'operator_attestation','provider_confirmed':False}
        result=validated(self.command,self.record);self.assertFalse(result['payload']['pod']['provider_confirmed']);self.assertEqual(result['payload']['pod']['evidence_kind'],'operator_attestation')
        for field,value in [('evidence_kind','provider_delivered'),('provider_confirmed',True),('receiver','')]:
            old=r['payload']['pod'][field];r['payload']['pod'][field]=value
            with self.subTest(field=field),self.assertRaises(HTTPException):validated(self.command,self.record)
            r['payload']['pod'][field]=old
    def test_wrong_tenant_branch_command_version_and_stock_owner_are_unavailable(self):
        for field,value in [('company_id',str(uuid4())),('branch_id',str(uuid4())),('id',str(uuid4())),('request_id',str(uuid4())),('version',7),('state','delivered')]:
            old=self.command.result[field];self.command.result[field]=value
            with self.subTest(field=field),self.assertRaises(HTTPException):validated(self.command,self.record)
            self.command.result[field]=old
        for field,value in [('moves_stock',True),('stock_owner','new_dispatch'),('contract_version','invented')]:
            old=self.command.result['payload'][field];self.command.result['payload'][field]=value
            with self.subTest(field=field),self.assertRaises(HTTPException):validated(self.command,self.record)
            self.command.result['payload'][field]=old
    def test_ownership_hash_original_positions_and_cumulative_capacity_cannot_be_guessed(self):
        source=self.command.result['payload']['source'];source['ownership_digest']='0'*64
        with self.assertRaises(HTTPException):validated(self.command,self.record)
        source['ownership_digest']=digest({k:v for k,v in source.items() if k!='ownership_digest'});line=self.command.result['payload']['lines'][0]
        for field,value in [('quantity','2.001'),('quantity','NaN'),('product_id',str(uuid4())),('name','Current changed catalog'),('unit','box'),('movement_ids',[str(uuid4())])]:
            old=line[field];line[field]=value
            with self.subTest(field=field),self.assertRaises(HTTPException):validated(self.command,self.record)
            line[field]=old
        self.command.result['payload']['lines'].append(dict(line))
        with self.assertRaises(HTTPException):validated(self.command,self.record)

    def test_self_consistent_hash_cannot_expand_original_stock_capacity_or_forge_event_revision(self):
        source=self.command.result['payload']['source'];source['original_movements'][0].update(quantity='1',after='4');source['ownership_digest']=digest({k:v for k,v in source.items() if k!='ownership_digest'})
        with self.assertRaises(HTTPException):validated(self.command,self.record)
        source['original_movements'][0].update(quantity='2',after='3');source['ownership_digest']=digest({k:v for k,v in source.items() if k!='ownership_digest'});self.command.result['version']=2
        with self.assertRaises(HTTPException):validated(self.command,self.record)
