import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const BO='https://backoffice.apexpos.cloud',API='http://127.0.0.1:18139/api',root='/api/inventory/workflows',out='artifacts/phase11-tax-detail-basis-20261205',built=JSON.parse(readFileSync('/tmp/phase11-tax-detail-basis-build.json','utf8')),kind=process.env.PHASE11_ACCEPTANCE_BROWSER;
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
let context,page,closing=false;const errors=[],unexpected=[];
try {
 context=await browser.newContext({viewport:{width:1440,height:1100}});
 context.on('page',p=>p.on('pageerror',e=>errors.push(String(e).slice(0,180))));
 await context.route('**/*',async route=>{try{
  const req=route.request(),u=new URL(req.url());if(u.origin!==BO){unexpected.push(u.origin);return await route.abort()}
  if(u.pathname.startsWith('/api/')){const headers={...req.headers(),origin:BO};delete headers.host;return await route.fulfill({response:await route.fetch({url:'http://127.0.0.1:18139'+u.pathname+u.search,headers})})}
  const dir=join(built.source,'backoffice/dist'),file=resolve(dir,'.'+u.pathname);assert.ok(file.startsWith(dir));let body;try{body=readFileSync(file)}catch{body=readFileSync(join(dir,'index.html'))}
  return await route.fulfill({body,contentType:{'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.ico':'image/x-icon','.webmanifest':'application/manifest+json'}[extname(file)]||'text/html'});
 }catch(e){if(!closing)errors.push('Synthetic route failed: '+e.name);await route.abort().catch(()=>{})}});
 page=await context.newPage();await page.goto(BO);await page.locator('input[type=email]').fill(tenant.user.email);await page.locator('input[type=password]').fill(password);await page.getByRole('button',{name:'Login',exact:true}).click();
 const basis=page.getByRole('region',{name:'Saved tax and cost basis'});
 // Section has an accessible name and is exposed as a region.
 await basis.waitFor();
 for(const [label,value] of [['Net tax billed','1.50'],['Net sales excluding tax','10.00'],['Gross profit excluding tax','8.00']]){const card=basis.locator('article').filter({has:page.getByText(label,{exact:true})});await card.getByText('$'+value,{exact:true}).waitFor()}

 await page.getByRole('button',{name:/^Net Sales \(including tax\)/}).click();
 const dialog=page.getByRole('dialog');await dialog.getByRole('columnheader',{name:'Net excluding tax',exact:true}).waitFor();
 await dialog.getByRole('columnheader',{name:'Profit excluding tax',exact:true}).waitFor();
 const downloading=page.waitForEvent('download');await dialog.getByRole('button',{name:'Export contributing sales CSV',exact:true}).click();const download=await downloading;const csv=readFileSync(await download.path(),'utf8');assert.ok(csv.includes('saved_tax_billed_available'));assert.ok(csv.includes('saved_gross_profit_ex_tax'));assert.ok(csv.includes('TOTAL'));
 await dialog.getByRole('button',{name:'Close contributing sales',exact:true}).click();
 await page.getByRole('button',{name:/^Sales Analytics/}).click();const trends=page.getByRole('heading',{name:'Revenue comparison',exact:true}).locator('xpath=../..').locator('..');await trends.getByRole('columnheader',{name:'Net excluding tax',exact:true}).waitFor();await trends.getByRole('cell',{name:'$10.00',exact:true}).waitFor();await page.getByRole('button',{name:'← Back to Dashboard',exact:true}).click();
 await page.getByRole('button',{name:/^Top Products/}).click();await page.getByRole('heading',{name:'Top products',exact:true}).waitFor();await page.getByRole('cell',{name:'$10.00',exact:true}).first().waitFor();await page.getByRole('button',{name:'← Back to Dashboard',exact:true}).click();
 await page.getByRole('button',{name:'Financial Reports Profit, expenses and refunds'}).click();
 const summary=page.getByRole('region',{name:'Financial and profit summary'});await summary.waitFor();
 for(const [label,value] of [['Net tax billed','1.50'],['Net sales excluding tax','10.00'],['Gross profit excluding tax','8.00']]){await summary.locator('article').filter({has:page.getByText(label,{exact:true})}).getByText('$'+value,{exact:true}).waitFor()}
 await page.getByRole('button',{name:'Log out',exact:true}).first().click();await page.getByRole('button',{name:'Login',exact:true}).waitFor();
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(out+'/'+kind+'-result.json',JSON.stringify({browser:kind,version:browser.version(),synthetic_only:true,real_BO_login_navigation_API_persistence:true,original_sale:'17.25',original_partial_refund:'-5.75',net_tax:'1.50',net_ex_tax:'10.00',profit_ex_tax:'8.00',dashboard_reports_parity:true,ranked_trend_drilldown_and_actual_csv_download:true,actual_logout:true,physical_fiscal_provider_acceptance:false,errors,unexpected},null,2)+'\n');console.log(kind+' actual tax basis dashboard/report journey passes');
} catch(e){if(page){writeFileSync(out+'/'+kind+'-failure-text.txt',(await page.locator('body').innerText()).slice(0,18000));await page.screenshot({path:out+'/'+kind+'-failure.png',fullPage:true}).catch(()=>{})}throw e}finally{closing=true;await context?.close();await browser.close()}
