import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const directory=process.argv[2];const {SplitCollectionCommands}=await import(pathToFileURL(directory+'/splitCollectionCommand.js'));const {splitCollectionPaymentRows}=await import(pathToFileURL(directory+'/splitCollectionReceipt.js'));
const company='11111111-1111-4111-8111-111111111111',sale='22222222-2222-4222-8222-222222222222',request='33333333-3333-4333-8333-333333333333',device='44444444-4444-4444-8444-444444444444',shift='55555555-5555-4555-8555-555555555555',branch='66666666-6666-4666-8666-666666666666';
const body={contract_version:'split-collection-refund-v1',request_id:request,company_id:company,original_sale_id:sale,branch_id:branch,device_id:device,assignment_revision:1,shift_id:shift,reason:'Synthetic original return',items:[{sale_item_id:request,quantity:'1'}],expected_total:'12.00',expected_debt_reduction:'2.00',expected_original_cash_base:'8.00',expected_collected_cash_base:'2.00',allocations:[{source_kind:'tender',source_id:device,source_command_hash:'a'.repeat(64),payment_currency_code:'X0',payment_places_snapshot:0,exchange_rate_id:null,exchange_rate_snapshot:'3',amount_base:'8.00',amount_original:'24'},{source_kind:'collection',source_id:shift,source_command_hash:'b'.repeat(64),payment_currency_code:'X4',payment_places_snapshot:4,exchange_rate_id:null,exchange_rate_snapshot:'2.00005',amount_base:'2.00',amount_original:'4.0001'}]};
function store(){const map=new Map();return {getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v)}}
const queues=new Map();async function lock(key,fn){const prior=queues.get(key)??Promise.resolve();let release;const mine=new Promise(r=>{release=r});queues.set(key,mine);await prior;try{return await fn()}finally{release()}}
let cases=0;
{
 const storage=store(),commands=new SplitCollectionCommands(company,sale,'employee:alice',storage,lock),input=structuredClone(body);await commands.prepare(input,0);const retained=storage.getItem(commands.key);input.items[0].quantity='999';assert.equal(storage.getItem(commands.key),retained);assert.deepEqual(await commands.prepare(body,0),body);assert.equal(storage.getItem(commands.key),retained);cases++;
 const stranger=new SplitCollectionCommands(company,sale,'employee:bob',storage,lock);await assert.rejects(()=>stranger.prepare(body,1));assert.equal(storage.getItem(commands.key),retained);cases++;
 const response={contract_version:'split-collection-refund-v1',request_id:request,provider_invoked:false,sale:{id:branch,client_sale_id:request,company_id:company,original_sale_id:sale,status:'refunded',payment_method:'split_collection_refund'}};
 await assert.rejects(()=>commands.confirm({...response,request_id:device}));await assert.rejects(()=>stranger.confirm(response));assert.equal(storage.getItem(commands.key),retained);await commands.confirm(response);await commands.confirm(response);assert.equal(commands.load().pending,undefined);await assert.rejects(()=>commands.prepare({...body,request_id:device},0));cases++;
}
{
 const storage=store(),a=new SplitCollectionCommands(company,sale,'employee:alice',storage,lock),b=new SplitCollectionCommands(company,sale,'employee:alice',storage,lock);const responses=await Promise.allSettled([a.prepare(body,0),b.prepare({...body,request_id:device},0)]);assert.equal(responses.filter(r=>r.status==='fulfilled').length,1);assert.equal(a.load().pending.body.request_id,request);cases++;
}
{
 const storage=store(),commands=new SplitCollectionCommands(company,sale,'employee:alice',storage,lock);storage.setItem(commands.lockKey,JSON.stringify({generation:1,pending:{original:'unchanged'}}));await assert.rejects(()=>commands.prepare(body,0));assert.equal(storage.getItem(commands.key),null);assert.deepEqual(JSON.parse(storage.getItem(commands.lockKey)).pending,{original:'unchanged'});cases++;
}
{
 const storage=store();let current=true;const changedLock=async(key,operation)=>{current=false;return operation()};const stale=new SplitCollectionCommands(company,sale,'employee:alice',storage,changedLock,()=>current);await assert.rejects(()=>stale.prepare(body,0));assert.equal(storage.getItem(stale.key),null);cases++;
 const commands=new SplitCollectionCommands(company,sale,'employee:alice',storage,lock);await commands.prepare(body,0);const original=storage.getItem(commands.key);current=true;
 await assert.rejects(()=>stale.confirm({contract_version:'split-collection-refund-v1',request_id:request,provider_invoked:false,sale:{id:branch,client_sale_id:request,company_id:company,original_sale_id:sale,status:'refunded',payment_method:'split_collection_refund'}}));assert.equal(storage.getItem(commands.key),original);cases++;
}
{
 const value={version:'split-collection-receipt-v1',scope:'recorded accounting only',provider_confirmed:false,original_sale_id:sale,base_code:'USD',debt_reduction_base:'2.00',original_cash_refund_base:'8.00',collected_cash_refund_base:'2.00',legs:body.allocations.map(r=>({source_kind:r.source_kind,source_id:r.source_id,currency_code:r.payment_currency_code,currency_places:r.payment_places_snapshot,amount_base:r.amount_base,amount_original:r.amount_original,rate:r.exchange_rate_snapshot}))};
 const rows=splitCollectionPaymentRows(value,'-12.00');assert(rows.some(r=>r[0]==='Original cash tender'&&r[1]==='24 X0'));assert(rows.some(r=>r[0]==='Original cash collection'&&r[1]==='4.0001 X4'));assert(rows.some(r=>r[0]==='Debt reduction'&&r[1]==='2.00 USD'));cases++;
 for(const bad of [{...value,debt_reduction_base:'1.99'},{...value,provider_confirmed:true},{...value,legs:[...value.legs,value.legs[0]]},{...value,legs:[{...value.legs[0],currency_places:null},value.legs[1]]}])assert.equal(splitCollectionPaymentRows(bad,'-12')[0][1],'UNAVAILABLE');cases++;
}
console.log(JSON.stringify({passed:cases,scope:'pure retained-command and receipt helpers only',browser_or_hardware_acceptance:false}));
