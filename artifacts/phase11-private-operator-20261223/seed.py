"""Create synthetic operator records through normal APIs; no financial posting."""
from pathlib import Path
import json,urllib.request,urllib.error,ssl,uuid,hashlib,os
out=Path(__file__).resolve().parent;s=json.loads((out/'environment.json').read_text());root=Path(s['root']);private=root/'private';login=json.loads((private/'login.json').read_text());context=ssl.create_default_context(cafile=str(root/'staging-ca.pem'));base='https://localhost:18443/api'
def call(path,body=None,token=None):
 headers={'Content-Type':'application/json','Origin':'https://localhost:18443'}
 if token:headers['Authorization']='Bearer '+token
 request=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
 try:
  with urllib.request.urlopen(request,context=context,timeout=30) as r:return json.loads(r.read())
 except urllib.error.HTTPError as e:
  # Private diagnostics may contain only API detail, never request bodies/passwords/tokens.
  raw=e.read();(private/'seed-error.json').write_bytes(raw);raise RuntimeError(f'Synthetic seed failed HTTP{e.code} at {path}; private diagnostics retained') from None
assert not (private/'fixture.json').exists(),'Existing fixture preserved; do not reseed'
body={'owner_name':'Synthetic Operator','owner_pin':login['owner_pin'],'business_name':'PHASE11 SYNTHETIC OPERATOR ONLY','business_type':'Retail','country':'Zimbabwe','phone':'0000000000','email':login['owner_email'],'password':login['owner_password'],'confirm_password':login['owner_password'],'base_currency_code':'USD','base_currency_symbol':'$','base_currency_decimal_places':2}
registered=call('/auth/register',body);company=registered['company']['id'];branch=registered['branch']['id'];token=registered['token']
fixture={'company_id':company,'branch_id':branch,'owner_user_id':registered['user']['id'],'owner_employee_id':registered['employee']['id'],'products':[],'source_commit':s['source_commit'],'synthetic_only':True}
for index in range(3):
 product=call('/products',{'company_id':company,'branch_id':branch,'create_request_key':str(uuid.uuid4()),'name':['Operator test item','Second count item','Explicit-zero count item'][index],'sku':'OPERATOR-'+str(index+1),'barcode':'P11-OP-'+str(index+1),'product_type':'standard','unit':'each','track_inventory':True,'selling_price':'12.00','cost_price':'3.00','stock_qty':'100','tax_rate':'0','tax_exempt':False},token);fixture['products'].append(product['id'])
template=call('/inventory/workflows/templates',{'company_id':company,'request_id':str(uuid.uuid4()),'branch_id':branch,'paper':'A4','blocks':[{'kind':'title','text':'Synthetic operator count sheet'},{'kind':'items'},{'kind':'totals'}]},token);fixture['template_id']=template['id']
count=call('/inventory/workflows/counts',{'company_id':company,'request_id':str(uuid.uuid4()),'branch_id':branch,'scope':'full','product_ids':[]},token);fixture['count_id']=count['id']
document=call('/inventory/workflows/documents',{'company_id':company,'request_id':str(uuid.uuid4()),'template_id':template['id'],'source_kind':'count_sheet','source_id':count['id']},token);fixture['document_id']=document['id']
output=call('/inventory/workflows/outputs',{'company_id':company,'request_id':str(uuid.uuid4()),'document_id':document['id'],'format':'pdf'},token);fixture['output_id']=output['id'];fixture['output_digest']=output['payload']['content_digest']
(private/'fixture.json').write_text(json.dumps(fixture,indent=2)+'\n');(private/'fixture.json').chmod(0o600)
# Only fixture identifiers and byte hashes enter ordinary evidence, never login tokens.
(out/'fixture-result.json').write_text(json.dumps(fixture,indent=2)+'\n')
text='PRIVATE SYNTHETIC PHASE11 OPERATOR ENVIRONMENT\n'+root.name+'\n\nBackoffice: https://localhost:18443/\nPOS: https://localhost:18443/pos/\nOwner email: '+login['owner_email']+'\nOwner password: '+login['owner_password']+'\nPOS PIN: '+login['owner_pin']+'\n\nReviewer email: '+login['reviewer_email']+'\nReviewer password: '+login['reviewer_password']+'\n\nSynthetic data only. Financial/provider operations and real recipient sends are blocked.\n'
(private/'operator-login.txt').write_text(text);(private/'operator-login.txt').chmod(0o600)
print('Synthetic owner/products/count/template/original PDF created via normal private APIs; no sale or financial post',flush=True)
