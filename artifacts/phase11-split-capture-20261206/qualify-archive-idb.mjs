/** Coordinator-only real IndexedDB primitive acceptance. No app/provider posting. */
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium,firefox} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
const name=process.argv[2];assert.ok(['chromium','firefox'].includes(name));
const artifact=dirname(fileURLToPath(import.meta.url)),repo=resolve(artifact,'../..'),resultFile=artifact+'/'+name+'-archive-idb.json';assert.ok(!existsSync(resultFile),'Preserve old browser evidence before rerunning');
const require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript');assert.equal(ts.version,'6.0.3');
const sources=Object.fromEntries(['protocol','store','archivedCaptureStore'].map(file=>['/'+file+'.js',ts.transpileModule(readFileSync(file==='archivedCaptureStore'?artifact+'/archive-read-proposal-v2/'+file+'.ts':repo+'/pos-web/src/splitCapture/'+file+'.ts','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022}}).outputText.replaceAll("'./protocol.ts'","'./protocol.js'")]));
const server=createServer((request,response)=>{if(sources[request.url]){response.setHeader('Content-Type','text/javascript');response.end(sources[request.url]);return}response.setHeader('Content-Type','text/html');response.end('<!doctype html><title>Isolated split storage fixture</title>');});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin='http://127.0.0.1:'+server.address().port;let browser;
try{
 if(name==='firefox')process.env.PLAYWRIGHT_BROWSERS_PATH='/tmp/apex-phase11-browser-cache-20261129';
 browser=await (name==='firefox'?firefox:chromium).launch(name==='chromium'?{headless:true,executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell'}:{headless:true});
 const context=await browser.newContext();await context.route('**/*',route=>route.request().url().startsWith(origin+'/')?route.continue():route.abort());
 const pages=await Promise.all([context.newPage(),context.newPage()]);
 for(const page of pages){await page.goto(origin);await page.evaluate(async()=>{const p=await import('/protocol.js'),{SplitCaptureStore}=await import('/store.js');window.fixture={p,store:new SplitCaptureStore()};});}
 const checks=await pages[0].evaluate(async()=>{
  const {p,store}=window.fixture,{ArchivedCaptureStore}=await import('/archivedCaptureStore.js'),reader=new ArchivedCaptureStore();
  const id=n=>'00000000-0000-0000-0000-'+String(n).padStart(12,'0'),scope={company:id(1),actorType:'employee',actorId:id(2),branch:id(3),device:id(4),revision:1};
  const empty=await reader.page(scope);if(empty.rows.length||empty.next)throw Error('Absent archive should be empty');if((await indexedDB.databases()).some(row=>row.name==='apexpos_split_capture_v1'))throw Error('Readonly discovery created missing database');
  const make=async(s,n)=>p.makeFrame(s,'original-cart-'+n,{contract_version:'split-capture-v1',original_v2:{contract_version:'split-v2',client_sale_id:id(n),company_id:s.company,branch_id:s.branch,device_id:s.device,assignment_revision:s.revision},review_input:{client_sale_id:id(n),company_id:s.company,branch_id:s.branch,device_id:s.device,assignment_revision:s.revision},expected_review_sha256:'a'.repeat(64),review_expires_at:'2026-12-14T00:00:00Z'});
  for(let i=1;i<=25;i++){const frame=await make({...scope,revision:i},100+i);await store.acquire(frame);await store.archive(frame,'committed',{local_not_trusted:'never_print_me'})}
  for(const [s,n] of [[{...scope,actorId:id(7)},301],[{...scope,company:id(8)},302]]){const frame=await make(s,n);await store.acquire(frame);await store.archive(frame,'committed',{})}
  const pending=await make(scope,999);await store.acquire(pending);const body=pending.body_json;
  const all=async()=>{const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('apexpos_split_capture_v1');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});try{return await new Promise((resolve,reject)=>{const tx=db.transaction('evidence','readonly'),r=tx.objectStore('evidence').getAll();r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)})}finally{db.close()}};
  const before=await p.sha256(JSON.stringify(await all()));let next=null,rows=[],pageCount=0;
  do{const page=await reader.page(scope,next,10);rows.push(...page.rows);next=page.next;pageCount++;if(pageCount>4)throw Error('Archive cursor did not advance')}while(next);
  if(rows.length!==25||pageCount!==3||rows.some(row=>row.scope.actorId!==scope.actorId||row.scope.company!==scope.company)||!rows.some(row=>row.scope.revision===25))throw Error('Archive actor/tenant/older-register pagination differs');
  if(JSON.stringify(rows).includes('never_print_me')||JSON.stringify(rows).includes('body_json'))throw Error('Archive discovery exposed saved bodies');
  for(const [after,limit] of [['foreign-prefix',10],[[scope.company,scope.actorType,scope.actorId].join(':')+':bad',10],[null,0],[null,21]]){let failed=false;try{await reader.page(scope,after,limit)}catch{failed=true}if(!failed)throw Error('Invalid archive cursor/bound accepted')}
  if(before!==await p.sha256(JSON.stringify(await all()))||(await store.load(scope)).body_json!==body)throw Error('Readonly discovery changed archive/newer pending');
  const current=rows.find(row=>row.scope.revision===1),frame=await reader.original(scope,current.client_sale_id);if(await p.sha256(frame.body_json)!==frame.body_sha256)throw Error('Original archive proof differs');
  const db=await new Promise(resolve=>{const r=indexedDB.open('apexpos_split_capture_v1');r.onsuccess=()=>resolve(r.result)});
  try{await new Promise((resolve,reject)=>{const tx=db.transaction('evidence','readwrite'),object=tx.objectStore('evidence'),r=object.get(current.evidence_key);r.onsuccess=()=>{const row=r.result;row.original.body_json+=' ';object.put(row)};tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error)})}finally{db.close()}
  let rejected=false;try{await reader.original(scope,current.client_sale_id)}catch{rejected=true}if(!rejected)throw Error('Corrupt original archive was accepted');if((await store.load(scope)).body_json!==body)throw Error('Rejected archive damaged newer pending');
  return {absent_archive_no_creation:true,three_pages_25_originals:true,older_register_metadata:true,other_actor_tenant_excluded:true,no_local_body_or_outcome_exposed:true,cursor_bounds_rejected:true,readonly_archive_and_pending_bytes_preserved:true,corrupt_original_rejected_without_pending_mutation:true};
 });
 const result={...checks,synthetic_only:true,browser:name,browser_version:browser.version(),real_indexeddb:true,no_API_or_provider:true,unapplied_proposal:true,not_first_party_shell_acceptance:true};writeFileSync(resultFile,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve))}
