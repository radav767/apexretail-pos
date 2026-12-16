/** Execute exact proposed App functions with deferred setters/archive boundaries.
 * No React/browser/DB/provider acceptance; no duplicated financial calculator.
 */
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync} from 'node:fs';
import {dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID,createHash} from 'node:crypto';
import vm from 'node:vm';
const out=dirname(fileURLToPath(import.meta.url)),require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript');assert.equal(ts.version,'6.0.3');
const app=readFileSync(out+'/proposal/App.tsx','utf8'),ast=ts.createSourceFile('App.tsx',app,ts.ScriptTarget.ES2023,true,ts.ScriptKind.TSX);
function extract(name){const found=[];function visit(node){if(ts.isFunctionDeclaration(node)&&node.name?.text===name)found.push(node.getText(ast));ts.forEachChild(node,visit)}visit(ast);assert.equal(found.length,1);return found[0]}
const classSource=readFileSync('/tmp/apexpos-phase11-programme-split-ui/pos-web/src/splitCapture/cartGeneration.ts','utf8');
function js(source){return ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2023,module:ts.ModuleKind.CommonJS}}).outputText}
const base={exports:{},crypto:{randomUUID},console};vm.createContext(base);vm.runInContext(js(classSource),base);const CartGeneration=base.exports.CartGeneration;
const fields={setCartRaw:'cart',setSaleDiscountRaw:'discount',setDiscountAuthorizationTokenRaw:'authorization',setSelectedCreditCustomerRaw:'creditCustomer',setPricingCustomerRaw:'pricingCustomer',setAmountReceivedRaw:'amount'};
function harness(){const state={cart:['original'],discount:'3',authorization:'ephemeral',creditCustomer:'original-customer',pricingCustomer:'original-tier',amount:'10'},queue=[],generation=new CartGeneration();
 const c={checkoutGeneration:generation,...Object.fromEntries(Object.entries(fields).map(([setter,key])=>[setter,operation=>queue.push(()=>{state[key]=operation(state[key])})]))};vm.createContext(c);vm.runInContext(js(extract('resetOriginalCheckout')),c);return {state,queue,generation,c,flush(){for(const f of queue.splice(0))f()}}}
let cases=0;
{
 const legacy=extract('submitSale');
 for(const forbidden of ['splitCheckoutGate','splitStore','browserCheckoutLock','indexedDB','navigator.locks'])assert.equal(legacy.includes(forbidden),false,'Legacy admission must not depend on unqualified split capabilities: '+forbidden);
 for(const preserved of ['await api.post("/sales", payload)','await canCreateOfflineSale()','await completeOfflineSale()','saleSubmissionInFlightRef.current = false','checkoutGeneration.isCurrent(originalCheckoutView)'])assert.equal(legacy.includes(preserved),true,'Existing admission/offline/reset guard remains: '+preserved);
 assert.match(app,/const newSplitPostingQualified\s*=\s*false/);
 const original=readFileSync(out+'/baseline/App.tsx','utf8');
 assert.equal(original.includes('await canCreateOfflineSale()'),true);
 cases++;
}

{
 const h=harness(),old=h.generation.read();assert.equal(h.c.resetOriginalCheckout(old,()=>true),true);assert.notEqual(h.generation.read().cart_instance,old.cart_instance);h.flush();assert.equal(h.state.cart.length,0);assert.equal(h.state.discount,'0');assert.equal(h.state.authorization,'');assert.equal(h.state.creditCustomer,null);assert.equal(h.state.pricingCustomer,null);assert.equal(h.state.amount,'');cases++;
}
{
 const h=harness(),old=h.generation.read();assert.equal(h.c.resetOriginalCheckout(old,()=>true),true);h.generation.changed();const newer={cart:['newer'],discount:'7',authorization:'newer-ephemeral',creditCustomer:'newer-customer',pricingCustomer:'newer-tier',amount:'23'};Object.assign(h.state,newer);h.flush();assert.deepEqual(h.state,newer);cases++;
}
{
 const h=harness(),old=h.generation.read();h.generation.newCart();assert.equal(h.c.resetOriginalCheckout(old,()=>true),false);assert.equal(h.queue.length,0);const current=h.generation.read();assert.equal(h.c.resetOriginalCheckout(current,()=>false),false);assert.equal(h.generation.isCurrent(current),true);cases++;
}
async function receiptCase({retire=false,archiveRead=false}={}){
 const h=harness(),old=h.generation.read(),key='a'.repeat(64),newKey='b'.repeat(64),snapshot={id:'synthetic-saved',receipt_number:'SYNTHETIC-ORIGINAL',business_name:'Frozen original',items:[{name:'Original name',quantity:'1',line_total:'2.00'}],total_amount:'2.00',base_currency_code:'USD'};
 let current=true,cartKey=key,resolveArchive,shown=null,archived=null,receipt=null,notice=0;
 const pending=new Promise(resolve=>{resolveArchive=resolve});
 Object.assign(h.c,{splitContext:{scope:{company:'synthetic',actorId:'same-actor'}},currentSplitScope:()=>current,createPrintScope:()=>({isCurrent:()=>current}),captureReceiptSnapshot:()=>structuredClone(snapshot),setCaptureReceipt:value=>{shown=value},setReceipt:value=>{receipt=value},setReceiptItems:()=>{},archiveReceiptSnapshot:async value=>{archived=value;await pending},captureViews:{current:new Map([[key,old]])},splitCart:{currentCartKey:()=>cartKey},mayClearOriginalCart:(a,b,identity)=>a===b&&identity,printerConfig:{autoPrint:true,enabled:true},setPrinterNotice:()=>{notice++},getApiErrorMessage:(_e,message)=>message,buildReceiptSnapshot:()=>{throw Error('Mutable receipt reconstruction forbidden')},scheduleSalePrint:()=>{throw Error('Generic current job reconstruction forbidden')},printReceiptSnapshot:()=>{throw Error('Archive/recovery must not automatically print')}});
 vm.runInContext(js(extract('showOriginalCapture')),h.c);
 const result={sale:{id:'synthetic-saved',receipt_number:'SYNTHETIC-ORIGINAL'}},operation=h.c.showOriginalCapture(result,archiveRead?null:key,!archiveRead);
 assert.equal(shown.snapshot.business_name,'Frozen original');assert.equal(receipt,result.sale);assert.equal(JSON.stringify(archived),JSON.stringify(snapshot));
 if(retire)current=false;
 else if(!archiveRead){h.generation.changed();h.state.cart=['newer-cart'];cartKey=newKey}
 resolveArchive();await operation;
 assert.equal(h.queue.length,0,'Receipt visibility/archive cannot authorize clearing a changed or archived-read cart');
 assert.equal(h.generation.isCurrent(archiveRead?old:h.generation.read()),true);
 assert.equal(notice,retire?0:1);assert.equal(shown.snapshot.business_name,'Frozen original');cases++;
}
await receiptCase();await receiptCase({retire:true});await receiptCase({archiveRead:true});
const result={proposal_only:true,cases,App_source_sha256:createHash('sha256').update(app).digest('hex'),exact_proposed_functions_executed:['resetOriginalCheckout','showOriginalCapture'],deferred_new_cart_not_erased:true,identical_new_instance_not_erased:true,frozen_receipt_always_exposed_and_archived:true,archived_read_never_clears_or_automatically_prints:true,retired_identity_no_late_notice:true,legacy_submit_has_no_unqualified_split_capability_dependency:true,new_split_posting_enabled:false,React_browser_DB_provider_or_first_party_acceptance:false};writeFileSync(out+'/proposal-behavior-result.json',JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));
