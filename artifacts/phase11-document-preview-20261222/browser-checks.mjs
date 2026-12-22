import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
const results=[],url='http://127.0.0.1:5198/ordinary-fixture.html?fixture=workflow&workflow_tab=documents&pending=1&keep=original';
for(const [name,engine] of Object.entries({chromium,firefox})){
 const browser=await engine.launch({headless:true,executablePath:name==='chromium'?'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell':'/tmp/apex-phase11-browser-cache-20261129/firefox-1572/firefox/firefox'});
 const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 const preview=page.locator('iframe[title="Saved document preview"]');const sale=()=>page.getByRole('button',{name:'sale · 55555555',exact:true});const quotation=()=>page.getByRole('button',{name:'quotation · 99999999',exact:true});
 async function check(label,run){try{await run();results.push({browser:name,case:label,passed:true});console.log(name,label,'PASS')}catch(error){results.push({browser:name,case:label,passed:false,error:String(error)});throw error}finally{writeFileSync(new URL('./browser-results.json',import.meta.url),JSON.stringify(results,null,2)+'\n')}}
 async function pending(){return page.evaluate(()=>sessionStorage.getItem(window.fixtureIds.pendingKey))}
 async function expectPreview(text){await page.waitForFunction(text=>document.querySelector('iframe[title="Saved document preview"]')?.getAttribute('srcdoc')?.includes(text),text)}
 try{
  await check('saved HTML bookmark reload/back/forward preserves pending bytes; GET only',async()=>{
   await page.goto(url);const original=await pending();await sale().click();await expectPreview('Original sale document');assert.match(page.url(),/workflow_record=55555555/);
   assert.equal(await preview.getAttribute('sandbox'),'');await page.reload();await expectPreview('Original sale document');await quotation().click();await expectPreview('Original quotation document');await page.goBack();await expectPreview('Original sale document');await page.goForward();await expectPreview('Original quotation document');assert.equal(await pending(),original);assert.match(page.url(),/keep=original/);assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);
  });
  await check('slow earlier preview cannot replace later selected document',async()=>{
   await page.goto(url);await page.evaluate(()=>window.holdPreview=true);await sale().click();await page.waitForFunction(()=>typeof window.releasePreview==='function');await quotation().click();await expectPreview('Original quotation document');await page.evaluate(()=>window.releasePreview());await page.waitForTimeout(100);assert.match(await preview.getAttribute('srcdoc'),/Original quotation document/);
  });
  await check('tab navigation discards in-flight preview without resending pending request',async()=>{
   await page.goto(url);const original=await pending();await page.evaluate(()=>window.holdPreview=true);await sale().click();await page.waitForFunction(()=>typeof window.releasePreview==='function');await page.getByRole('button',{name:'counts',exact:true}).click();await page.evaluate(()=>window.releasePreview());await page.waitForTimeout(100);assert.equal(await preview.count(),0);assert.equal(await pending(),original);assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);
  });
  await check('failed read ends loading and same saved record retries without new document',async()=>{
   await page.goto(url);await page.evaluate(()=>window.failPreview=true);await sale().click();await page.getByText('Cannot load this saved record or preview.',{exact:false}).waitFor();assert.equal(await page.getByText('Loading saved record…',{exact:true}).count(),0);assert.equal(await preview.count(),0);await page.evaluate(()=>window.failPreview=false);await sale().click();await expectPreview('Original sale document');assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);
  });
  await check('affected E63 saved-output bookmark and retained-request navigation',async()=>{
   await page.goto(url);const original=await pending();await page.getByRole('region',{name:'Saved document outputs'}).getByRole('button').click();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();await page.getByRole('button',{name:'counts',exact:true}).click();await page.goBack();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();await page.reload();await page.getByRole('button',{name:'Download saved output',exact:true}).waitFor();assert.equal(await pending(),original);assert.equal(await page.evaluate(()=>window.fixtureCalls.some(c=>c.method!=='get')),false);
  });
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
}
