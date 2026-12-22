import React from 'react';
import {createRoot} from 'react-dom/client';
import StockWorkflowPanel from './src/pages/StockWorkflowPanel';
import {api} from './src/api/client';
const C='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222',A='33333333-3333-4333-8333-333333333333',K='55555555-5555-4555-8555-555555555555',T='66666666-6666-4666-8666-666666666666',D='77777777-7777-4777-8777-777777777777',O='88888888-8888-4888-8888-888888888888';
const ids={C,B,A,K,T,D,O,pendingKey:`apexretail_workflow_pending_v1:${C}:${B}:${A}`};const calls:any[]=[];
Object.assign(window,{fixtureCalls:calls,fixtureIds:ids});sessionStorage.setItem('backoffice_user_id',A);sessionStorage.setItem('backoffice_company_id',C);sessionStorage.setItem('backoffice_token','ordinary-count-fixture');
const stored=JSON.parse(sessionStorage.getItem('ordinary_count_fixture_state')||'null');
const rows=Array.from({length:105},(_,i)=>({key:'position:'+i,product_id:`90000000-0000-4000-8000-${String(i).padStart(12,'0')}`,variant_id:null,batch_id:null,name:'Frozen product '+i,unit:'each',kind:i===102?'lot':'position',lot_code:i===102?'LOT-B':i===101?'LOT-A':undefined,baseline:'10',measured:i===80?null:'10',variance:null,blocked:false,read_only:false}));
rows[101].name='Variant with two lots';rows[102].name='Variant with two lots';
const state=stored||{count:{id:K,company_id:C,branch_id:B,kind:'count',state:'counting',version:1,payload:{scope:'full',category_id:null,product_ids:[],opened_at:'2026-12-22T10:00:00Z',rows}},documents:[],outputs:[],commands:{},cutoffConflict:false};
function persist(){sessionStorage.setItem('ordinary_count_fixture_state',JSON.stringify(state))}persist();Object.assign(window,{fixtureState:state});
const pdf=new TextEncoder().encode('%PDF-original-count-sheet-fixture');const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',pdf))).map(n=>n.toString(16).padStart(2,'0')).join('');
function view(kind:string){if(kind==='count')return [{...state.count,payload:{scope:state.count.payload.scope,entered:state.count.payload.rows.filter((r:any)=>r.measured!==null).length,positions:state.count.payload.rows.length}}];if(kind==='template')return [{id:T,company_id:C,branch_id:B,kind:'template',payload:{document_version:1,paper:'A4'}}];if(kind==='document')return state.documents.map((d:any)=>({...d,payload:{source_id:d.payload.source_id,source_kind:d.payload.source_kind,template_id:T,content_digest:digested}}));if(kind==='document_output')return state.outputs;return []}
const digested='0'.repeat(64);let lastResult:any=null;
api.defaults.adapter=async config=>{
 const path=config.url!.split('?')[0],params=config.params||{},method=config.method,body=typeof config.data==='string'?JSON.parse(config.data):config.data;calls.push({method,path,params,body});let data:any=[];
 if(method==='get'){
  if(path===`/products/categories/${C}`)data=[{id:'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',name:'Storage category'}];
  else if(path===`/inventory/workflows/capabilities/${C}/current`)data={actor_id:A,count:true,approve_count:true,templates:true};
  else if(path===`/inventory/workflows/${C}`)data=view(params.kind);
  else if(path===`/inventory/workflows/${C}/${K}`)data=structuredClone(state.count);
  else if(path===`/inventory/workflows/${C}/${D}`)data=state.documents.find((d:any)=>d.id===D);
  else if(path===`/inventory/workflows/${C}/${O}`)data=state.outputs.find((d:any)=>d.id===O);
  else if(path.endsWith('/history'))data=[];
  else if(path.endsWith('/html'))data=state.documents.find((d:any)=>d.id===D)?.payload.html;
  else if(path.endsWith('/download'))data=new Blob([pdf],{type:'application/pdf'});
  else if(path.includes('/count-workspace/scan/')){
   const matches=params.code==='REPEAT80'?[state.count.payload.rows[80]]:params.code==='TWOLOTS'?[state.count.payload.rows[101],state.count.payload.rows[102]]:[];
   data={count_id:K,count_version:state.count.version,matches,requires_position_choice:matches.length!==1,measures_nothing:true,changes_stock:false};
  }
  else if(path.includes('/count-workspace/catalog/'))data={selection_contract:'count-scope-selection-v1',purpose:'count_scope',items:[{id:rows[80].product_id,name:'Inactive physical product',sku:'INACTIVE80',barcode:'REPEAT80',unit:'each',selling_price:null,branch_stock_qty:'10'}],page:1,total:1,total_pages:1};
  else if(path.startsWith('/settings/preferences/'))data={effective:{selector_view:'table',tool_color_scheme:'light'}};
  else if(path.startsWith('/inventory/workflows/document-mail/'))data=path.includes('/capabilities/')?{smtp_configured:false}:[];
  return {data,status:200,statusText:'OK',config,headers:{}};
 }
 if(path.includes('/commands/')&&path.endsWith('/cancel')){data={request_id:body.request_id,company_id:C,actor_id:A,status:'cancelled'};return {data,status:200,statusText:'OK',config,headers:{}}}
 if(state.commands[body.request_id])return {data:state.commands[body.request_id],status:200,statusText:'OK',config,headers:{}};
 if(path.endsWith('/counts')){state.count={...state.count,state:'draft',version:1,payload:{...state.count.payload,scope:body.scope,category_id:body.category_id,product_ids:body.product_ids,rows:body.scope==='partial'?state.count.payload.rows.filter((r:any)=>body.product_ids.includes(r.product_id)):state.count.payload.rows}};data=structuredClone(state.count)}
 else if(path.endsWith('/measure')){for(const entry of body.measurements)state.count.payload.rows.find((r:any)=>r.key===entry.key).measured=entry.quantity;state.count.version++;state.count.state='counting';data=structuredClone(state.count)}
 else if(path.endsWith('/submit')){state.count.version++;state.count.state='submitted';for(const row of state.count.payload.rows)row.variance=String(Number(row.measured)-Number(row.baseline));data=structuredClone(state.count)}
 else if(path.endsWith('/approve')){if((window as any).cutoffConflict){throw Object.assign(Error('Stock cutoff changed'),{response:{status:409,data:{detail:'Stock movement cutoff changed; explicitly recount'}}})}state.count.version++;state.count.state='approved';data=structuredClone(state.count)}
 else if(path.endsWith('/recount')){state.count.version++;state.count.state='draft';state.count.payload.rows=state.count.payload.rows.map((r:any)=>({...r,measured:null,variance:null}));data=structuredClone(state.count)}
 else if(path.endsWith('/reject')){state.count.version++;state.count.state='rejected';data=structuredClone(state.count)}
 else if(path.endsWith('/documents')){data={id:D,company_id:C,branch_id:B,kind:'document',state:'saved',version:1,payload:{source_kind:'count_sheet',source_id:K,template_id:T,content_digest:digested,html:`<h1>Original count sheet version ${state.count.version}</h1>`}};state.documents=[data]}
 else if(path.endsWith('/outputs')){data={id:O,company_id:C,branch_id:B,kind:'document_output',state:'generated',version:1,payload:{source_kind:'count_sheet',document_id:D,format:'pdf',content_digest:digest,content_type:'application/pdf',size_bytes:pdf.length}};state.outputs=[data]}
 else throw Error('Unexpected fixture mutation: '+path);
 data={...data,request_id:body.request_id};state.commands[body.request_id]=data;lastResult=data;persist();
 if((window as any).loseNext===path){(window as any).loseNext=null;throw Error('Synthetic response lost after commit')}
 return {data,status:200,statusText:'OK',config,headers:{}};
};
Object.assign(window,{fixtureLastResult:()=>lastResult});
createRoot(document.getElementById('root')!).render(<StockWorkflowPanel companyId={C} branchId={B}/>);
