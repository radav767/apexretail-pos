import {readFileSync,writeFileSync,mkdtempSync,existsSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const state=JSON.parse(readFileSync('/tmp/phase11-collection-atomic-build.json','utf8')),source=join(state.source,'pos-web'),out=mkdtempSync('/tmp/apex-c11-frontend-tests-');
assert.equal(process.version,'v20.20.2');writeFileSync(join(out,'package.json'),'{"type":"module"}');
const tests=['deviceIdentity','refundCommand','collectionRefundCommand','receiptDiscounts','collectionReceipts'];
for(const file of ['src/deviceIdentity.ts','src/refundCommand.ts','src/collectionRefundCommand.ts','src/printing/collectionReceipt.ts','src/printing/receiptFormatter.ts'])assert.equal(createHash('sha256').update(readFileSync(join(source,file))).digest('hex'),createHash('sha256').update(readFileSync(join(process.cwd(),'pos-web',file))).digest('hex'),'Rebuild the final source before accepting tests');
const compile=spawnSync(join(source,'node_modules/.bin/tsc'),['--ignoreConfig','--target','ES2023','--module','NodeNext','--moduleResolution','NodeNext','--lib','ES2023,DOM','--types','node','--skipLibCheck','--allowImportingTsExtensions','--rewriteRelativeImportExtensions','--outDir',out,...tests.map(t=>join(source,`tests/${t}.test.ts`))],{cwd:source,encoding:'utf8'});
assert.equal(compile.status,0,compile.stdout+compile.stderr);
const fixture=resolve('artifacts/phase11-collection-atomic-20261129/chromium-receipt-fixture.json');assert.ok(existsSync(fixture),'Real persisted browser/API receipt fixture required');
let log='';for(const t of tests){const r=spawnSync(process.execPath,[join(out,`tests/${t}.test.js`)],{cwd:source,env:{PATH:'/usr/local/bin:/usr/bin:/bin',HOME:'/tmp',PHASE11_COLLECTION_RECEIPT_FIXTURE:fixture},encoding:'utf8'});log+=r.stdout+r.stderr;assert.equal(r.status,0,t+': '+r.stdout+r.stderr)}
writeFileSync('artifacts/phase11-collection-atomic-20261129/frontend-tests.log',log);console.log('Legacy/new command fencing and original receipt HTML/58mm/80mm tests passed');
