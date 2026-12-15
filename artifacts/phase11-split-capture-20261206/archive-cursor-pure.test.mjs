/** New bounded cursor regression only; no browser or provider acceptance. */
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync,mkdtempSync} from 'node:fs';
import {dirname,resolve,join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath,pathToFileURL} from 'node:url';
const artifact=dirname(fileURLToPath(import.meta.url)),repo=resolve(artifact,'../..'),require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript');assert.equal(ts.version,'6.0.3');const out=mkdtempSync(join(tmpdir(),'apex-archive-cursor-'));writeFileSync(join(out,'package.json'),'{"type":"module"}');
for(const name of ['protocol','archivedCaptureStore']){const path=name==='protocol'?repo+'/pos-web/src/splitCapture/protocol.ts':artifact+'/'+(process.argv.includes('--before')?'archive-read-proposal':'archive-read-proposal-v2')+'/'+name+'.ts',compiled=ts.transpileModule(readFileSync(path,'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);writeFileSync(join(out,name+'.js'),compiled.outputText.replaceAll("'./protocol.ts'","'./protocol.js'"));}
const {ArchivedCaptureStore,validateArchiveContinuation}=await import(pathToFileURL(join(out,'archivedCaptureStore.js'))),id=n=>'00000000-0000-0000-0000-'+String(n).padStart(12,'0'),scope={company:id(1),actorType:'employee',actorId:id(2),branch:id(3),device:id(4),revision:1},start=[scope.company,scope.actorType,scope.actorId].join(':')+':';
test('same-actor malformed continuation is rejected before any IDB access',async()=>{let opens=0;const store=new ArchivedCaptureStore({open:()=>{opens++;throw Error('storage accessed')}});await assert.rejects(()=>store.page(scope,start+'bad'),/cursor is invalid/);assert.equal(opens,0)});
if(!process.argv.includes('--before')){
test('valid older register continuation survives; malformed/foreign/noncanonical cursors rejected',()=>{const valid=start+[id(9),id(10),'12',id(11)].join(':');assert.doesNotThrow(()=>validateArchiveContinuation(scope,valid));assert.doesNotThrow(()=>validateArchiveContinuation(scope,null));for(const invalid of [start+[id(9),id(10),'012',id(11)].join(':'),start+[id(9),id(10),'1e1',id(11)].join(':'),start+[id(9),id(10),'0',id(11)].join(':'),start+'bad',valid+':extra',valid.replace(scope.actorId,id(99)),start+'x'.repeat(1025)])assert.throws(()=>validateArchiveContinuation(scope,invalid),/cursor is invalid/)});
}
