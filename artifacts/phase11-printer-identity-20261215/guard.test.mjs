/** Actual proposed transport/queue source; only native/browser/API boundaries record calls. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
import {webcrypto} from 'node:crypto';
import test from 'node:test';
const require=createRequire(import.meta.url);
const ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript/lib/typescript.js');
const root=new URL('./proposal/pos-web/src/printing/',import.meta.url);
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return{promise,resolve,reject}}
function evaluate(name,imports,globals={}){
 const source=readFileSync(new URL(name,root),'utf8');
 const compiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.deepEqual(compiled.diagnostics,[]);
 const module={exports:{}};
 vm.runInNewContext(compiled.outputText,{module,exports:module.exports,require:name=>{assert.ok(Object.hasOwn(imports,name),'Unexpected import '+name);return imports[name]},crypto:webcrypto,...globals},{filename:name});
 return module.exports;
}
function fixture(platform='android'){
 let generation=0,caller=true,statusCalls=0;
 const calls=[],status=deferred(),output=deferred();let holdOutput=false;
 const scope=()=>{const initial=generation;return{isCurrent:()=>initial===generation}};
 const plugin={getStatus(){statusCalls++;return status.promise},async printReceipt(options){calls.push({kind:'raw',options});if(holdOutput)await output.promise},async launchSystemPrint(options){calls.push({kind:'system',options});if(holdOutput)await output.promise}};
 let popup;
 const window={open(){calls.push({kind:'popup-open'});return popup}};
 const printer=evaluate('printerConfig.ts',{'@capacitor/core':{Capacitor:{getPlatform:()=>platform},registerPlugin:name=>{assert.equal(name,'ApexPrinter');return plugin}},'./context':{createPrintScope:scope}},{window});
 const options={config:{enabled:true,connectionType:'bluetooth',selectedPrinterId:'synthetic-printer',selectedPrinterName:'Synthetic',paperWidth:'80mm',copies:2,autoPrint:false,cutPaper:false},html:'<p>Original synthetic receipt</p>',rawDataBase64:'T3JpZ2luYWw=',jobName:'Original synthetic job'};
 const ready=()=>status.resolve({bridgeAvailable:true,webViewAvailable:true,networkPrinting:true});
 return{printer,options,calls,status,output,ready,scope,window,setPopup(value){popup=value},retire(){generation++},callerCurrent:()=>caller,retireCaller(){caller=false},holdOutput(){holdOutput=true},statusCalls:()=>statusCalls};
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
test('native raw: identity retired during actual bridge await dispatches nothing',async()=>{
 const f=fixture(),original=JSON.stringify(f.options);const task=f.printer.sendReceiptToPrinter(f.options);
 assert.equal(f.statusCalls(),1);f.retire();f.ready();await assert.rejects(task,/Print context changed/);assert.deepEqual(f.calls,[]);assert.equal(JSON.stringify(f.options),original);
});
test('native system: caller scope retired during bridge await dispatches nothing',async()=>{
 const f=fixture();f.options.config.connectionType='system';const task=f.printer.sendReceiptToPrinter({...f.options,isCurrent:f.callerCurrent});
 f.retireCaller();f.ready();await assert.rejects(task,/Print context changed/);assert.deepEqual(f.calls,[]);
});
test('caller returning true cannot bypass the transport identity scope',async()=>{
 const f=fixture(),task=f.printer.sendReceiptToPrinter({...f.options,isCurrent:()=>true});f.retire();f.ready();await assert.rejects(task,/Print context changed/);assert.equal(f.calls.length,0);
});
test('caller false or throwing fails before any bridge preparation/output',async()=>{
 for(const guard of [()=>false,()=>{throw Error('Synthetic caller retired')}]){
  const f=fixture();await assert.rejects(f.printer.sendReceiptToPrinter({...f.options,isCurrent:guard}));assert.equal(f.statusCalls(),0);assert.deepEqual(f.calls,[]);
 }
});
test('current native raw dispatches exactly the original bytes/config once',async()=>{
 const f=fixture(),original=JSON.stringify(f.options);const task=f.printer.sendReceiptToPrinter({...f.options,isCurrent:f.callerCurrent});f.ready();await task;
 assert.equal(f.calls.length,1);assert.equal(f.calls[0].kind,'raw');assert.deepEqual(JSON.parse(JSON.stringify(f.calls[0].options)),{connectionType:'bluetooth',printerId:'synthetic-printer',copies:2,rawDataBase64:'T3JpZ2luYWw='});assert.equal(JSON.stringify(f.options),original);
});
test('current native system dispatches unchanged original HTML/name once',async()=>{
 const f=fixture();f.options.config.connectionType='system';const task=f.printer.sendReceiptToPrinter(f.options);f.ready();await task;
 assert.deepEqual(JSON.parse(JSON.stringify(f.calls)),[{kind:'system',options:{jobName:f.options.jobName,html:f.options.html}}]);
});
test('bridge rejection and unavailable bridge never dispatch or fall back',async()=>{
 const rejected=fixture(),task=rejected.printer.sendReceiptToPrinter(rejected.options);rejected.status.reject(Error('Synthetic bridge unavailable'));await assert.rejects(task,/Synthetic bridge unavailable/);assert.deepEqual(rejected.calls,[]);
 const missing=fixture(),other=missing.printer.sendReceiptToPrinter(missing.options);missing.status.resolve({bridgeAvailable:false,webViewAvailable:true});await assert.rejects(other,/not ready/);assert.deepEqual(missing.calls,[]);
});
test('unsupported network and desktop direct paths remain denied',async()=>{
 const network=fixture();network.options.config.connectionType='network';const task=network.printer.sendReceiptToPrinter(network.options);network.status.resolve({bridgeAvailable:true,webViewAvailable:true,networkPrinting:false});await assert.rejects(task,/LAN printing needs/);assert.deepEqual(network.calls,[]);
 const desktop=fixture('web');desktop.options.config.connectionType='system';desktop.options.config.selectedPrinterId='desktop:synthetic';await assert.rejects(desktop.printer.sendReceiptToPrinter(desktop.options),/original authenticated print job/);assert.deepEqual(desktop.calls,[]);
});
test('context retirement after native handoff is unconfirmed, never auto-repeated',async()=>{
 const f=fixture();f.holdOutput();const task=f.printer.sendReceiptToPrinter(f.options);f.ready();await tick();assert.equal(f.calls.length,1);f.retire();f.output.resolve();await assert.rejects(task,/Print context changed/);assert.equal(f.calls.length,1);
});
test('browser scope change at popup open closes it before writing or printing',async()=>{
 const f=fixture('web');f.options.config.connectionType='system';let writes=0,prints=0,closed=0;
 const popup={document:{write(){writes++},close(){}},focus(){},print(){prints++},close(){closed++}};
 f.window.open=()=>{f.retire();return popup};await assert.rejects(f.printer.sendReceiptToPrinter(f.options),/Print context changed/);assert.equal(writes,0);assert.equal(prints,0);assert.equal(closed,1);
});
test('browser scope change during preparation closes old popup before print',async()=>{
 const f=fixture('web');f.options.config.connectionType='system';const calls=[];
 f.setPopup({document:{write(html){calls.push(['write',html])},close(){calls.push(['document-close']);f.retire()}},focus(){calls.push(['focus'])},print(){calls.push(['print'])},close(){calls.push(['popup-close'])}});
 await assert.rejects(f.printer.sendReceiptToPrinter(f.options),/Print context changed/);assert.deepEqual(calls,[['write',f.options.html],['document-close'],['popup-close']]);
});
test('current browser original output path is preserved',async()=>{
 const f=fixture('web');f.options.config.connectionType='system';const calls=[];
 f.setPopup({document:{write(html){calls.push(['write',html])},close(){calls.push(['document-close'])}},focus(){calls.push(['focus'])},print(){calls.push(['print'])},close(){calls.push(['popup-close'])}});
 await f.printer.sendReceiptToPrinter(f.options);assert.deepEqual(calls,[['write',f.options.html],['document-close'],['focus'],['print']]);
});
test('actual queue forwards original scope through bridge await and preserves job/proof',async()=>{
 const f=fixture(),posts=[];const client={async post(path,body){posts.push({path,body});return{data:{}}}};
 const queue=evaluate('queue.ts',{'../api/client':{api:client},'./receiptFormatter':{buildReceiptHtml:()=>'<p>Frozen</p>',buildEscPosPayload:()=>new Uint8Array([1,2,3]),encodeBase64:()=>'AQID'},'./printerConfig':{sendReceiptToPrinter:f.printer.sendReceiptToPrinter},'./context':{createPrintScope:f.scope},'./desktopDelivery':{deliverDesktopJob(){throw Error('Desktop path is separately guarded')}}});
 const job={id:'synthetic-job',station_id:'station',sale_id:'sale',kind:'receipt',status:'pending',payload:{printer:{transport:'bluetooth',address:'synthetic-printer',paper_width:'80mm',name:'Synthetic'},receipt_number:'Original'},payload_hash:'original-hash',attempts:0,last_error:null,created_at:'2026-12-14T00:00:00Z'},original=JSON.stringify(job);
 const task=queue.deliverJob(job,{client});await tick();assert.equal(f.statusCalls(),1);assert.equal(posts.length,2);assert.equal(posts[0].body.token,posts[1].body.token);f.retire();f.ready();await assert.rejects(task,/Print context changed/);assert.deepEqual(f.calls,[]);assert.equal(posts.length,2);assert.equal(JSON.stringify(job),original);
});
test('actual current queue keeps original claim/ready/result and frozen payload',async()=>{
 const f=fixture(),posts=[];const client={async post(path,body){posts.push({path,body});return{data:{}}}};
 const queue=evaluate('queue.ts',{'../api/client':{api:client},'./receiptFormatter':{buildReceiptHtml:()=>'<p>Frozen</p>',buildEscPosPayload:()=>new Uint8Array([1,2,3]),encodeBase64:()=>'AQID'},'./printerConfig':{sendReceiptToPrinter:f.printer.sendReceiptToPrinter},'./context':{createPrintScope:f.scope},'./desktopDelivery':{deliverDesktopJob(){throw Error('Not this path')}}});
 const job={id:'synthetic-success-job',station_id:'station',sale_id:'sale',kind:'receipt',status:'pending',payload:{printer:{transport:'usb',address:'synthetic-printer',paper_width:'58mm',name:'Synthetic'},receipt_number:'Original'},payload_hash:'original-hash',attempts:0,last_error:null,created_at:'2026-12-14T00:00:00Z'},original=JSON.stringify(job);
 const task=queue.deliverJob(job,{client});await tick();f.ready();await task;assert.equal(f.calls.length,1);assert.equal(posts.length,3);assert.ok(posts[0].path.endsWith('/claim'));assert.ok(posts[1].path.endsWith('/ready'));assert.ok(posts[2].path.endsWith('/result'));assert.equal(posts[2].body.outcome,'submitted');assert.equal(posts[0].body.token,posts[1].body.token);assert.equal(posts[1].body.token,posts[2].body.token);assert.equal(JSON.stringify(job),original);assert.equal(f.calls[0].options.rawDataBase64,'AQID');
});
