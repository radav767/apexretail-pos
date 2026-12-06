import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const BO='https://backoffice.apexpos.cloud',API='http://127.0.0.1:18139/api',root='/api/inventory/workflows',out='artifacts/phase11-recorded-payment-ui-20261206',built=JSON.parse(readFileSync('/tmp/phase11-recorded-payment-build.json','utf8')),kind=process.env.PHASE11_ACCEPTANCE_BROWSER;
assert.ok(['chromium','firefox'].includes(kind));for(const [file,hash] of Object.entries(built.input_sha256))assert.equal(createHash('sha256').update(readFileSync(file)).digest('hex'),hash,'Rebuild changed application source');
async function api(path,body,token,method=body?'POST':'GET'){const r=await fetch(API+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});assert.ok(r.ok,`${path}: ${r.status} ${(await r.clone().text()).slice(0,160)}`);return (r.headers.get('content-type')||'').includes('json')?r.json():Buffer.from(await r.arrayBuffer())}
const password='Synthetic-Purchasing-123!',register=()=>api('/auth/register',{owner_name:'Synthetic purchase owner',owner_pin:'1234',business_name:'Synthetic purchasing acceptance',business_type:'Retail',country:'Zimbabwe',phone:'000000000',email:'purchase-'+crypto.randomUUID()+'@example.com',password,confirm_password:password,base_currency_code:'USD',base_currency_symbol:'$',base_currency_decimal_places:2});
const tenant=await register(),other=await register(),C=tenant.company.id,B=tenant.branch.id;
const product=await api('/products',{company_id:C,branch_id:B,name:'Synthetic coordinated product',barcode:'SYN-P11-COUNT',selling_price:'5',cost_price:'1',stock_qty:'100',create_request_key:crypto.randomUUID()},tenant.token);

await api('/settings/'+C,{tax_rate:'15',tax_inclusive:false},tenant.token,'PATCH');
const sale=await api('/sales',{company_id:C,branch_id:B,client_sale_id:crypto.randomUUID(),payment_method:'cash',amount_received:'20',discount_amount:'0',sale_discount_amount:'0',items:[{product_id:product.id,quantity:'3',line_discount_amount:'0'}]},tenant.token);
const receipt=await api('/sales/receipt/'+C+'/'+sale.id+'?mark_reprint=false',null,tenant.token);
assert.equal(Number(sale.total_amount),17.25);
await api('/sales/refunds',{company_id:C,request_id:crypto.randomUUID(),original_sale_id:sale.id,branch_id:B,reason:'Synthetic tax basis',items:[{sale_item_id:receipt.items[0].id,quantity:'1'}]},tenant.token);
const browser=kind==='chromium'?await chromium.launch({executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',headless:true,args:['--no-sandbox','--disable-background-networking']}):await firefox.launch({headless:true});
let context,page,closing=false,hold=false,heldResolve,releaseResolve;const held=new Promise(r=>heldResolve=r),release=new Promise(r=>releaseResolve=r);const errors=[],unexpected=[];
try {
 context=await browser.newContext({viewport:{width:1440,height:1100}});
 context.on('page',p=>p.on('pageerror',e=>errors.push(String(e).slice(0,180))));
 await context.route('**/*',async route=>{try{
  const req=route.request(),u=new URL(req.url());if(u.origin!==BO){unexpected.push(u.origin);return await route.abort()}
  if(u.pathname.includes('/reports/tender-flows/')&&hold){hold=false;const response=await route.fetch({url:'http://127.0.0.1:18139'+u.pathname+u.search});heldResolve();await release;return await route.fulfill({response})}
  if(u.pathname.startsWith('/api/')){const headers={...req.headers(),origin:BO};delete headers.host;return await route.fulfill({response:await route.fetch({url:'http://127.0.0.1:18139'+u.pathname+u.search,headers})})}
  const dir=join(built.source,'backoffice/dist'),file=resolve(dir,'.'+u.pathname);assert.ok(file.startsWith(dir));let body;try{body=readFileSync(file)}catch{body=readFileSync(join(dir,'index.html'))}
  return await route.fulfill({body,contentType:{'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ico':'image/x-icon','.webmanifest':'application/manifest+json'}[extname(file)]||'text/html'});
 }catch(e){if(!closing)errors.push('Synthetic route failed: '+e.name);await route.abort().catch(()=>{})}});
 page=await context.newPage();await page.goto(BO);await page.locator('input[type=email]').fill(tenant.user.email);await page.locator('input[type=password]').fill(password);await page.getByRole('button',{name:'Login',exact:true}).click();
 await page.getByRole('button',{name:'Financial Reports Profit, expenses and refunds'}).click();
 const panel=page.getByRole('region',{name:'Recorded payments and debt'});await panel.waitFor();
 const end=new Date(Date.now()+60000).toISOString().slice(0,19);
 await panel.getByLabel('Payment report end (UTC)').fill(end);
 await panel.getByRole('button',{name:'Read recorded payments',exact:true}).click();
 const native=panel.getByRole('table',{name:'Original cash units, separately for each currency',exact:true});
 await native.getByRole('cell',{name:'11.5000 USD',exact:true}).waitFor();
 const revenue=panel.getByRole('table',{name:'Billed revenue, separately from payments',exact:true});
 await revenue.getByRole('cell',{name:'1.50 USD',exact:true}).waitFor();
 await revenue.getByRole('cell',{name:'2.00 USD',exact:true}).waitFor();
 const events=panel.getByRole('table',{name:'Original payment, collection and refund events',exact:true});
 assert.equal(await events.getByRole('row').count(),3);
 await events.getByText('Original payment refund',{exact:true}).waitFor();
 assert.equal(await panel.getByRole('button',{name:'Older payment events'}).isDisabled(),true);
 // Hold an actual authenticated persisted snapshot while real logout retires it.
 hold=true;await panel.getByRole('button',{name:'Read recorded payments',exact:true}).click();await held;
 await page.getByRole('button',{name:'Log out',exact:true}).first().click();await page.getByRole('button',{name:'Login',exact:true}).waitFor();
 releaseResolve();await page.waitForTimeout(200);
 assert.equal(await page.getByRole('region',{name:'Recorded payments and debt'}).count(),0);
 await page.locator('input[type=email]').fill(other.user.email);await page.locator('input[type=password]').fill(password);await page.getByRole('button',{name:'Login',exact:true}).click();
 await page.getByRole('region',{name:'Recorded payments and debt'}).waitFor(); // Existing report deep link survives logout/login.
 const otherPanel=page.getByRole('region',{name:'Recorded payments and debt'});await otherPanel.waitFor();
 assert.equal(await otherPanel.getByRole('table').count(),0);
 await otherPanel.getByRole('button',{name:'Read recorded payments',exact:true}).click();await otherPanel.getByText('No recorded events in this period.',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Log out',exact:true}).first().click();await page.getByRole('button',{name:'Login',exact:true}).waitFor();
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(out+'/'+kind+'-result.json',JSON.stringify({browser:kind,version:browser.version(),synthetic_only:true,real_BO_login_navigation_API_persistence:true,original_sale:'17.25',partial_refund:'-5.75',native_cash_net:'11.50',saved_tax:'1.50',saved_cost:'2.00',actual_lost_old_identity_response_retired:true,other_tenant_empty:true,actual_logout:true,physical_provider_acceptance:false,errors,unexpected},null,2)+'\n');console.log(kind+' actual recorded payment and identity retirement journey passes');
} catch(e){if(page){writeFileSync(out+'/'+kind+'-failure-text.txt',(await page.locator('body').innerText()).slice(0,18000));await page.screenshot({path:out+'/'+kind+'-failure.png',fullPage:true}).catch(()=>{})}throw e}finally{closing=true;await context?.close();await browser.close()}
