import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const BO='https://backoffice.apexpos.cloud',API='http://127.0.0.1:18139/api',root='/api/inventory/workflows',out='artifacts/phase11-programme-integration-20261204',built=JSON.parse(readFileSync('/tmp/phase11-programme-integrated-build.json','utf8')),kind=process.env.PHASE11_ACCEPTANCE_BROWSER;
assert.ok(['chromium','firefox'].includes(kind));for(const [file,hash] of Object.entries(built.input_sha256))assert.equal(createHash('sha256').update(readFileSync(file)).digest('hex'),hash,'Rebuild changed application source');
async function api(path,body,token,method=body?'POST':'GET'){const r=await fetch(API+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});assert.ok(r.ok,`${path}: ${r.status} ${(await r.clone().text()).slice(0,160)}`);return (r.headers.get('content-type')||'').includes('json')?r.json():Buffer.from(await r.arrayBuffer())}
const password='Synthetic-Purchasing-123!',register=()=>api('/auth/register',{owner_name:'Synthetic purchase owner',owner_pin:'1234',business_name:'Synthetic purchasing acceptance',business_type:'Retail',country:'Zimbabwe',phone:'000000000',email:'purchase-'+crypto.randomUUID()+'@example.com',password,confirm_password:password,base_currency_code:'USD',base_currency_symbol:'$',base_currency_decimal_places:2});
const tenant=await register(),other=await register(),C=tenant.company.id,B=tenant.branch.id;
const product=await api('/products',{company_id:C,branch_id:B,name:'Synthetic coordinated product',barcode:'SYN-P11-COUNT',selling_price:'5',cost_price:'1',stock_qty:'100',create_request_key:crypto.randomUUID()},tenant.token);
const browser=kind==='chromium'?await chromium.launch({executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',headless:true,args:['--no-sandbox','--disable-background-networking']}):await firefox.launch({headless:true});
let page,context,held=null,holdReview=false,closing=false,fixtureEpoch=0,testTab=true,currentPrecision=0,branchChecked=false,roleChecked=false,revocationChecked=false,destination;const cancelledStaleReads=[],closedPages=new WeakSet(),errors=[],unexpected=[],writes=[],lose=new Set();
async function wait(test){for(let i=0;i<200;i++){if(test())return;await new Promise(r=>setTimeout(r,25))}throw Error('Expected actual application response did not arrive')}
try{
 context=await browser.newContext({viewport:{width:1440,height:1100}});await context.addInitScript(()=>{window.print=()=>{throw Error('Physical print excluded')};});
 context.on('page',p=>p.on('pageerror',e=>errors.push(String(e).slice(0,220))));
 await context.route('**/*',async route=>{const issuedEpoch=fixtureEpoch;try{const req=route.request(),u=new URL(req.url());if(u.origin!==BO){unexpected.push(u.origin);return route.abort()}
  if(u.pathname.startsWith('/api/')){const headers={...req.headers(),origin:BO};delete headers.host;const response=await route.fetch({url:'http://127.0.0.1:18139'+u.pathname+u.search,headers});
   if(holdReview&&u.pathname===root+'/supplier-matching/applications/review'){holdReview=false;held={route,response};return}
   if(['POST','PUT'].includes(req.method())&&(u.pathname.startsWith(root)||u.pathname.startsWith('/api/settings/pos-preferences/'))&&!(u.pathname===root+'/purchase-orders/v2/review'||(u.pathname.startsWith(root+'/supplier-ledger/')||u.pathname.startsWith(root+'/supplier-matching/'))&&u.pathname.endsWith('/review'))){writes.push({path:u.pathname,body:req.postData(),status:response.status(),bytes:await response.body()});if(lose.delete(u.pathname))return route.abort()}
   return route.fulfill({response});
  }
  const dir=join(built.source,'backoffice/dist'),file=resolve(dir,'.'+u.pathname);assert.ok(file.startsWith(dir));let body;try{body=readFileSync(file)}catch{body=readFileSync(join(dir,'index.html'))}return route.fulfill({body,contentType:{'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ico':'image/x-icon','.webmanifest':'application/manifest+json'}[extname(file)]||'text/html'});
 }catch(error){if(!closing&&!closedPages.has(route.request().frame().page())){if(route.request().method()==='GET'&&issuedEpoch!==fixtureEpoch)cancelledStaleReads.push(new URL(route.request().url()).pathname);else errors.push('Local route transport failed: '+new URL(route.request().url()).pathname+' '+error.name);}await route.abort().catch(()=>{});}});
 page=await context.newPage();
 const countsURL=BO+'?page=inventory&inventory_tab=workflows&workflow_tab=counts';
 async function login(who=tenant){await page.locator('input[type=email]').fill(who.user.email);await page.locator('input[type=password]').fill(password);await page.getByRole('button',{name:'Login',exact:true}).click();await page.getByRole('button',{name:'Log out',exact:true}).first().waitFor()}
 async function ready(){await page.waitForFunction(()=>document.querySelector('section[aria-label="Purchasing, counts and documents"]')?.getAttribute('aria-busy')==='false')}
 async function recover(path,click){const before=writes.length;lose.add(path);await click();await wait(()=>writes.length>before&&writes.at(-1).path===path);const original=writes.at(-1);assert.equal(original.status,200);await page.getByText('Unconfirmed action retained',{exact:true}).waitFor();await page.getByRole('button',{name:'Retry original action',exact:true}).click();await page.getByText('Unconfirmed action retained',{exact:true}).waitFor({state:'hidden'});await ready();const retry=writes.filter(w=>w.path===path&&JSON.parse(w.body).request_id===JSON.parse(original.body).request_id).at(-1);assert.equal(retry.body,original.body);assert.deepEqual(JSON.parse(retry.bytes),JSON.parse(original.bytes));return JSON.parse(original.bytes)}
 const template=await api('/inventory/workflows/templates',{company_id:C,request_id:crypto.randomUUID(),paper:'A4',blocks:[{kind:'title',text:'Synthetic original count Ω'},{kind:'items'},{kind:'totals'}]},tenant.token);
 await page.goto(countsURL);await login();await page.goto(countsURL);await page.getByRole('heading',{name:'Start a durable count',exact:true}).waitFor();await ready();
 const count=await recover(root+'/counts',()=>page.getByRole('button',{name:'Save count draft',exact:true}).click());
 await page.getByLabel('Count barcode or SKU',{exact:true}).fill('SYN-P11-COUNT');await page.getByRole('button',{name:'Find scanned count position',exact:true}).click();await page.getByText('Original count position selected. Enter or confirm an explicit physical quantity; scanning changes nothing.',{exact:true}).waitFor();
 const physical=page.getByRole('textbox',{name:/^Physical count /});assert.equal(await physical.count(),1);await physical.fill('99');
 const measured=await recover(root+'/counts/'+count.id+'/measure',()=>page.getByRole('button',{name:'Save entered measurements',exact:true}).click());assert.equal(measured.payload.rows[0].measured,'99');
 const submitted=await recover(root+'/counts/'+count.id+'/submit',()=>page.getByRole('button',{name:'Submit variance review',exact:true}).click());assert.equal(submitted.state,'submitted');
 await page.getByLabel('Count review or recount reason',{exact:true}).fill('Synthetic independent variance review');
 const approved=await recover(root+'/counts/'+count.id+'/approve',()=>page.getByRole('button',{name:'Approve reviewed variance once',exact:true}).click());assert.equal(approved.state,'approved');
 await page.getByLabel('Count sheet template',{exact:true}).selectOption(template.id);
 const document=await recover(root+'/documents',()=>page.getByRole('button',{name:'Save original count sheet snapshot',exact:true}).click());
 const output=await recover(root+'/outputs',()=>page.getByRole('button',{name:'Prepare original count sheet PDF',exact:true}).click());
 const raw=await api('/inventory/workflows/outputs/'+C+'/'+output.id+'/download',null,tenant.token);assert.ok(raw.subarray(0,5).equals(Buffer.from('%PDF-')));
 const documentHTML=await fetch(API+'/inventory/workflows/documents/'+C+'/'+document.id+'/html',{headers:{Authorization:'Bearer '+tenant.token}}).then(r=>r.text());
 await page.goto(BO+'?page=inventory&inventory_tab=workflows&workflow_tab=documents');await ready();
 await page.getByText('Email provider/worker commissioning is pending. This panel does not send messages.',{exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'Record test consent',exact:true}).count(),0);assert.equal(await page.getByRole('button',{name:'Record recipient permission',exact:true}).isEnabled(),false);
 await page.goto(BO+'?page=settings&settings_section=presentation');await page.getByRole('heading',{name:'Daily POS presentation',exact:true}).waitFor();
 await page.getByLabel('POS colour scheme',{exact:true}).selectOption('dark');await page.getByLabel('POS product view',{exact:true}).selectOption('list');
  const prefPath='/api/settings/pos-preferences/'+C;lose.add(prefPath);
 await page.getByRole('button',{name:'Save POS presentation',exact:true}).click();
 await page.getByText('Save unconfirmed. Original body and request are retained for exact retry or explicit review/cancellation.',{exact:true}).waitFor();
 const prefOriginal=writes.filter(w=>w.path===prefPath).at(-1);assert.equal(prefOriginal.status,200);
 await page.getByRole('button',{name:'Retry original POS preference',exact:true}).click();
 await page.getByText('POS presentation confirmed. Devices reload it on focus or reconnect.',{exact:true}).waitFor();
 const prefRetry=writes.filter(w=>w.path===prefPath).at(-1);assert.equal(prefRetry.body,prefOriginal.body);assert.ok(prefRetry.bytes.equals(prefOriginal.bytes));
 const effective=await api('/settings/pos-preferences/'+C,null,tenant.token);assert.equal(effective.effective.color_scheme,'dark');assert.equal(effective.effective.product_view,'list');
 await page.goto(BO+'?page=reports');await page.getByRole('button',{name:'Download reconciliation XLSX',exact:true}).waitFor();
 const xlsxResponse=page.waitForResponse(r=>r.url().includes('/export.xlsx'));await page.getByRole('button',{name:'Download reconciliation XLSX',exact:true}).click();const xlsx=await xlsxResponse;assert.equal(xlsx.status(),200);assert.ok((await xlsx.body()).subarray(0,2).equals(Buffer.from('PK')));
 const after=await api('/inventory/workflows/outputs/'+C+'/'+output.id+'/download',null,tenant.token);assert.ok(after.equals(raw));const sameHTML=await fetch(API+'/inventory/workflows/documents/'+C+'/'+document.id+'/html',{headers:{Authorization:'Bearer '+tenant.token}}).then(r=>r.text());assert.equal(sameHTML,documentHTML);
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(out+'/'+kind+'-shell-result.json',JSON.stringify({browser:kind,version:browser.version(),synthetic_only:true,main_shell_real_auth_API_persistence:true,count_original_lost_response_recovery:true,count_scan_measure_submit_approval:true,count_original_pdf_sha256:createHash('sha256').update(raw).digest('hex'),immutable_original_output_and_html:true,backoffice_scoped_selling_preferences_exact_lost_response:true,xlsx_real_download:true,email_and_sink_unavailable:true,physical_native_provider_acceptance:false,errors,unexpected},null,2)+'\n');
 console.log(kind+' coordinated first-party shell checks pass');
}catch(error){if(page){writeFileSync(out+'/'+kind+'-failure-text.txt',(await page.locator('body').innerText()).slice(0,18000));await page.screenshot({path:out+'/'+kind+'-failure.png',fullPage:true}).catch(()=>{})}throw error}finally{closing=true;await context?.close();await browser.close()}
