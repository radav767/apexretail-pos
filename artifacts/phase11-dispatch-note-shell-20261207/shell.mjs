import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash,randomUUID} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const out=dirname(fileURLToPath(import.meta.url)),BO='https://backoffice.apexpos.cloud',API='http://127.0.0.1:18139/api',W='/inventory/workflows',kind=process.env.PHASE11_ACCEPTANCE_BROWSER,run=process.env.PHASE11_RUN_ID;
assert.ok(['chromium','firefox'].includes(kind));assert.match(run,/^[a-f0-9]{12}$/);
const receipt=readFileSync('/tmp/phase11-split-collection-shell-build.json'),built=JSON.parse(receipt);
const sha=b=>createHash('sha256').update(b).digest('hex');
for(const [file,digest]of Object.entries(built.assembled_files))assert.equal(sha(readFileSync(resolve(file))),digest,'Current application inputs differ');
for(const [file,digest]of Object.entries(built.artifacts))assert.equal(sha(readFileSync(join(built.source,file))),digest,'Compiled output differs');
async function call(path,body,token,method=body?'POST':'GET',status=200){const r=await fetch(API+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});assert.equal(r.status,status,`${method} ${path}: ${r.status} ${(await r.clone().text()).slice(0,150)}`);return r}
async function api(path,body,token,method){const r=await call(path,body,token,method);return(r.headers.get('content-type')||'').includes('json')?r.json():Buffer.from(await r.arrayBuffer())}
const password='Synthetic-Dispatch-123!',registration=()=>api('/auth/register',{owner_name:'Synthetic dispatch owner',owner_pin:'1234',business_name:'Synthetic dispatch-note '+randomUUID(),business_type:'Retail',country:'Zimbabwe',phone:'000000000',email:'dispatch-'+randomUUID()+'@example.com',password,confirm_password:password,base_currency_code:'USD',base_currency_symbol:'$',base_currency_decimal_places:2});
const tenant=await registration(),other=await registration(),C=tenant.company.id,B=tenant.branch.id;
const control=JSON.parse(readFileSync(process.env.PHASE11_FIXTURE_PRIVATE,'utf8'));
assert.equal(control.env.APP_ENV,'test');assert.equal(control.env.DISPATCH_MODE,'test');
const grant=spawnSync('/usr/sbin/runuser',['-u','nobody','--','/usr/bin/env','-i',...Object.entries(control.env).map(([k,v])=>`${k}=${v}`),control.python,join(out,'fixture-grant.py')],{cwd:'/tmp',input:JSON.stringify({company:C})+'\n',encoding:'utf8',timeout:30000});
assert.equal(grant.status,0,grant.stdout+grant.stderr);
await api('/dispatch/'+C+'/policy',{contract_version:'dispatch-v1',company_id:C,request_id:randomUUID(),version:0,enabled:true},tenant.token,'PUT');
const product=await api('/products',{company_id:C,branch_id:B,name:'Synthetic dispatch document product',selling_price:'5',cost_price:'1',stock_qty:'100',create_request_key:randomUUID()},tenant.token);
const sale=await api('/sales',{company_id:C,branch_id:B,client_sale_id:randomUUID(),payment_method:'cash',amount_received:'20',items:[{product_id:product.id,quantity:'4'}]},tenant.token);
const template=await api(W+'/templates',{company_id:C,request_id:randomUUID(),branch_id:B,paper:'A4',blocks:[{kind:'title',text:'Synthetic original dispatch-event copy'},{kind:'items'},{kind:'totals'}]},tenant.token);
const browser=kind==='chromium'?await chromium.launch({executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',headless:true,args:['--no-sandbox','--disable-background-networking']}):await firefox.launch({headless:true});
let context,page,closing=false,epoch=0,hold=false,held=null,navigationGeneration=0,documentGeneration=0;const writes=[],lose=new Set(),errors=[],unexpected=[],downloads=[],transportDiagnostics=[],navigationSteps=[];
const diagnosedRequests=new WeakMap();
function recordNavigation(label){navigationSteps.push({generation:++navigationGeneration,label,epoch,url:page?.url()||'',at:new Date().toISOString()})}
function archiveTransport(){writeFileSync(join(out,kind+'-transport-diagnostics-'+run+'.json'),JSON.stringify({diagnostic_only:true,error_assertion_policy_unchanged:true,navigationSteps,transportDiagnostics},null,2)+'\n')}
const recoveryEvidence=[];
function keyOrders(value,path='$',rows=[]){if(value&&typeof value==='object'){rows.push({path,kind:Array.isArray(value)?'array':'object',keys:Object.keys(value)});for(const key of Object.keys(value))if(rows.length<200)keyOrders(value[key],path+'.'+key,rows)}return rows}
function diagnosticValue(value){if(value===undefined)return{type:'undefined'};if(typeof value==='string'&&value.length>200)return{type:'string',length:value.length,sha256:sha(value)};if(value&&typeof value==='object')return{type:Array.isArray(value)?'array':'object',keys:Object.keys(value),sha256:sha(JSON.stringify(value))};return value}
function fieldDifferences(first,retry,path='$',rows=[]){
 if(isDeepStrictEqual(first,retry)||rows.length>=50)return rows;
 if(first&&retry&&typeof first==='object'&&typeof retry==='object'&&Array.isArray(first)===Array.isArray(retry)){
  for(const key of new Set([...Object.keys(first),...Object.keys(retry)]))fieldDifferences(first[key],retry[key],path+'.'+key,rows);
 }else rows.push({path,first:diagnosticValue(first),retry:diagnosticValue(retry)});
 return rows;
}
function confirmResponseEvidence(path,first,retry){
 const parsedFirst=JSON.parse(first.bytes),parsedRetry=JSON.parse(retry.bytes),semanticEqual=isDeepStrictEqual(parsedFirst,parsedRetry),wireEqual=first.bytes.equals(retry.bytes),rawRequired=path!==W+'/outputs';
 recoveryEvidence.push({path,first_wire_sha256:sha(first.bytes),retry_wire_sha256:sha(retry.bytes),first_wire_bytes:first.bytes.length,retry_wire_bytes:retry.bytes.length,wire_equal:wireEqual,raw_byte_equality_required:rawRequired,full_JSON_value_equality:semanticEqual,first_key_order:keyOrders(parsedFirst),retry_key_order:keyOrders(parsedRetry),field_differences:fieldDifferences(parsedFirst,parsedRetry)});
 writeFileSync(join(out,kind+'-recovery-evidence-'+run+'.json'),JSON.stringify(recoveryEvidence,null,2)+'\n');
 // No field, payload, original ID, digest or optional base64 value is ignored.
 // Only the legacy /outputs JSON wire ordering differs from canonical routes.
 assert.deepEqual(parsedRetry,parsedFirst,'Complete original response values differ; inspect archived exact field paths');
 if(rawRequired)assert.ok(wireEqual,'Exact original canonical response bytes');
 return parsedFirst;
}
const documentsURL=BO+'?page=inventory&inventory_tab=workflows&workflow_tab=documents';
async function wait(test){for(let i=0;i<200;i++){if(test())return;await new Promise(r=>setTimeout(r,25))}throw Error('Actual expected application response missing')}
try{
 context=await browser.newContext({viewport:{width:1440,height:1100},serviceWorkers:'block'});await context.addInitScript(()=>{window.print=()=>{throw Error('Physical printer excluded')}});
 context.on('page',p=>p.on('pageerror',e=>errors.push(String(e).slice(0,200))));
 context.on('requestfailed',request=>{const diagnostic=diagnosedRequests.get(request);if(diagnostic){diagnostic.request_failed_event=request.failure();diagnostic.failure_event_epoch=epoch;diagnostic.failure_event_navigation=navigationGeneration;archiveTransport()}});
 await context.route('**/*',async route=>{const before=epoch,issuedNavigation=navigationGeneration,issuedDocument=documentGeneration,req=route.request(),issuedURL=page?.url()||'';let phase='classify-request',responseStatus=null;try{const u=new URL(req.url());if(u.origin!==BO){unexpected.push(u.origin);return await route.abort()}
  if(u.pathname.startsWith('/api/')){const headers={...req.headers(),origin:BO};delete headers.host;phase='fetch-local-API';const response=await route.fetch({url:'http://127.0.0.1:18139'+u.pathname+u.search,headers});responseStatus=response.status();phase='read-local-API-response';
   if(hold&&u.pathname.includes('/business-documents/dispatch-source/')){hold=false;held={route,response};return}
   if(['POST','PUT'].includes(req.method())&&(u.pathname.startsWith('/api'+W)||u.pathname.startsWith('/api/dispatch'))){writes.push({path:u.pathname,body:req.postData(),status:response.status(),bytes:await response.body()});if(lose.delete(u.pathname))return await route.abort()}
   if(u.pathname.endsWith('/download'))downloads.push({path:u.pathname,status:response.status(),bytes:await response.body()});
   phase='fulfill-browser-API-response';return await route.fulfill({response});
  }
  const dir=join(built.source,'backoffice/dist'),file=resolve(dir,'.'+u.pathname);assert.ok(file.startsWith(dir+'/')||file===dir);let body;try{body=readFileSync(file)}catch{body=readFileSync(join(dir,'index.html'))}
  return await route.fulfill({body,contentType:{'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ico':'image/x-icon','.webmanifest':'application/manifest+json'}[extname(file)]||'text/html'});
 }catch(error){const diagnostic={path:new URL(req.url()).pathname,method:req.method(),phase,response_status:responseStatus,error_name:error.name,error_message:String(error.message||error).slice(0,1600),request_failure_at_catch:req.failure(),issued_epoch:before,current_epoch:epoch,issued_navigation_generation:issuedNavigation,current_navigation_generation:navigationGeneration,issued_document_generation:issuedDocument,current_document_generation:documentGeneration,issued_page_URL:issuedURL,current_page_URL:page?.url()||'',closing,counted_as_error:!closing&&before===epoch};transportDiagnostics.push(diagnostic);diagnosedRequests.set(req,diagnostic);archiveTransport();if(!closing&&before===epoch)errors.push('Local route transport: '+new URL(req.url()).pathname+' '+error.name);await route.abort().catch(()=>{})}});
 page=await context.newPage();
 page.on('framenavigated',frame=>{if(frame===page.mainFrame())documentGeneration++});
 async function login(who=tenant){await page.locator('input[type=email]').fill(who.user.email);await page.locator('input[type=password]').fill(password);recordNavigation('actual business login');await page.getByRole('button',{name:'Login',exact:true}).click();await page.getByRole('button',{name:'Log out',exact:true}).first().waitFor()}
 async function logout(){epoch++;recordNavigation('actual business logout');const response=page.waitForResponse(r=>r.url().endsWith('/auth/logout')&&r.request().method()==='POST');await page.getByRole('button',{name:'Log out',exact:true}).first().click();assert.equal((await response).status(),200);await page.getByRole('button',{name:'Login',exact:true}).waitFor()}
 async function documents(){recordNavigation('Documents deep-link navigation');await page.goto(documentsURL);await page.getByRole('heading',{name:'Delivery note from an original dispatch event',exact:true}).waitFor();await page.waitForFunction(()=>document.querySelector('section[aria-label="Purchasing, counts and documents"]')?.getAttribute('aria-busy')==='false')}
 async function genericRecovery(path,click,identity=false){const count=writes.length;lose.add('/api'+path);await click();await wait(()=>writes.length>count&&writes.at(-1).path==='/api'+path);const first=writes.at(-1);assert.equal(first.status,200);await page.getByText('Unconfirmed action retained',{exact:true}).waitFor();
  if(identity){const key=`apexretail_workflow_pending_v1:${C}:${B}:${tenant.user.id}`,body=await page.evaluate(k=>sessionStorage.getItem(k),key);assert.ok(body);await logout();await login(other);await documents();assert.equal(await page.getByText('Unconfirmed action retained',{exact:true}).count(),0);assert.equal(await page.evaluate(k=>sessionStorage.getItem(k),key),body);await logout();await login();await documents();assert.equal(await page.evaluate(k=>sessionStorage.getItem(k),key),body)}
  await page.getByRole('button',{name:'Retry original action',exact:true}).click();await page.getByText('Unconfirmed action retained',{exact:true}).waitFor({state:'hidden'});const retries=writes.slice(count+1).filter(row=>row.path==='/api'+path);assert.equal(retries.length,1);assert.equal(retries[0].body,first.body);assert.equal(retries[0].status,200);return confirmResponseEvidence(path,first,retries[0])}
 recordNavigation('initial Backoffice navigation');await page.goto(BO);await login();recordNavigation('operational Delivery dispatch navigation');await page.getByRole('button',{name:'Delivery dispatch',exact:true}).click();await page.getByRole('heading',{name:'Delivery dispatch',exact:true}).waitFor();
 await page.getByLabel('Original sale ID / transfer request ID',{exact:true}).fill(sale.id);await page.getByRole('button',{name:'Load original source',exact:true}).click();await page.getByRole('heading',{name:sale.receipt_number,exact:true}).waitFor();
 const amount=page.getByRole('spinbutton');await amount.fill('2');const count=writes.length;lose.add('/api/dispatch');await page.getByRole('button',{name:'Save allocation draft',exact:true}).click();await page.getByText('Outcome unconfirmed. The original request is retained for exact retry or explicit cancellation; do not replace it.',{exact:true}).waitFor();const original=writes.at(-1);assert.equal(original.status,200);const dispatch=JSON.parse(original.bytes);
 await page.getByRole('button',{name:'Retry original request',exact:true}).click();await page.getByRole('heading',{name:sale.receipt_number+' · draft',exact:true}).waitFor();const retries=writes.slice(count+1).filter(row=>row.path==='/api/dispatch');assert.equal(retries.length,1);assert.equal(retries[0].body,original.body);confirmResponseEvidence('/dispatch',original,retries[0]);
 const eventText=await page.getByRole('region',{name:'Selected fulfillment'}).innerText();assert.ok(eventText.includes('request '+dispatch.request_id));
 await documents();await page.getByRole('combobox',{name:'Template',exact:true}).selectOption(template.id);await page.getByLabel('Immutable dispatch event request ID',{exact:true}).fill(dispatch.request_id);await page.getByRole('button',{name:'Review original dispatch event',exact:true}).click();await page.getByText(/Recorded draft · version 1/).waitFor();
 const note=await genericRecovery(W+'/business-documents',()=>page.getByRole('button',{name:'Prepare immutable delivery note copy',exact:true}).click(),true);
 assert.equal(note.payload.source_snapshot.dispatch_transition_snapshot.state,'draft');assert.equal(note.payload.source_snapshot.dispatch_transition_snapshot.request_id,dispatch.request_id);
 const output=await genericRecovery(W+'/outputs',()=>page.getByRole('button',{name:'Prepare PDF '+note.id.slice(0,8),exact:true}).click());
 const downloaded=page.waitForEvent('download');await page.getByRole('button',{name:'Download saved output',exact:true}).click();await downloaded;await wait(()=>downloads.length>0);const pdf=downloads.at(-1);assert.equal(pdf.status,200);assert.ok(pdf.bytes.subarray(0,5).equals(Buffer.from('%PDF-')));
 const storedOutput=await api(W+'/'+C+'/'+output.id,null,tenant.token);assert.equal(storedOutput.id,output.id);assert.equal(output.payload.document_id,note.id);assert.equal(output.payload.source_digest,note.payload.content_digest);assert.equal(sha(pdf.bytes),output.payload.content_digest);assert.equal(pdf.bytes.length,output.payload.size_bytes);assert.equal(storedOutput.payload.content_digest,output.payload.content_digest);assert.ok(Buffer.from(storedOutput.payload.data_base64,'base64').equals(pdf.bytes),'Downloaded bytes equal immutable stored PDF bytes');
 // Advance the real current projection in the first-party operational menu.
 recordNavigation('return to Delivery dispatch navigation');await page.getByRole('button',{name:'Delivery dispatch',exact:true}).click();await page.getByRole('button',{name:sale.receipt_number+' · draft · revision 1',exact:true}).click();
 for(const [action,state] of [['pick','picked'],['pack','packed'],['assign','assigned'],['dispatch','dispatched'],['deliver','delivered']]){
  if(action==='assign'){await page.getByLabel('Driver',{exact:true}).fill('Synthetic operator driver');await page.getByLabel('Vehicle',{exact:true}).fill('Synthetic vehicle')}
  if(action==='deliver'){await page.getByLabel('Received by',{exact:true}).fill('Synthetic receiver');await page.getByLabel('Operator proof-of-delivery note',{exact:true}).fill('Synthetic operator attestation only')}
  await page.getByRole('button',{name:action,exact:true}).click();await page.getByRole('heading',{name:sale.receipt_number+' · '+state,exact:true}).waitFor();
 }
 await documents();await page.getByRole('button',{name:'dispatch_transition · '+note.id.slice(0,8),exact:true}).click();
 await page.locator('iframe[title="Saved document preview"]').waitFor();const shown=await page.frameLocator('iframe[title="Saved document preview"]').locator('body').innerText();assert.ok(shown.includes('Recorded transition state'));assert.ok(shown.includes('draft'));assert.ok(shown.includes(dispatch.request_id));
 assert.equal((await api(W+'/'+C+'/'+note.id,null,tenant.token)).payload.html,note.payload.html);assert.ok((await api(W+'/outputs/'+C+'/'+output.id+'/download',null,tenant.token)).equals(pdf.bytes));assert.deepEqual((await api(W+'/'+C+'/'+output.id,null,tenant.token)).payload,storedOutput.payload,'Original stored PDF metadata/base64 bytes unchanged after later dispatch events');
 // A delayed read from the old owner must not populate another tenant's panel.
 await page.getByLabel('Immutable dispatch event request ID',{exact:true}).fill(dispatch.request_id);hold=true;await page.getByRole('button',{name:'Review original dispatch event',exact:true}).click();await wait(()=>held!==null);const retired=await page.evaluate(()=>sessionStorage.getItem('backoffice_token'));
 await logout();await login(other);await documents();await held.route.fulfill({response:held.response}).catch(()=>{});held=null;assert.equal(await page.getByText(/Recorded draft · version 1/).count(),0);await call(W+'/documents/'+C+'/'+note.id+'/html',null,retired,'GET',401);await logout();
 // Restricted operation uses real PIN-session endpoints, never injected UI auth.
 const employee=await api('/employees',{company_id:C,shop_id:tenant.shop.id,branch_id:B,name:'Synthetic restricted dispatcher',pin:'2222',role:'cashier',permissions:{dispatch_manage:true,business_settings_manage:false,employees_manage:false,devices_manage:false}},tenant.token);
 const cashier=await api('/employees/pin-login',{company_id:C,shop_id:tenant.shop.id,branch_id:B,device_id:tenant.device.id,device_key:tenant.device.device_key,pin:'2222'});assert.equal(cashier.id,employee.id);assert.ok(cashier.access_token);assert.equal(cashier.permissions.dispatch_manage,true);assert.equal(cashier.permissions.business_settings_manage,false);
 const token=cashier.access_token;await call('/dispatch/'+C+'/'+dispatch.id,null,token);await call('/dispatch/'+C+'/'+dispatch.id+'/history',null,token);await call(W+'/business-documents/dispatch-source/'+C+'/'+dispatch.request_id,null,token);await call(W+'/documents/'+C+'/'+note.id+'/html',null,token);await call(W+'/outputs/'+C+'/'+output.id+'/download',null,token);
 await call('/dispatch/'+C+'/policy',null,token,'GET',403);await call(W+'/'+C+'?kind=template',null,token,'GET',403);await call(W+'/templates',{company_id:C,request_id:randomUUID(),blocks:[{kind:'title',text:'Denied admin'}]},token,'POST',403);
 await call('/dispatch/'+other.company.id+'/'+dispatch.id,null,token,'GET',403);await call('/dispatch/'+C+'?branch_id='+other.branch.id,null,token,'GET',403);await call('/auth/handoff',{company_id:C,branch_id:B},token,'POST',403);
 await call('/employees/session/logout',{},token);await call(W+'/outputs/'+C+'/'+output.id+'/download',null,token,'GET',401);await call('/dispatch/'+C+'/'+dispatch.id,null,token,'GET',401);
 const balances=await api('/inventory/overview/'+C,null,tenant.token);assert.equal(Number(balances.find(row=>row.product_id===product.id).stock_qty),96);
 archiveTransport();assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(join(out,kind+'-result-'+run+'.json'),JSON.stringify({browser:kind,version:browser.version(),source_head:'e06ca4454d11a281f925f6bea715bfd422a58111',build_receipt_sha256:sha(receipt),compiled_inputs_and_artifacts_reverified:true,synthetic_only:true,owner_real_BO_login_dispatch_history_documents:true,dispatch_and_document_PDF_exact_lost_response_recovery:true,canonical_dispatch_and_note_wire_bytes_exact:true,legacy_output_metadata_JSON_values_exact:true,legacy_output_metadata_wire_order_contract:false,document_logout_other_tenant_original_owner_body_unchanged:true,original_event_state:'draft',later_projection_state:'delivered',original_HTML_PDF_unchanged:true,pdf_sha256:sha(pdf.bytes),stale_owner_response_retired:true,restricted_actual_PIN_API_dispatch_and_document_reads:true,restricted_admin_tenant_branch_denial:true,restricted_logout_revocation401:true,restricted_Backoffice_shell_available:false,restricted_handoff_requires_owner_authentication:true,stock:'96',source_stock_ownership:'one original sale only',service_workers_blocked:true,PWA_acceptance:false,physical_print_provider_delivery_confirmed:false,errors,unexpected},null,2)+'\n');console.log(kind+' actual owner delivery-note shell and restricted PIN API boundaries pass');
}catch(error){archiveTransport();if(page){writeFileSync(join(out,kind+'-failure-text-'+run+'.txt'),(await page.locator('body').innerText()).slice(0,18000));await page.screenshot({path:join(out,kind+'-failure-'+run+'.png'),fullPage:true}).catch(()=>{})}throw error}
finally{closing=true;if(held)await held.route.abort().catch(()=>{});await context?.close();await browser.close();archiveTransport()}
