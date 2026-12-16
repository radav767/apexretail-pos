/** Original C10 root-checkout adapter. No shared App/legacy DTO/queue mutation. */
import {boundedJSON,scopeKey,sha256,verifyFrame,SplitCaptureError} from './protocol.ts';
import type {Frame,Scope} from './protocol.ts';
export type CartLine={id:string;variant_id?:string|null;name:string;variant_name?:string|null;product_type?:string|null;unit?:string|null;selling_unit:string;quantity:string;selling_price:string;line_total:string;line_discount_amount?:string|null;base_selling_price:string};
export type CheckoutDraft={scope:Scope;cart_instance:string;view_revision:number;items:CartLine[];customer:{id:string;name:string;price_level_name?:string|null}|null;shift:{id:string;status:string}|null;discount_amount:string;sale_discount_amount:string;tax:{name:string;rate:string;inclusive:boolean};currency:{version:number;base_code:string;base_places:number};source_kind:'cart';manager_approval_active:boolean;legacy_request_unresolved:boolean};
const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const decimal=/^-?\d+(?:\.\d+)?$/;
function exact(value:unknown){if(typeof value!=='string'||value.length>64||!decimal.test(value))throw new SplitCaptureError('Original decimal strings are required; reload the cart');return value}
/** Intentionally picks public cart fields; credentials/media/costs are never hashed or retained. */
export function checkoutSource(draft:CheckoutDraft){
 scopeKey(draft.scope);
 if(!uuid.test(draft.cart_instance)||!Number.isSafeInteger(draft.view_revision)||draft.view_revision<0)throw new SplitCaptureError('A current original cart generation is required');
 if(draft.source_kind!=='cart')throw new SplitCaptureError('Saved quotations and other settlement sources use their own original workflow');
 if(draft.items.length<1||draft.items.length>100)throw new SplitCaptureError('Split checkout requires 1–100 original positions');
 if(draft.currency.base_places!==2||!Number.isSafeInteger(draft.currency.version)||draft.currency.version<1||!/^[A-Z0-9]{3,8}$/.test(draft.currency.base_code))throw new SplitCaptureError('Split checkout requires a current two-decimal base currency configuration');
 if(draft.manager_approval_active)throw new SplitCaptureError('Complete the original manager-approved checkout; its authorization cannot move to split capture');
 if(draft.legacy_request_unresolved)throw new SplitCaptureError('Recover the original unresolved checkout before starting another payment');
 if(!draft.shift||draft.shift.status!=='open'||!uuid.test(draft.shift.id))throw new SplitCaptureError('An original current cashier shift is required');
 if(draft.customer&&!uuid.test(draft.customer.id))throw new SplitCaptureError('Select a current customer');
 const positions=new Set<string>();
 const items=draft.items.map(item=>{
  if(!uuid.test(item.id)||item.variant_id&&!uuid.test(item.variant_id))throw new SplitCaptureError('Original product/variant identity is required');
  const identity=item.id+':'+(item.variant_id||'');if(positions.has(identity))throw new SplitCaptureError('Repeated effective positions are not qualified for split capture');positions.add(identity);
  if(['composite','bundle','recipe'].includes(item.product_type||''))throw new SplitCaptureError('Recipes and bundles remain unavailable for split capture');
  const unit=item.unit||'each';if(!['each','kg','g','litre','ml'].includes(unit)||item.selling_unit!==unit)throw new SplitCaptureError('Only the configured original base unit is qualified for split capture');
  return {product_id:item.id,variant_id:item.variant_id||null,name:item.name,variant_name:item.variant_name||null,product_type:item.product_type||'standard',quantity:exact(item.quantity),selling_unit:item.selling_unit,unit_price:exact(item.selling_price),line_total:exact(item.line_total),line_discount_amount:item.line_discount_amount==null?null:exact(item.line_discount_amount),base_selling_price:exact(item.base_selling_price)};
 });
 return {version:1,cart_instance:draft.cart_instance,view_revision:draft.view_revision,scope:scopeKey(draft.scope),items,customer:draft.customer?{id:draft.customer.id,name:draft.customer.name,price_level_name:draft.customer.price_level_name||null}:null,shift:{id:draft.shift.id,status:draft.shift.status},discount_amount:exact(draft.discount_amount),sale_discount_amount:exact(draft.sale_discount_amount),tax:{name:draft.tax.name,rate:exact(draft.tax.rate),inclusive:draft.tax.inclusive},currency:{version:draft.currency.version,base_code:draft.currency.base_code,base_places:draft.currency.base_places}};
}
export function captureCart(draft:CheckoutDraft){
 const source=checkoutSource(draft);
 return {customer_id:source.customer?.id||null,shift_id:source.shift.id,discount_amount:source.discount_amount,sale_discount_amount:source.sale_discount_amount,items:source.items.map(({product_id,variant_id,quantity,selling_unit,unit_price,line_total,line_discount_amount})=>({product_id,variant_id,quantity,selling_unit,unit_price,line_total,line_discount_amount}))};
}
export async function checkoutCartKey(draft:CheckoutDraft){return sha256(boundedJSON(checkoutSource(draft)))}
export type ActorPendingReader={listActorPending:(scope:Pick<Scope,'company'|'actorType'|'actorId'>)=>Promise<readonly Frame[]>};
export type SharedCheckoutLock=<T>(key:string,operation:()=>Promise<T>)=>Promise<T>;
export const browserCheckoutLock:SharedCheckoutLock=(key,operation)=>{
 if(!navigator.locks)throw new SplitCaptureError('Safe split checkout requires browser support for shared checkout ownership');
 return navigator.locks.request(key,{mode:'exclusive',ifAvailable:true},lock=>{if(!lock)throw new SplitCaptureError('Another tab is completing checkout; keep the original cart and retry explicitly');return operation()});
};
/** Same actor/company key spans register/revision changes without exposing another actor's bodies. */
export function checkoutLockKey(scope:Scope){scopeKey(scope);return 'apexpos-checkout-v1:'+scope.company+':'+scope.actorType+':'+scope.actorId}
export function createCheckoutGate(options:{scope:Scope;current:()=>boolean;reader:ActorPendingReader;lock:SharedCheckoutLock|null;postingPolicy:()=>boolean|null;authorizeNewSplit:()=>Promise<void>}){
 const scope={...options.scope},key=checkoutLockKey(scope);
 const current=()=>{if(!options.current())throw new SplitCaptureError('Checkout identity/register changed; original requests and queues were preserved')};
 async function noPending(){
  current();const rows=await options.reader.listActorPending(scope);current();
  if(rows.length>100)throw new SplitCaptureError('Original pending checkout evidence needs review');
  for(const row of rows){await verifyFrame(row);current();if(row.scope.company!==scope.company||row.scope.actorType!==scope.actorType||row.scope.actorId!==scope.actorId)throw new SplitCaptureError('Unexpected pending scope; nothing was submitted')}
  if(rows.length)throw new SplitCaptureError('Recover or permanently cancel the original retained split request before another checkout, including an older register assignment');
 }
 async function guarded<T>(kind:'legacy'|'split',operation:()=>Promise<T>):Promise<T>{
  current();
  const run=async()=>{await noPending();if(kind==='split'){if(options.postingPolicy()!==true)throw new SplitCaptureError('New split posting is unavailable');await options.authorizeNewSplit();current()}return operation()};
  if(options.lock)return options.lock(key,run);
  // A disabled authoritative policy cannot create a new split in this browser.
  // Pending evidence must still be readable/empty; unknown/enabled policy cannot
  // use a weaker checkout path, and this never enables offline split capture.
  if(kind==='split'||options.postingPolicy()!==false)throw new SplitCaptureError('Shared checkout ownership is unavailable; keep the original request');
  return run();
 }
 return {legacy:<T>(operation:()=>Promise<T>)=>guarded('legacy',operation),newSplit:<T>(operation:()=>Promise<T>)=>guarded('split',operation),assertNoPending:noPending};
}
/** Receipt fetch/print may await I/O: identity and exact displayed cart must both survive. */
export function mayClearOriginalCart(originalKey:string,currentKey:string,originalContextCurrent:boolean){return /^[a-f0-9]{64}$/.test(originalKey)&&originalKey===currentKey&&originalContextCurrent}
