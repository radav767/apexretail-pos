import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const dir=process.argv[2],{clearAuthenticationPreservingDeviceIdentity}=await import(pathToFileURL(dir+'/deviceIdentity.js')),{RefundCommands}=await import(pathToFileURL(dir+'/refundCommand.js'));
const company='11111111-1111-4111-8111-111111111111',sale='22222222-2222-4222-8222-222222222222',scope=company+':'+sale,combined='apexpos_split_collection_refund_v1:'+scope;
function store(){const map=new Map();return {get length(){return map.size},key:n=>[...map.keys()][n]??null,getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k),clear:()=>map.clear()}}
const lock=async(key,fn)=>fn();let passed=0;
{
 const storage=store(),retained=['apexpos_refund_command_v1:'+scope,combined,'apexretail_unpaid_order_outbox_v1:synthetic','apexretail_print_intents_v1'];
 for(const [n,key] of retained.entries())storage.setItem(key,JSON.stringify({synthetic:n}));storage.setItem('device_id','synthetic-register');storage.setItem('token','synthetic-current-auth');const before=retained.map(k=>storage.getItem(k));clearAuthenticationPreservingDeviceIdentity(storage);assert.equal(storage.getItem('token'),null);assert.equal(storage.getItem('device_id'),'synthetic-register');assert.deepEqual(retained.map(k=>storage.getItem(k)),before);passed++;
}
{
 const storage=store(),old=new RefundCommands(company,'employee:alice',sale,storage,lock),body={company_id:company,original_sale_id:sale,reason:'Synthetic old request',items:[{sale_item_id:company,quantity:'1'}]};storage.setItem(combined,JSON.stringify({generation:1,pending:{actor:'employee:alice',body:{request_id:sale}}}));await assert.rejects(()=>old.prepare(body,0));assert.equal(storage.getItem('apexpos_refund_command_v1:'+scope),null);passed++;
 const fresh=new RefundCommands(company,'employee:alice',sale,storage,lock);await assert.rejects(()=>fresh.prepare(body,0));passed++;
}
{
 const storage=store(),old=new RefundCommands(company,'employee:alice',sale,storage,lock),body={company_id:company,original_sale_id:sale,reason:'Synthetic committed legacy recovery',items:[{sale_item_id:company,quantity:'1'}]},pending=await old.prepare(body,0);storage.setItem(combined,JSON.stringify({generation:2,last_confirmed:sale}));const combinedBytes=storage.getItem(combined);await old.confirm({id:company,company_id:company,original_sale_id:sale,client_sale_id:pending.request_id,status:'refunded'});assert.equal(old.load().pending,undefined);assert.equal(storage.getItem(combined),combinedBytes);await assert.rejects(()=>old.prepare(body,2));passed++;
}
console.log(JSON.stringify({passed,scope:'patched real logout retention and reciprocal legacy command interlock only',browser_or_api_acceptance:false}));
