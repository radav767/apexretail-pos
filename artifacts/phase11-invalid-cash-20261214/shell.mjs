/** Observed legacy in-flight latch defect only; actual POS, no injected UI auth. */
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash,randomUUID} from 'node:crypto';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';

const out=dirname(fileURLToPath(import.meta.url)),POS='https://pos.apexpos.cloud',API='http://127.0.0.1:18241/api';
const kind=process.env.PHASE11_ACCEPTANCE_BROWSER,run=process.env.PHASE11_RUN_ID;
assert.ok(['chromium','firefox'].includes(kind));assert.match(run,/^[a-f0-9]{12}$/);
const sha=value=>createHash('sha256').update(value).digest('hex');
const receipt=readFileSync(process.env.PHASE11_BUILD_RECEIPT),built=JSON.parse(receipt);
assert.equal(sha(receipt),process.env.PHASE11_BUILD_RECEIPT_SHA256);
for(const [file,digest]of Object.entries(built.assembled_files)){assert.equal(sha(readFileSync(resolve(file))),digest,'Current input drift');assert.equal(sha(readFileSync(join(built.source,file))),digest,'Owned input drift')}
for(const [file,digest]of Object.entries(built.artifacts))assert.equal(sha(readFileSync(join(built.source,file))),digest,'Compiled artifact drift');
async function api(path,body,token){const response=await fetch(API+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});assert.ok(response.ok,`${path}: ${response.status}`);return response.json()}
const password='Synthetic-Cash-Latch-123!';
const tenant=await api('/auth/register',{owner_name:'Synthetic cash owner',owner_pin:'1234',business_name:'Synthetic cash latch '+randomUUID(),business_type:'Retail',country:'Zimbabwe',phone:'000000000',email:'cash-latch-'+randomUUID()+'@example.com',password,confirm_password:password,base_currency_code:'USD',base_currency_symbol:'$',base_currency_decimal_places:2});
const C=tenant.company.id,B=tenant.branch.id,T=tenant.token;
const product=await api('/products',{company_id:C,branch_id:B,name:'Synthetic cash latch product '+run,selling_price:'12',cost_price:'2',stock_qty:'100',create_request_key:randomUUID()},T);
const browser=kind==='chromium'?await chromium.launch({executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',headless:true,args:['--no-sandbox','--disable-background-networking']}):await firefox.launch({headless:true});
const errors=[],unexpected=[],sales=[];let page,closing=false;
try{
 const context=await browser.newContext({viewport:{width:1440,height:1100},serviceWorkers:'block'});
 await context.addInitScript(()=>{window.print=()=>{throw Error('Physical output excluded')}});
 context.on('page',p=>p.on('pageerror',e=>errors.push(String(e).slice(0,200))));
 await context.route('**/*',async route=>{try{const req=route.request(),u=new URL(req.url());if(u.origin!==POS){unexpected.push(u.origin);return await route.abort()}
  if(u.pathname.startsWith('/api/')){const headers={...req.headers(),origin:POS};delete headers.host;const response=await route.fetch({url:'http://127.0.0.1:18241'+u.pathname+u.search,headers});if(req.method()==='POST'&&u.pathname==='/api/sales')sales.push({body:req.postData(),status:response.status(),bytes:await response.body()});return await route.fulfill({response})}
  const root=join(built.source,'pos-web/dist'),file=resolve(root,'.'+u.pathname);assert.ok(file.startsWith(root+'/')||file===root);let body;try{body=readFileSync(file)}catch{body=readFileSync(join(root,'index.html'))}
  return await route.fulfill({body,contentType:{'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ico':'image/x-icon','.webmanifest':'application/manifest+json','.wasm':'application/wasm'}[extname(file)]||'text/html'});
 }catch(error){if(!closing)errors.push('Local route '+new URL(route.request().url()).pathname+' '+error.name);await route.abort().catch(()=>{})}});
 page=await context.newPage();await page.goto(POS);await page.locator('input[type=email]').fill(tenant.user.email);await page.locator('input[type=password]').fill(password);
 await Promise.all([page.waitForResponse(r=>r.url().endsWith('/devices/heartbeat')&&r.status()===200),page.getByRole('button',{name:'Sign in',exact:true}).last().click()]);
 await page.getByRole('button',{name:'Open POS',exact:true}).waitFor();await page.waitForLoadState('networkidle');await page.locator('input').filter({visible:true}).first().fill('1234');await page.getByRole('button',{name:'Open POS',exact:true}).click();
 await page.getByLabel('Opening cash · USD').fill('100');await page.getByRole('button',{name:'OPEN SHIFT',exact:true}).click();if(await page.getByRole('button',{name:'Return to Sales',exact:true}).count())await page.getByRole('button',{name:'Return to Sales',exact:true}).click();
 await page.getByRole('button',{name:'Transaction History',exact:true}).waitFor();
 await page.getByRole('button').filter({has:page.getByRole('heading',{name:product.name,exact:true})}).click();
 const cart=page.locator('.pos-sales-cart');await cart.getByText(product.name,{exact:true}).waitFor();await cart.getByRole('button',{name:'CASH',exact:true}).click();
 const beforeStock=(await api('/inventory/overview/'+C,null,T)).find(row=>row.product_id===product.id);assert.equal(Number(beforeStock.stock_qty),100);
 const beforeMovements=await api('/inventory/history/'+C,null,T);
 await cart.getByRole('button',{name:'Complete Sale',exact:true}).click();const dialog=page.getByRole('dialog',{name:'CASH Payment',exact:true});await dialog.waitFor();
 const tender=dialog.getByLabel('Amount tendered (USD)',{exact:true});await tender.fill('1');await dialog.getByRole('button',{name:'Confirm Payment',exact:true}).click();
 await dialog.getByText('Tendered amount is invalid or less than the amount due',{exact:true}).waitFor();
 assert.equal(sales.length,0,'Invalid tender must not POST');assert.equal(await tender.inputValue(),'1');await cart.getByText(product.name,{exact:true}).waitFor();
 assert.deepEqual((await api('/inventory/overview/'+C,null,T)).find(row=>row.product_id===product.id),beforeStock);assert.deepEqual(await api('/inventory/history/'+C,null,T),beforeMovements);
 await tender.fill('12');await dialog.getByRole('button',{name:'Confirm Payment',exact:true}).click();
 await page.getByRole('heading',{name:'Sale Completed',exact:true}).waitFor();assert.equal(sales.length,1,'Correcting same cart must produce exactly one POST');assert.equal(sales[0].status,200);
 const posted=JSON.parse(sales[0].body),saved=JSON.parse(sales[0].bytes);assert.equal(posted.payment_method,'cash');assert.equal(posted.items.length,1);assert.equal(posted.items[0].product_id,product.id);assert.equal(Number(posted.items[0].quantity),1);assert.equal(Number(saved.total_amount),12);assert.equal(Number(saved.change_due),0);assert.equal(saved.company_id,C);
 const afterStock=(await api('/inventory/overview/'+C,null,T)).find(row=>row.product_id===product.id);assert.equal(Number(afterStock.stock_qty),99);
 const afterMovements=await api('/inventory/history/'+C,null,T);assert.ok(Array.isArray(beforeMovements)&&Array.isArray(afterMovements),'Expected actual inventory history list');
 const beforeIds=new Set(beforeMovements.map(row=>row.id)),newMovements=afterMovements.filter(row=>!beforeIds.has(row.id));assert.equal(newMovements.length,1,'One original sale owns exactly one stock movement');assert.equal(newMovements[0].product_id,product.id);
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(join(out,kind+'-result-'+run+'.json'),JSON.stringify({synthetic_only:true,browser:kind,version:browser.version(),build_receipt_sha256:sha(receipt),actual_email_PIN_shift_cart_cash_journey:true,invalid_tender_zero_POST_and_unchanged_stock_movements:true,same_cart_correction_one_POST:true,posted_request_sha256:sha(sales[0].body),saved_response_sha256:sha(sales[0].bytes),stock_before:'100',stock_after:'99',new_stock_movements:1,optional_posting_modes_disabled:true,service_workers_blocked:true,PWA_or_offline_acceptance:false,delayed_ACK_cart_acceptance:false,physical_or_installed_device_acceptance:false,real_provider_action:false,production_changed:false},null,2)+'\n');
 console.log(kind+' actual invalid cash tender then same-cart correction passed');
}catch(error){if(page){writeFileSync(join(out,kind+'-failure-text-'+run+'.txt'),(await page.locator('body').innerText()).slice(0,12000));await page.screenshot({path:join(out,kind+'-failure-'+run+'.png')}).catch(()=>{})}throw error}
finally{closing=true;await browser.close()}
