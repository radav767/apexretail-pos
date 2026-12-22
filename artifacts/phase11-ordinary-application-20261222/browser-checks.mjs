import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
const origin='http://127.0.0.1:5197/ordinary-fixture.html';
const results=[];const resultFile=new URL(`./browser-results-${new Date().toISOString().replace(/[:.]/g,'-')}.json`,import.meta.url);
for(const [name,engine] of Object.entries({chromium,firefox})){
 const browser=await engine.launch({headless:true,executablePath:name==='chromium'?'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell':'/tmp/apex-phase11-browser-cache-20261129/firefox-1572/firefox/firefox'});const page=await browser.newPage();
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 // No production URL, provider or external application is reachable from this fixture.
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 async function check(label,run){if(process.argv.includes('--workflow-only')&&!label.startsWith('workflow '))return;if(process.env.PHASE11_UI_SKIP_CATALOGUE==='1'&&name==='chromium'&&/^(units:|barcode labels:)/.test(label))return;const at=Date.now();try{await run();results.push({browser:name,case:label,passed:true,ms:Date.now()-at});console.log(name,label,'PASS')}catch(error){results.push({browser:name,case:label,passed:false,error:String(error)});console.log(name,label,'FAIL',String(error));throw error}finally{writeFileSync(resultFile,JSON.stringify(results,null,2)+'\n')}}
 try{
 await check('units: page two keyboard choice and existing conversion form',async()=>{
  await page.goto(origin+'?fixture=products&feature=units');await page.getByRole('button',{name:'Next products',exact:true}).click();
  await page.getByRole('button',{name:'Select Product 25',exact:true}).waitFor();const search=page.getByRole('searchbox',{name:/Management product/});await search.fill('SKU30');
  await page.getByRole('button',{name:'Select Product 30',exact:true}).waitFor();await search.press('Enter');
  await page.getByRole('button',{name:'Edit conversion',exact:true}).waitFor();assert.match(await page.locator('.unit-conversion-card').innerText(),/1 case.*=.*12 each/s);
  await page.getByRole('button',{name:'Edit conversion',exact:true}).click();await page.getByRole('button',{name:'Update Product',exact:true}).waitFor();
 });
 await check('barcode labels: inactive filter, exact search, preview and explicit clear',async()=>{
  await page.goto(origin+'?fixture=products&feature=barcode-labels');await page.getByRole('combobox',{name:'Catalogue state'}).selectOption('inactive');
  const search=page.getByRole('searchbox',{name:/Management product/});await search.fill('BAR62');await page.getByRole('button',{name:'Select Product 62',exact:true}).click();
  assert.equal(await page.locator('.barcode-label-grid article').count(),1);assert.match(await page.locator('.barcode-label-grid article').innerText(),/Product 62.*BAR62/s);
  await page.getByRole('combobox',{name:'Catalogue state'}).selectOption('active');await page.getByText('Saved product is outside the current management filter or unavailable.',{exact:false}).waitFor();
  assert.equal(await page.locator('.barcode-label-grid article').count(),1);
  await page.getByRole('button',{name:'Clear Management product',exact:true}).click();assert.equal(await page.locator('.barcode-label-grid article').count(),70);
  assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);
 });
 await check('ten settings sections, bookmark and units workspace link',async()=>{
  await page.goto(origin+'?fixture=settings&keep=original');const groups=page.getByRole('region',{name:'Settings sections'});await groups.waitFor();assert.equal(await groups.getByRole('button').count(),10);
  await groups.getByRole('button',{name:/Products & Inventory/}).click();assert.match(page.url(),/settings_group=products-inventory/);
  await page.reload();await page.getByRole('region',{name:'Products & Inventory'}).getByRole('button',{name:/Units/}).click();await page.getByRole('searchbox',{name:/Management product/}).waitFor();assert.match(page.url(),/keep=original/);
 });
 await check('workflow saved output bookmark, back/forward and retained request unchanged',async()=>{
  await page.goto(origin+'?fixture=workflow&workflow_tab=documents&pending=1&keep=original');const key=await page.evaluate(()=>window.fixtureIds.pendingKey);const original=await page.evaluate(key=>sessionStorage.getItem(key),key);
  const outputs=page.getByRole('region',{name:'Saved document outputs'});await outputs.getByRole('button').click();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();assert.match(page.url(),/workflow_record=44444444/);
  await page.getByRole('button',{name:'counts',exact:true}).click();assert.doesNotMatch(page.url(),/workflow_record=/);await page.goBack();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();
  await page.reload();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();assert.equal(await page.evaluate(key=>sessionStorage.getItem(key),key),original);
  await page.getByRole('complementary',{name:'Retained workflow request'}).getByText(/POST \/inventory\/workflows\/templates/).waitFor();assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);assert.match(page.url(),/keep=original/);
 });
 await check('credit note has a separate refund ID, original sale reused for invoice',async()=>{
  await page.goto(origin+'?fixture=business');const button=page.getByRole('button',{name:'Prepare original business document copy'});await button.click();
  await page.getByRole('combobox',{name:'Business document purpose'}).selectOption('customer_credit_note');assert.equal(await button.isDisabled(),true);
  await page.getByRole('textbox',{name:'Original refund ID'}).fill('not-a-refund');assert.equal(await button.isDisabled(),true);
  await page.getByRole('textbox',{name:'Original refund ID'}).fill('99999999-9999-4999-8999-999999999999');await button.click();
  await page.getByRole('combobox',{name:'Business document purpose'}).selectOption('customer_invoice_copy');await button.click();
  const sends=await page.evaluate(()=>window.fixtureSends);assert.deepEqual(sends.map(x=>[x.body.source_kind,x.body.source_id]),[['sale','44444444-4444-4444-8444-444444444444'],['refund','99999999-9999-4999-8999-999999999999'],['sale','44444444-4444-4444-8444-444444444444']]);
 });
 await check('email controls: invalid address blocked, original output and history, unknown outcome retained',async()=>{
  await page.goto(origin+'?fixture=mail');await page.getByRole('button',{name:/View mail history/}).waitFor();const record=page.getByRole('button',{name:'Record recipient permission'});
  await page.getByRole('textbox',{name:'Document-copy email recipient'}).fill('invalid');await page.getByRole('checkbox').check();assert.equal(await record.isDisabled(),true);
  await page.getByRole('textbox',{name:'Document-copy email recipient'}).fill('fixture@example.invalid');await page.getByRole('checkbox').check();await record.click();
  await page.getByRole('combobox',{name:'Existing email recipient permission'}).selectOption('66666666-6666-4666-8666-666666666666');await page.getByRole('button',{name:'Queue original PDF email — no delivery claim',exact:true}).click();
  await page.getByRole('button',{name:/View mail history/}).click();await page.getByRole('region',{name:'Original mail event history'}).getByText(/Connection ended before outcome/).waitFor();
  assert.equal(await page.getByRole('button',{name:'Request linked original copy'}).count(),0);const sends=await page.evaluate(()=>window.fixtureSends);assert.equal(sends[1].body.output_id,'44444444-4444-4444-8444-444444444444');
 });
 await check('WhatsApp original PDF preparation, permission and manual compose intent',async()=>{
  await page.goto(origin+'?fixture=share');const compose=page.getByRole('button',{name:'Open WhatsApp compose — attach PDF manually',exact:true});assert.equal(await compose.isDisabled(),true);
  await page.getByRole('button',{name:'Prepare original PDF for sharing',exact:true}).click();await page.getByText('Original PDF verified and prepared. No message has been sent.').waitFor();await page.getByRole('checkbox').check();await compose.click();
  const sends=await page.evaluate(()=>window.fixtureSends);assert.equal(sends.length,1);assert.match(sends[0].handoff,/^https:\/\/wa.me\/\?text=/);await page.getByText(/Delivery is not confirmed/).waitFor();
 });
 await check('customer display: cart, unchanged heartbeat, changed total, narrow reflow and clear',async()=>{
  await page.setViewportSize({width:320,height:700});await page.goto(origin+'?fixture=display');await page.getByRole('heading',{name:'Waiting for checkout'}).waitFor();
  await page.evaluate(()=>{window.displayChannel=new BroadcastChannel('apexpos-customer-display-v1:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa');window.displaySnapshot={lines:[{name:'Long item '.repeat(16),quantity:'2 each',amount:'6.50'}],subtotal:'6.50',tax:'0.00',total:'6.50',currency:'USD',discount:'0.00'};window.displayChannel.postMessage({kind:'cart',sequence:1,snapshot:window.displaySnapshot})});
  await page.getByRole('status').getByText('1 sale items. Total USD 6.50.',{exact:true}).waitFor();await page.getByLabel('Quantity 2 each',{exact:true}).waitFor();
  await page.evaluate(()=>{window.displayMutations=0;new MutationObserver(rows=>window.displayMutations+=rows.length).observe(document.querySelector('.customer-display'),{childList:true,subtree:true,characterData:true});window.displayChannel.postMessage({kind:'cart',sequence:2,snapshot:window.displaySnapshot})});
  await page.waitForTimeout(200);assert.equal(await page.evaluate(()=>window.displayMutations),0);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.evaluate(()=>window.displayChannel.postMessage({kind:'cart',sequence:3,snapshot:{...window.displaySnapshot,total:'9.75'}}));await page.getByRole('status').getByText('1 sale items. Total USD 9.75.',{exact:true}).waitFor();
  await page.evaluate(()=>window.displayChannel.postMessage({kind:'clear'}));await page.getByRole('heading',{name:'Waiting for checkout'}).waitFor();await page.setViewportSize({width:1280,height:900});
 });
 assert.deepEqual(errors,[],'browser runtime errors');
 }finally{await browser.close()}
}
