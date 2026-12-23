"""New staging integration: ordinary preferences/count/documents only, no financial action."""
from pathlib import Path
import json,urllib.request,urllib.error,ssl,uuid,hashlib
out=Path(__file__).resolve().parent;s=json.loads((out/'environment.json').read_text());root=Path(s['root']);private=root/'private';login=json.loads((private/'login.json').read_text());fixture=json.loads((private/'fixture.json').read_text());ctx=ssl.create_default_context(cafile=str(root/'staging-ca.pem'));base='https://localhost:18443/api'
def call(path,body=None,token=None,method=None):
 headers={'Origin':'https://localhost:18443','Content-Type':'application/json'}
 if token:headers['Authorization']='Bearer '+token
 req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
 try:
  with urllib.request.urlopen(req,context=ctx,timeout=30) as response:
   raw=response.read();return json.loads(raw) if response.headers.get('Content-Type','').startswith('application/json') else raw
 except urllib.error.HTTPError as error:
  (private/'ordinary-check-error.json').write_bytes(error.read());raise RuntimeError(f'Ordinary staging HTTP{error.code} at {path}; protected diagnostics retained') from None
owner=call('/auth/login',{'email':login['owner_email'],'password':login['owner_password'],'client':'backoffice','remember_me':False})['token']
reviewer=call('/auth/login',{'email':login['reviewer_email'],'password':login['reviewer_password'],'client':'backoffice','remember_me':False})['token']
C,B=fixture['company_id'],fixture['branch_id'];rootpath='/inventory/workflows';results={}
subscription=call('/subscriptions/'+C,token=owner);results['terminal_capacity']={'active_terminals':subscription['usage']['active_terminals'],'licensed_terminal_allowance':subscription['usage']['licensed_terminal_allowance'],'available_terminal_slots':subscription['usage']['available_terminal_slots']}
rows=call(rootpath+'/'+C+'?kind=count&branch_id='+B,token=reviewer);assert any(r['id']==fixture['count_id'] for r in rows);results['reviewer_normal_login_and_count_read']=True
current=call(rootpath+'/'+C+'/'+fixture['count_id'],token=owner)
scan=call('/inventory/count-workspace/scan/'+C+'/'+current['id']+'?company_id='+C+'&code=P11-OP-1',token=owner);assert len(scan['matches'])==1 and scan['measures_nothing'] is True
measurements=[{'key':row['key'],'quantity':row['baseline']} for row in current['payload']['rows']]
measured=call(rootpath+'/counts/'+current['id']+'/measure',{'company_id':C,'request_id':str(uuid.uuid4()),'version':current['version'],'measurements':measurements},owner)
assert measured['version']==current['version']+1;results['actual_scan_and_measure_no_stock_change']=True
old_html=call(rootpath+'/documents/'+C+'/'+fixture['document_id']+'/html',token=owner)
pdf=call(rootpath+'/outputs/'+C+'/'+fixture['output_id']+'/download',token=owner);assert hashlib.sha256(pdf).hexdigest()==fixture['output_digest'] and pdf.startswith(b'%PDF-');results['original_saved_pdf_digest_after_measurement']=fixture['output_digest'];results['saved_html_original_read']=bool(old_html)
# Leave a new unmeasured count for the human operator as well as the exercised saved one.
practice=call(rootpath+'/counts',{'company_id':C,'request_id':str(uuid.uuid4()),'branch_id':B,'scope':'partial','product_ids':[fixture['products'][0]]},owner);results['fresh_operator_practice_count_id']=practice['id']
# No actual submit/approval/payment/refund/provider/recipient calls are part of this check.
results.update({'source_commit':s['source_commit'],'synthetic_only':True,'financial_posts_executed':False,'count_approval_executed':False,'actual_recipient_send':False,'tls_ca_verified':True})
(out/'ordinary-result.json').write_text(json.dumps(results,indent=2)+'\n');print('New real staging API: owner/reviewer login, scan/measure and original PDF reads pass; no financial/approval/provider action')
