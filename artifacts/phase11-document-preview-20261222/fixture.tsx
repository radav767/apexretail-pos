import React, {useState} from 'react';
import {createRoot} from 'react-dom/client';
import ProductsPage from './src/pages/ProductsPage';
import StockWorkflowPanel from './src/pages/StockWorkflowPanel';
import SettingsPage from './src/pages/SettingsPage';
import BusinessDocumentPanel from './src/documentDesign/BusinessDocumentPanel';
import DocumentMailPanel from './src/documentSharing/DocumentMailPanel';
import DocumentSharePanel from './src/documentSharing/DocumentSharePanel';
import {api} from './src/api/client';
import {CustomerDisplayView} from '../pos-web/src/presentation/CustomerDisplay';
import '../pos-web/src/presentation/selling.css';

const company='11111111-1111-4111-8111-111111111111',branch='22222222-2222-4222-8222-222222222222',actor='33333333-3333-4333-8333-333333333333';
const outputId='44444444-4444-4444-8444-444444444444',docId='55555555-5555-4555-8555-555555555555',consentId='66666666-6666-4666-8666-666666666666',jobId='77777777-7777-4777-8777-777777777777';
const secondDocId='99999999-9999-4999-8999-999999999999';
const pendingKey=`apexretail_workflow_pending_v1:${company}:${branch}:${actor}`;
const calls:any[]=[];Object.assign(window,{fixtureCalls:calls,fixtureIds:{company,branch,actor,outputId,docId,consentId,jobId,pendingKey}});
sessionStorage.setItem('backoffice_user_id',actor);sessionStorage.setItem('backoffice_company_id',company);sessionStorage.setItem('backoffice_token','synthetic-local-fixture');
if(new URLSearchParams(location.search).has('pending'))sessionStorage.setItem(pendingKey,JSON.stringify({method:'post',path:'/inventory/workflows/templates',body:{company_id:company,request_id:'88888888-8888-4888-8888-888888888888',blocks:[{kind:'title',text:'Retained exact draft'}]}}));
const pdf=new TextEncoder().encode('%PDF-local-ordinary-UI-fixture');
const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',pdf))).map(n=>n.toString(16).padStart(2,'0')).join('');
const output={id:outputId,company_id:company,branch_id:branch,kind:'document_output',state:'saved',version:1,payload:{document_id:docId,format:'pdf',content_type:'application/pdf',content_digest:digest,size_bytes:pdf.length}};
const consent={id:consentId,company_id:company,branch_id:branch,kind:'delivery_mail_consent',state:'granted',version:1,recipient_display:'fixture@example.invalid',payload:{}};
const job={id:jobId,state:'uncertain',version:1,payload:{output_id:outputId,consent_id:consentId},submission:{attempt_count:1,last_outcome:'unknown',submitted_at:null}};
const products=Array.from({length:70},(_,i)=>({id:`90000000-0000-4000-8000-${String(i).padStart(12,'0')}`,company_id:company,category_id:null,name:`Product ${String(i).padStart(2,'0')}`,sku:`SKU${i}`,barcode:`BAR${i}`,product_type:'standard',unit:'each',purchase_unit:'case',units_per_purchase:'12',selling_price:'3.2500',cost_price:null,stock_qty:'8',reorder_level:'0',active:i<60,track_inventory:true,branch_stock_qty:'8',category_name:'General'}));
api.defaults.adapter=async config=>{
 const url=new URL(config.url!,location.origin),path=url.pathname,params={...Object.fromEntries(url.searchParams),...config.params};calls.push({method:config.method,path,params,body:config.data});let data:any=[];
 if(config.method!=='get')throw Error('Fixture forbids HTTP mutations');
 if(path.startsWith('/subscriptions/'))data={billing_options:[],available_plans:[],current:{plan:null,display_status:'active',status:'active',snapshot:{writes_allowed:true}},usage:{active_terminals:0}};
 else if(path===`/products/${company}`)data=products;
 else if(path===`/inventory/branches/${company}`)data=[{id:branch,name:'Main branch'}];
 else if(path.endsWith('/selection')){const status=params.status||'active';let rows=products.filter(p=>status==='all'||p.active===(status!=='inactive'));if(params.selected_id)rows=rows.filter(p=>p.id===params.selected_id);if(params.search)rows=rows.filter(p=>[p.name,p.sku,p.barcode].some(s=>s.toLowerCase().includes(params.search.toLowerCase())));const page=Number(params.page||1),size=Number(params.page_size||25);data={items:rows.slice((page-1)*size,page*size),page,total:rows.length,total_pages:Math.ceil(rows.length/size),selection_contract:params.purpose==='management'?'product-selection-management-v1':'product-selection-v2',purpose:params.purpose,status};}
 else if(path.startsWith('/settings/preferences/'))data={effective:{selector_view:'table',tool_color_scheme:'light'}};
 else if(path.endsWith(`/capabilities/${company}/current`))data={actor_id:actor,templates:true};
 else if(path.endsWith(`/document-mail/capabilities/${company}`))data={smtp_configured:true};
 else if(path.endsWith(`/document-mail/consents/${company}`))data=[consent];
 else if(path.endsWith(`/document-mail/outbox/${company}`))data=[job];
 else if(path.endsWith('/events'))data=[{id:'event-1',attempt:1,state:'uncertain',reason:'Connection ended before outcome',created_at:'2026-12-22T10:00:00Z'}];
 else if(path.endsWith('/download'))data=new Blob([pdf],{type:'application/pdf'});
 else if(path.startsWith(`/inventory/workflows/documents/${company}/`)&&path.endsWith('/html')){if((window as any).failPreview)throw Error('Synthetic read failure');const html=path.includes(docId)?'<h1>Original sale document</h1>':'<h1>Original quotation document</h1>';if((window as any).holdPreview&&path.includes(docId))return await new Promise(resolve=>{(window as any).releasePreview=()=>resolve({data:html,status:200,statusText:'OK',config,headers:{}})});data=html;}
 else if(path===`/inventory/workflows/${company}/${docId}`||path===`/inventory/workflows/${company}/${secondDocId}`)data={id:path.endsWith(docId)?docId:secondDocId,company_id:company,branch_id:branch,kind:'document',state:'saved',version:1,payload:{source_kind:path.endsWith(docId)?'sale':'quotation'}};
 else if(path===`/inventory/workflows/${company}`)data=params.kind==='document_output'?[output]:params.kind==='document'?[{id:docId,payload:{source_kind:'sale'},kind:'document'},{id:secondDocId,payload:{source_kind:'quotation'},kind:'document'}]:[];
 else if(path===`/inventory/workflows/${company}/${outputId}`)data=output;
 else if(path===`/inventory/workflows/${company}/${consentId}`)data=consent;
 return {data,status:200,statusText:'OK',config,headers:{}};
};
const sends:any[]=[];Object.assign(window,{fixtureSends:sends});const send=async(path:string,body:any)=>{sends.push({path,body})};
window.open=((url:any)=>{sends.push({handoff:String(url)});return null}) as typeof window.open;
function Fixture(){
 const [page,setPage]=useState('settings');const mode=new URLSearchParams(location.search).get('fixture');
 if(mode==='products'||page==='products')return <ProductsPage companyId={company}/>;
 if(mode==='workflow')return <StockWorkflowPanel companyId={company} branchId={branch}/>;
 if(mode==='business')return <BusinessDocumentPanel templateId={docId} sourceId={outputId} sourceKind="sale" disabled={false} send={send}/>;
 if(mode==='mail')return <DocumentMailPanel companyId={company} branchId={branch} output={output} selected={null} client={api} disabled={false} send={send}/>;
 if(mode==='share')return <DocumentSharePanel companyId={company} branchId={branch} output={output} client={api} disabled={false}/>;
 if(mode==='display')return <CustomerDisplayView token="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"/>;
 return <SettingsPage companyId={company} onOpenWorkspace={target=>{const url=new URL(location.href);url.searchParams.set('feature',target.feature||'home');history.pushState(null,'',url);setPage(target.page)}}/>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
