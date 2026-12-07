/** Separate retained C10/C11 command. No credentials, automatic replay or legacy rewrite. */
export type SplitCollectionCommand={contract_version:'split-collection-refund-v1';request_id:string;company_id:string;original_sale_id:string;branch_id:string;device_id:string;assignment_revision:number;shift_id:string;reason:string;items:Array<{sale_item_id:string;quantity:string}>;expected_total:string;expected_debt_reduction:string;expected_original_cash_base:string;expected_collected_cash_base:string;allocations:Array<{source_kind:'tender'|'collection';source_id:string;source_command_hash:string;payment_currency_code:string;payment_places_snapshot:number;exchange_rate_id:string|null;exchange_rate_snapshot:string;amount_base:string;amount_original:string}>};
type Frame={generation:number;pending?:{actor:string;body:SplitCollectionCommand};last_confirmed?:string};
type Store=Pick<Storage,'getItem'|'setItem'>;
type Lock=<T>(key:string,operation:()=>T|Promise<T>)=>Promise<T>;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const browserLock:Lock=(key,operation)=>{if(!navigator.locks)throw Error('Safe cross-tab recovery requires a supported browser.');return navigator.locks.request(key,operation)};
function keys(value:object,allowed:string[]){return Object.keys(value).every(k=>allowed.includes(k))}
function frameGeneration(raw:string|null){if(!raw)return 0;if(raw.length>2097152)throw Error('Retained original request needs review.');const value=JSON.parse(raw);if(!Number.isSafeInteger(value.generation)||value.generation<0)throw Error('Retained original generation needs review.');return value.generation as number}
export const splitCollectionPrefix='apexpos_split_collection_refund_v1:';
export class SplitCollectionCommands{
 readonly key:string;readonly lockKey:string;private observedLegacy:number;private observedCollection:number;private collectionKey:string;
 readonly company:string;readonly sale:string;readonly actor:string;readonly storage:Store;readonly lock:Lock;readonly current:()=>boolean;
 constructor(company:string,sale:string,actor:string,storage:Store=localStorage,lock:Lock=browserLock,current:()=>boolean=()=>true){
  this.company=company;this.sale=sale;this.actor=actor;this.storage=storage;this.lock=lock;this.current=current;
  if(!uuid.test(company)||!uuid.test(sale)||!actor)throw Error('Original account and sale are required.');
  const scope=[company,sale].map(encodeURIComponent).join(':');this.key=splitCollectionPrefix+scope;this.lockKey='apexpos_refund_command_v1:'+scope;this.collectionKey='apexpos_collection_refund_v1:'+scope;
  this.observedLegacy=frameGeneration(storage.getItem(this.lockKey));this.observedCollection=frameGeneration(storage.getItem(this.collectionKey));
 }
 load():Frame{
  const raw=this.storage.getItem(this.key);if(!raw)return {generation:0};
  try{
   if(raw.length>2097152)throw Error();const f=JSON.parse(raw) as Frame;
   if(!Number.isSafeInteger(f.generation)||f.generation<0||!keys(f,['generation','pending','last_confirmed'])||f.last_confirmed!==undefined&&!uuid.test(f.last_confirmed))throw Error();
   if(f.pending){const p=f.pending,b=p.body;
    if(!keys(p,['actor','body'])||typeof p.actor!=='string'||!p.actor||!b||!keys(b,['contract_version','request_id','company_id','original_sale_id','branch_id','device_id','assignment_revision','shift_id','reason','items','expected_total','expected_debt_reduction','expected_original_cash_base','expected_collected_cash_base','allocations'])||b.contract_version!=='split-collection-refund-v1'||b.company_id!==this.company||b.original_sale_id!==this.sale||![b.request_id,b.branch_id,b.device_id,b.shift_id].every(v=>uuid.test(v))||!Number.isSafeInteger(b.assignment_revision)||b.assignment_revision<1||typeof b.reason!=='string'||!b.reason.trim()||!Array.isArray(b.items)||b.items.length<1||b.items.length>100||!Array.isArray(b.allocations)||b.allocations.length>520)throw Error();
    if(b.items.some(i=>!keys(i,['sale_item_id','quantity'])||!uuid.test(i.sale_item_id)||typeof i.quantity!=='string'))throw Error();
    if(b.allocations.some(r=>!keys(r,['source_kind','source_id','source_command_hash','payment_currency_code','payment_places_snapshot','exchange_rate_id','exchange_rate_snapshot','amount_base','amount_original'])||!['tender','collection'].includes(r.source_kind)||!uuid.test(r.source_id)||!/^[a-f0-9]{64}$/.test(r.source_command_hash)||!/^[A-Z0-9]{1,8}$/.test(r.payment_currency_code)||!Number.isInteger(r.payment_places_snapshot)||r.payment_places_snapshot<0||r.payment_places_snapshot>4||r.exchange_rate_id!==null&&!uuid.test(r.exchange_rate_id)||['exchange_rate_snapshot','amount_base','amount_original'].some(k=>typeof r[k as keyof typeof r]!=='string')))throw Error();
   }
   return f;
  }catch{throw Error('Retained combined refund needs review; its original body has not been cleared.')}
 }
 async prepare(body:SplitCollectionCommand,generation:number){return this.lock(this.lockKey,()=>{
  if(!this.current())throw Error('Account or register changed. Retain the original request.');
  for(const [key,observed] of [[this.lockKey,this.observedLegacy],[this.collectionKey,this.observedCollection]] as const){const raw=this.storage.getItem(key);if(frameGeneration(raw)!==observed)throw Error('Another refund changed. Reload the original sale.');if(raw&&JSON.parse(raw).pending)throw Error('Recover the original retained refund before creating a new request.')}
  const frame=this.load();if(frame.pending){if(frame.pending.actor!==this.actor||JSON.stringify(frame.pending.body)!==JSON.stringify(body))throw Error('Recover the unchanged original combined refund.');return frame.pending.body}
  if(frame.generation!==generation)throw Error('Another tab confirmed this refund. Reload the original sale.');
  const canonical=JSON.parse(JSON.stringify(body)) as SplitCollectionCommand;
  const raw=JSON.stringify({generation:generation+1,pending:{actor:this.actor,body:canonical}});const previous=this.storage.getItem(this.key);
  // Validate before writing; a temporary in-memory store never changes custody.
  const validator=new SplitCollectionCommands(this.company,this.sale,this.actor,{getItem:k=>k===this.key?raw:this.storage.getItem(k),setItem:()=>{throw Error('Validation is read only')}},this.lock);validator.load();
  if(this.storage.getItem(this.key)!==previous)throw Error('Original request changed during validation.');this.storage.setItem(this.key,raw);return canonical;
 })}
 async confirm(value:{contract_version?:unknown;request_id:string;provider_invoked?:unknown;sale:{id:string;company_id:string;original_sale_id:string;client_sale_id:string;status:string;payment_method?:string}}){return this.lock(this.lockKey,()=>{
  if(!this.current())throw Error('Account or register changed. The original request remains retained.');
  const f=this.load();if(f.last_confirmed===value.request_id)return;
  if(value.contract_version!=='split-collection-refund-v1'||value.provider_invoked!==false||!uuid.test(value.sale.id)||!f.pending||f.pending.actor!==this.actor||f.pending.body.request_id!==value.request_id||value.sale.client_sale_id!==value.request_id||value.sale.company_id!==this.company||value.sale.original_sale_id!==this.sale||value.sale.status!=='refunded'||value.sale.payment_method!=='split_collection_refund')throw Error('Response does not confirm the original combined request. Retain it for review.');
  this.storage.setItem(this.key,JSON.stringify({generation:f.generation+1,last_confirmed:value.request_id}));
 })}
}
