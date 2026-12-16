import {useEffect,useRef,useState} from 'react';
import {boundedJSON,sha256} from './protocol';
import {captureCart,checkoutSource} from './checkoutBridge';
import type {CheckoutDraft} from './checkoutBridge';
import type {CartView} from './cartGeneration';
/** Hash exact source once; a changed cart is unready immediately, before async SHA completes. */
export function useSplitCheckoutCart(draft:CheckoutDraft|null,liveView:()=>CartView){
 let canonical='',error='',cart:Record<string,unknown>={};
 try{if(!draft)throw Error('A current cashier/register/cart is required');canonical=boundedJSON(checkoutSource(draft));cart=captureCart(draft)}catch(failure){error=failure instanceof Error?failure.message:'Original cart is unavailable'}
 const generation=useRef({canonical:'',number:0});if(generation.current.canonical!==canonical){generation.current={canonical,number:generation.current.number+1}}
 const latest=useRef({draft,canonical});latest.current={draft,canonical};
 const [saved,setSaved]=useState<{canonical:string;key:string}|null>(null);
 useEffect(()=>{let retired=false;if(canonical)void sha256(canonical).then(key=>{if(!retired)setSaved({canonical,key})}).catch(()=>{if(!retired)setSaved(null)});return()=>{retired=true}},[canonical]);
 const ready=Boolean(canonical&&saved?.canonical===canonical);
 const currentCartKey=()=>{const view=liveView(),original=latest.current.draft;return original&&original.cart_instance===view.cart_instance&&original.view_revision===view.view_revision&&saved?.canonical===latest.current.canonical?saved.key:'cart-not-ready:'+view.cart_instance+':'+view.view_revision};
 return {ready:ready&&currentCartKey()===saved!.key,cartKey:currentCartKey(),currentCartKey,cart,error};
}
