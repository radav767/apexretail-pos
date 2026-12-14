/** Coordinator-only real IndexedDB primitive acceptance. No app/provider posting. */
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const name=process.argv[2];assert.ok(['chromium','firefox'].includes(name));
const artifact=dirname(fileURLToPath(import.meta.url)),repo=resolve(artifact,'../..'),resultFile=artifact+'/'+name+'-proposal-discovery.json';assert.ok(!existsSync(resultFile),'Preserve old browser evidence before rerunning');
const require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript');assert.equal(ts.version,'6.0.3');
const sources=Object.fromEntries(['protocol','store'].map(file=>['/'+file+'.js',ts.transpileModule(readFileSync(file==='store'?artifact+'/integration-proposal/store.ts':repo+'/pos-web/src/splitCapture/protocol.ts','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022}}).outputText.replaceAll("'./protocol.ts'","'./protocol.js'")]));
const server=createServer((request,response)=>{if(sources[request.url]){response.setHeader('Content-Type','text/javascript');response.end(sources[request.url]);return}response.setHeader('Content-Type','text/html');response.end('<!doctype html><title>Isolated split storage fixture</title>');});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin='http://127.0.0.1:'+server.address().port;let browser;
try{
 if(name==='firefox')process.env.PLAYWRIGHT_BROWSERS_PATH='/tmp/apex-phase11-browser-cache-20261129';
 browser=await (name==='firefox'?firefox:chromium).launch(name==='chromium'?{headless:true,executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell'}:{headless:true});
 const context=await browser.newContext();await context.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
 const pages=await Promise.all([context.newPage(),context.newPage()]);
 for(const page of pages){await page.goto(origin);await page.evaluate(async()=>{const p=await import('/protocol.js'),{SplitCaptureStore}=await import('/store.js');window.fixture={p,store:new SplitCaptureStore()};});}
 const result=await pages[0].evaluate(async()=>{
  const {p,store}=window.fixture,id=n=>`00000000-0000-0000-0000-${String(n).padStart(12,'0')}`;
  const scope={company:id(1),actorType:'employee',actorId:id(2),branch:id(3),device:id(4),revision:1};
  const make=async(s,n)=>p.makeFrame(s,'original-cart-'+n,{contract_version:'split-capture-v1',original_v2:{contract_version:'split-v2',client_sale_id:id(n),company_id:s.company,branch_id:s.branch,device_id:s.device,assignment_revision:s.revision},review_input:{client_sale_id:id(n),company_id:s.company,branch_id:s.branch,device_id:s.device,assignment_revision:s.revision},expected_review_sha256:'a'.repeat(64),review_expires_at:'2026-12-06T23:59:59Z'});
  const original=await make(scope,10),older=await make({...scope,branch:id(5),device:id(6),revision:4},11),otherActor=await make({...scope,actorId:id(7)},12),otherTenant=await make({...scope,company:id(8)},13);
  for(const frame of [original,older,otherActor,otherTenant])await store.acquire(frame);
  const rows=await store.listActorPending(scope);if(rows.length!==2||!rows.some(row=>row.body_json===original.body_json)||!rows.some(row=>row.body_json===older.body_json))throw Error('Original actor-scoped register discovery differs');
  for(const frame of [original,older,otherActor,otherTenant])if((await store.load(frame.scope)).body_json!==frame.body_json)throw Error('Readonly discovery changed retained bytes');
  let rejected=false;try{await store.listActorPending({...scope,actorId:'malformed'})}catch{rejected=true}if(!rejected)throw Error('Malformed actor prefix accepted');
  return {older_register_discovered:true,other_actor_tenant_excluded:true,exact_retained_bodies_unchanged:true,invalid_actor_rejected:true};
 });
 const report={...result,synthetic_only:true,browser:name,browser_version:browser.version(),real_indexeddb:true,proposal_only:true,no_network_posting:true,not_first_party_shell_acceptance:true};writeFileSync(resultFile,JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve))}
