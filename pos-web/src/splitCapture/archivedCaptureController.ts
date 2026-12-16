/** GET-only original receipt lookup. Never acquires/archives pending or clears carts. */
import {scopeKey,verifyFrame,validateAck,SplitCaptureError} from './protocol.ts';
import type {Frame,Scope} from './protocol.ts';
import type {ArchiveMetadata,ArchivePage} from './archivedCaptureStore.ts';
type Reader={page:(scope:Scope,after:string|null,limit:number)=>Promise<ArchivePage>;original:(scope:Scope,id:string)=>Promise<Frame>};
type Client={get:(path:string,options:{params:Record<string,string>;responseType:'text';transformResponse:((value:string)=>string)[]})=>Promise<{data:string}>};
export function createArchivedCaptureRead(options:{scope:Scope;store:Reader;client:Client;current:()=>boolean;online:()=>boolean}){
 const scope={...options.scope};scopeKey(scope);
 const check=()=>{if(!options.current())throw new SplitCaptureError('Current receipt identity/register changed; original evidence was preserved')};
 return {
  async page(after:string|null=null){check();const page=await options.store.page(scope,after,10);check();return page},
  async receipt(metadata:ArchiveMetadata){
   check();if(!options.online())throw new SplitCaptureError('Original receipt lookup requires an online current session');
   if(metadata.kind!=='committed'||scopeKey(metadata.scope)!==scopeKey(scope))throw new SplitCaptureError('Review and authorize the original register before opening this receipt');
   const frame=await options.store.original(scope,metadata.client_sale_id);check();await verifyFrame(frame);check();
   if(frame.client_sale_id!==metadata.client_sale_id||frame.body_sha256!==metadata.wrapper_sha256||scopeKey(frame.scope)!==scopeKey(scope))throw new SplitCaptureError('Original archived receipt identity differs');
   const {data}=await options.client.get('/sales/v2/split/capture/saved/'+frame.client_sale_id,{params:{company_id:scope.company,branch_id:scope.branch,device_id:scope.device,assignment_revision:String(scope.revision),wrapper_sha256:frame.body_sha256},responseType:'text',transformResponse:[value=>value]});
   check();if(typeof data!=='string'||new TextEncoder().encode(data).length>2*1024*1024)throw new SplitCaptureError('Original saved response exceeds its bound');
   let parsed:Record<string,any>;try{parsed=JSON.parse(data)}catch{throw new SplitCaptureError('Original saved response could not be read')}
   validateAck(frame,parsed);check();const receipt=parsed.capture_receipt;
   if(receipt===undefined)return {kind:'unavailable' as const,bytes:data};
   if(receipt?.contract_version!=='capture-receipt-v1'||receipt.provider_confirmed!==false||receipt.scope!=='original captured sale; not current refund budget'||receipt.snapshot?.id!==parsed.sale.id||receipt.snapshot.company_id!==scope.company||receipt.snapshot.branch_id!==scope.branch||receipt.snapshot.device_id!==scope.device)throw new SplitCaptureError('Original receipt snapshot requires review');
   return {kind:'receipt' as const,bytes:data,snapshot:receipt.snapshot as Record<string,unknown>};
  }
 }
}
