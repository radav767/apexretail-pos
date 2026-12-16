/** Synchronous root-App view fence, not a financial request/recovery identity. */
export type CartView={cart_instance:string;view_revision:number};
export class CartGeneration {
 private value:CartView;
 constructor(instance=crypto.randomUUID()){this.value={cart_instance:instance,view_revision:0}}
 read():CartView{return {...this.value}}
 changed(){this.value={...this.value,view_revision:this.value.view_revision+1};return this.read()}
 newCart(){this.value={cart_instance:crypto.randomUUID(),view_revision:0};return this.read()}
 isCurrent(view:CartView){return view.cart_instance===this.value.cart_instance&&view.view_revision===this.value.view_revision}
 /** Direct underlying setters may use this predicate for one atomic reset. A
  * later queued edit invalidates all reset callbacks before React flushes them.
  */
 reserveReset(view:CartView,identityCurrent:()=>boolean):(()=>boolean)|null{
  if(!identityCurrent()||!this.isCurrent(view))return null;
  const reserved=this.changed();return()=>identityCurrent()&&this.isCurrent(reserved);
 }
}
