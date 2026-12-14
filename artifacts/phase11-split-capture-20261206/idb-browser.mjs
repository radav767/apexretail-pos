/** Coordinator-only real IndexedDB primitive acceptance. No app/provider posting. */
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const name=process.argv[2];assert.ok(['chromium','firefox'].includes(name));
const artifact=dirname(fileURLToPath(import.meta.url)),repo=resolve(artifact,'../..'),resultFile=artifact+'/'+name+'-idb.json';assert.ok(!existsSync(resultFile),'Preserve old browser evidence before rerunning');
const require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript');assert.equal(ts.version,'6.0.3');
const sources=Object.fromEntries(['protocol','store'].map(file=>['/'+file+'.js',ts.transpileModule(readFileSync(repo+'/pos-web/src/splitCapture/'+file+'.ts','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022}}).outputText.replaceAll("'./protocol.ts'","'./protocol.js'")]));
const server=createServer((request,response)=>{if(sources[request.url]){response.setHeader('Content-Type','text/javascript');response.end(sources[request.url]);return}response.setHeader('Content-Type','text/html');response.end('<!doctype html><title>Isolated split storage fixture</title>');});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin='http://127.0.0.1:'+server.address().port;let browser;
try{
 if(name==='firefox')process.env.PLAYWRIGHT_BROWSERS_PATH='/tmp/apex-phase11-browser-cache-20261129';
 browser=await (name==='firefox'?firefox:chromium).launch(name==='chromium'?{headless:true,executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell'}:{headless:true});
 const context=await browser.newContext();await context.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
 const pages=await Promise.all([context.newPage(),context.newPage()]);
 for(const page of pages){await page.goto(origin);await page.evaluate(async()=>{const p=await import('/protocol.js'),{SplitCaptureStore}=await import('/store.js');window.fixture={p,store:new SplitCaptureStore()};});}
 const id=n=>`00000000-0000-0000-0000-${String(n).padStart(12,'0')}`,scope={company:id(1),actorType:'employee',actorId:id(2),branch:id(3),device:id(4),revision:1};
 function body(n){return{contract_version:'split-capture-v1',original_v2:{contract_version:'split-v2',client_sale_id:id(n),company_id:id(1),branch_id:id(3),device_id:id(4),assignment_revision:1},review_input:{client_sale_id:id(n),company_id:id(1),branch_id:id(3),device_id:id(4),assignment_revision:1},expected_review_sha256:'a'.repeat(64),review_expires_at:'2026-12-06T23:59:59Z'}}
 const frames=await Promise.all(pages.map((page,i)=>page.evaluate(async value=>window.fixture.p.makeFrame(value.scope,'original-cart',value.body),{scope,body:body(10+i)})));
 const race=await Promise.allSettled(pages.map((page,i)=>page.evaluate(async frame=>window.fixture.store.acquire(frame),frames[i])));assert.equal(race.filter(row=>row.status==='fulfilled').length,1);assert.equal(race.filter(row=>row.status==='rejected').length,1);
 const winner=race.find(row=>row.status==='fulfilled').value;
 const read=await Promise.all(pages.map(page=>page.evaluate(scope=>window.fixture.store.load(scope),scope)));assert.equal(read[0].body_json,winner.body_json);assert.equal(read[1].body_json,winner.body_json);
 await pages[0].evaluate(async frame=>window.fixture.store.archive(frame,'committed',{safe:'original-public-response'}),winner);
 const newer=await pages[1].evaluate(async value=>window.fixture.p.makeFrame(value.scope,'newer-cart',value.body),{scope,body:body(12)});await pages[1].evaluate(frame=>window.fixture.store.acquire(frame),newer);
 await assert.rejects(()=>pages[0].evaluate(async frame=>window.fixture.store.archive(frame,'committed',{safe:'late-response'}),winner));
 const retained=await pages[0].evaluate(scope=>window.fixture.store.load(scope),scope);assert.equal(retained.body_json,newer.body_json);
 await assert.rejects(()=>pages[1].evaluate(async frame=>window.fixture.store.archive(frame,'committed',{token:'must-not-be-persisted'}),newer));
 assert.equal((await pages[1].evaluate(scope=>window.fixture.store.load(scope),scope)).body_json,newer.body_json);
 const result={synthetic_only:true,browser:name,browser_version:browser.version(),real_indexeddb:true,independent_tabs:2,competing_cas_one_winner:true,old_ack_cannot_delete_newer:true,credential_outcome_rejected:true,no_network_posting:true,not_first_party_shell_acceptance:true};writeFileSync(resultFile,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve))}
