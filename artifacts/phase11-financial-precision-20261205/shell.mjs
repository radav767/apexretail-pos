import {spawnSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join,extname} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const BO='https://backoffice.apexpos.cloud',API='http://127.0.0.1:18139/api',root='/api/inventory/workflows',out='artifacts/phase11-financial-precision-20261205',built=JSON.parse(readFileSync('/tmp/phase11-financial-precision-build.json','utf8')),kind=process.env.PHASE11_ACCEPTANCE_BROWSER;
assert.ok(['chromium','firefox'].includes(kind));for(const [file,hash] of Object.entries(built.input_sha256))assert.equal(createHash('sha256').update(readFileSync(file)).digest('hex'),hash,'Rebuild changed application source');
async function api(path,body,token,method=body?'POST':'GET'){const r=await fetch(API+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});assert.ok(r.ok,`${path}: ${r.status} ${(await r.clone().text()).slice(0,160)}`);return (r.headers.get('content-type')||'').includes('json')?r.json():Buffer.from(await r.arrayBuffer())}
const password='Synthetic-Precision-123!',register=(places)=>api('/auth/register',{owner_name:'Synthetic precision owner',owner_pin:'1234',business_name:'Synthetic precision acceptance',business_type:'Retail',country:'Zimbabwe',phone:'000000000',email:'precision-'+crypto.randomUUID()+'@example.com',password,confirm_password:password,base_currency_code:places===0?'JPY':'USD',base_currency_symbol:places===0?'¥':'$',base_currency_decimal_places:places});
const tenant=await register(0),other=await register(2);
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

 page=await context.newPage();
 for(const [who,supported] of [[tenant,false],[other,true]]) {
  await page.goto(BO+'?page=inventory&inventory_tab=workflows&workflow_tab=purchasing');
  await page.locator('input[type=email]').fill(who.user.email);await page.locator('input[type=password]').fill(password);await page.getByRole('button',{name:'Login',exact:true}).click();
  await page.getByRole('button',{name:'Log out',exact:true}).first().waitFor();await page.goto(BO+'?page=inventory&inventory_tab=workflows&workflow_tab=purchasing');
  const workspace=page.getByRole('region',{name:'Purchasing, counts and documents'});await workspace.waitFor();await page.waitForFunction(()=>document.querySelector('section[aria-label="Purchasing, counts and documents"]')?.getAttribute('aria-busy')==='false');
  await workspace.getByRole('heading',{name:'Purchase order draft',exact:true}).waitFor();await workspace.getByRole('button',{name:'Save new PO draft',exact:true}).waitFor();
  if(supported){await workspace.getByRole('group',{name:'Purchase tax, ETA and original currency',exact:true}).waitFor();assert.equal(await workspace.getByText(/require a configured two-decimal base currency/).count(),0)}
  else {await workspace.getByText(/require a configured two-decimal base currency/).waitFor();assert.equal(await workspace.getByRole('group',{name:'Purchase tax, ETA and original currency',exact:true}).count(),0)}
  await page.getByRole('button',{name:'Log out',exact:true}).first().click();await page.getByRole('button',{name:'Login',exact:true}).waitFor();
 }
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
 writeFileSync(out+'/'+kind+'-result.json',JSON.stringify({browser:kind,version:browser.version(),synthetic_only:true,real_BO_login_navigation_API_persistence:true,current_zero_base_v2_unavailable_reason:true,legacy_draft_entry_preserved:true,real_logout_then_two_base_v2_available_test_only:true,no_financial_posting_or_currency_mutation:true,errors,unexpected},null,2)+'\n');console.log(kind+' actual financial precision capability journey passes');
} catch(e){if(page){writeFileSync(out+'/'+kind+'-failure-text.txt',(await page.locator('body').innerText()).slice(0,18000));await page.screenshot({path:out+'/'+kind+'-failure.png',fullPage:true}).catch(()=>{})}throw e}finally{closing=true;await context?.close();await browser.close()}
