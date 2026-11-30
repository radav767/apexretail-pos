/** Independent version; never reinterpret the retained legacy/offline refund payload. */
export type CollectionCommand = {contract_version:'collection-refund-v1';request_id:string;company_id:string;original_sale_id:string;branch_id:string;device_id:string;assignment_revision:number;shift_id:string;reason:string;items:Array<{sale_item_id:string;quantity:string}>;expected_total:string;expected_debt_reduction:string;allocations:Array<{collection_id:string;payment_currency_code:string;payment_places_snapshot:number;exchange_rate_snapshot:string;amount_base:string;amount_original:string}>};
type Frame={generation:number;pending?:{actor:string;body:CollectionCommand};last_confirmed?:string};
export class CollectionRefundCommands {
  readonly key:string;readonly lockKey:string;private legacyGeneration:number;
  readonly company:string;readonly sale:string;readonly actor:string;readonly storage:Pick<Storage,'getItem'|'setItem'>;
  constructor(company:string,sale:string,actor:string,storage:Pick<Storage,'getItem'|'setItem'>=localStorage){
    this.company=company;this.sale=sale;this.actor=actor;this.storage=storage;
    const scope=[company,sale].map(encodeURIComponent).join(':');this.key='apexpos_collection_refund_v1:'+scope;this.lockKey='apexpos_refund_command_v1:'+scope;const legacy=this.storage.getItem(this.lockKey);this.legacyGeneration=legacy?JSON.parse(legacy).generation:0;if(!Number.isSafeInteger(this.legacyGeneration)||this.legacyGeneration<0)throw Error('Original legacy refund request needs review.');
  }
  load():Frame {
    const raw=this.storage.getItem(this.key);if(!raw)return {generation:0};
    try{if(raw.length>2097152)throw Error();const f=JSON.parse(raw) as Frame;
      if(!Number.isSafeInteger(f.generation)||f.generation<0||Object.keys(f).some(k=>!['generation','pending','last_confirmed'].includes(k)))throw Error();
      if(f.pending&&(f.pending.body?.contract_version!=='collection-refund-v1'||f.pending.body.company_id!==this.company||f.pending.body.original_sale_id!==this.sale||typeof f.pending.actor!=='string'||!/^[0-9a-f-]{36}$/i.test(f.pending.body.request_id)||Object.keys(f.pending.body).some(k=>!['contract_version','request_id','company_id','original_sale_id','branch_id','device_id','assignment_revision','shift_id','reason','items','expected_total','expected_debt_reduction','allocations'].includes(k))||!Array.isArray(f.pending.body.items)||f.pending.body.items.length<1||f.pending.body.items.length>100||!Array.isArray(f.pending.body.allocations)||f.pending.body.allocations.length>500))throw Error();
      return f;
    }catch{throw Error('Original collected-credit request needs review; it has not been cleared.');}
  }
  async prepare(body:CollectionCommand,generation:number){
    if(!navigator.locks)throw Error('A browser with safe cross-tab request locking is required.');
    return navigator.locks.request(this.lockKey,()=>{
      const legacy=this.storage.getItem(this.lockKey);if((legacy?JSON.parse(legacy).generation:0)!==this.legacyGeneration)throw Error('Another legacy refund was confirmed. Reload the original sale.');if(legacy&&JSON.parse(legacy).pending)throw Error('Resolve the original legacy refund request before creating another.');
      const frame=this.load();if(frame.pending){if(frame.pending.actor!==this.actor||JSON.stringify(frame.pending.body)!==JSON.stringify(body))throw Error('Retain and recover the unchanged original refund request.');return frame.pending.body;}
      if(frame.generation!==generation)throw Error('Another tab confirmed this request. Reload the original sale.');
      this.storage.setItem(this.key,JSON.stringify({generation:generation+1,pending:{actor:this.actor,body}}));return body;
    });
  }
  async confirm(value:{request_id:string;sale:{id:string;company_id:string;original_sale_id:string;client_sale_id:string;status:string}}){
    if(!navigator.locks)throw Error('Safe cross-tab recovery is unavailable.');
    return navigator.locks.request(this.lockKey,()=>{const f=this.load();
      if(f.last_confirmed===value.request_id)return;
      if(typeof value.sale.id!=='string'||!/^[0-9a-f-]{36}$/i.test(value.sale.id)||!f.pending||f.pending.actor!==this.actor||f.pending.body.request_id!==value.request_id||value.sale.client_sale_id!==value.request_id||value.sale.company_id!==this.company||value.sale.original_sale_id!==this.sale||value.sale.status!=='refunded')throw Error('Response does not confirm the original request; retain it for review.');
      this.storage.setItem(this.key,JSON.stringify({generation:f.generation+1,last_confirmed:value.request_id}));
    });
  }
}
