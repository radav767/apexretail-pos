import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
const results=[],url='http://127.0.0.1:5200/operator-fixture.html?workflow_tab=documents';
for(const [name,engine] of Object.entries({chromium,firefox})){
 const browser=await engine.launch({headless:true,executablePath:name==='chromium'?'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell':'/tmp/apex-phase11-browser-cache-20261129/firefox-1572/firefox/firefox'});
 const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
 async function check(label,run){try{await run();results.push({browser:name,case:label,passed:true});console.log(name,label,'PASS')}catch(error){results.push({browser:name,case:label,passed:false,error:String(error)});throw error}finally{writeFileSync(new URL('./browser-results.json',import.meta.url),JSON.stringify(results,null,2)+'\n')}}
 const panel=()=>page.getByRole('region',{name:'Share original document',exact:true});
 async function prepare(){await page.goto(url);await page.getByRole('region',{name:'Saved document outputs'}).getByRole('button').click();await panel().getByRole('button',{name:'Prepare original PDF for sharing',exact:true}).click();await panel().getByText('Original PDF verified and prepared. No message has been sent.',{exact:true}).waitFor();await panel().getByRole('checkbox').check()}
 async function unchanged(){assert.equal(await page.evaluate(()=>window.operatorFixture.http.some(x=>x.method!=='get')),false);assert.equal(await page.evaluate(()=>window.operatorFixture.compose.length),0)}
 try{
 await check('assembled saved output reaches file share with original PDF bytes and no API writes',async()=>{
  await prepare();await panel().getByRole('button',{name:'Share verified original PDF',exact:true}).click();await panel().getByText('System share request accepted. Delivery is not confirmed.',{exact:true}).waitFor();const value=await page.evaluate(()=>({shares:window.operatorFixture.shares,text:window.operatorFixture.expectedText}));assert.equal(value.shares.length,1);assert.equal(value.shares[0].text,value.text);assert.equal(value.shares[0].type,'application/pdf');assert.equal(value.shares[0].name,'apexpos-document-88888888-8888-4888-8888-888888888888.pdf');await unchanged();
 });
 await check('cancelled OS share remains unconfirmed and needs an explicit second operator action',async()=>{
  await prepare();await page.evaluate(()=>window.operatorFixture.mode='cancel');await panel().getByRole('button',{name:'Share verified original PDF',exact:true}).click();await panel().getByText('Sharing cancelled. No delivery was confirmed.',{exact:true}).waitFor();await page.waitForTimeout(200);assert.equal(await page.evaluate(()=>window.operatorFixture.shares.length),1);await page.evaluate(()=>window.operatorFixture.mode='success');await panel().getByRole('button',{name:'Share verified original PDF',exact:true}).click();await panel().getByText('System share request accepted. Delivery is not confirmed.',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.operatorFixture.shares.length),2);await unchanged();
 });
 await check('unsupported file sharing downloads the same PDF for explicit manual WhatsApp attachment',async()=>{
  await prepare();await page.evaluate(()=>window.operatorFixture.fileSharing=false);await panel().getByRole('button',{name:'Share verified original PDF',exact:true}).click();await panel().getByText('File sharing is unavailable here. Download the verified PDF, then attach it manually in WhatsApp.',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.operatorFixture.shares.length),0);const downloading=page.waitForEvent('download');await panel().getByRole('button',{name:'Download verified PDF for attachment',exact:true}).click();const download=await downloading;assert.equal(readFileSync(await download.path(),'utf8'),await page.evaluate(()=>window.operatorFixture.expectedText));await panel().getByRole('button',{name:'Open WhatsApp compose — attach PDF manually',exact:true}).click();await panel().getByText('WhatsApp compose requested. Select the intended recipient and attach the downloaded original PDF. Delivery is not confirmed.',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.operatorFixture.compose.length),1);assert.equal(await page.evaluate(()=>window.operatorFixture.http.some(x=>x.method!=='get')),false);
 });
 assert.deepEqual(errors,[]);
 }finally{await browser.close()}
}
