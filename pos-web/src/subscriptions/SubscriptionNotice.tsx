import {useEffect,useRef,useState} from 'react';
import {createPrintScope} from '../printing/context';

export type WarningPolicy = {
  contract_version:'subscription-warning-policy-v1';company_id:string;version:number;
  reminder_days:number[];advisory_only:true;can_manage:boolean;
  notice:null|{code:string;severity:'warning'|'error';message:string};
  evaluated_at:string;boundary_at:string|null;
};
type Client={get:<T>(path:string)=>Promise<{data:T}>};
const codes=['subscription_attention_required','subscription_grace_period','subscription_expiry_approaching'];
/** Connected advisory only. Signed offline leases and transaction guards own authorization. */
export default function SubscriptionNotice({companyId,client}:{companyId:string;client:Client}){
 const [entry,setEntry]=useState<{data:WarningPolicy;scope:ReturnType<typeof createPrintScope>}|null>(null);
 const generation=useRef(0);
 useEffect(()=>{
  let active=true;
  async function refresh(){
   const scope=createPrintScope(),request=++generation.current;
   const current=()=>active&&request===generation.current&&scope.isCurrent();
   if(!navigator.onLine){setEntry(null);return;}
   try{
    const {data}=await client.get<WarningPolicy>(`/subscriptions/${companyId}/warning-policy`);
    if(!current())return;
    if(data.company_id!==companyId||data.contract_version!=='subscription-warning-policy-v1'||data.advisory_only!==true
      ||data.notice&&(!codes.includes(data.notice.code)||!['warning','error'].includes(data.notice.severity)||typeof data.notice.message!=='string'||data.notice.message.length>500))throw Error('Invalid advisory');
    setEntry({data,scope});
   }catch{if(current())setEntry(null);}
  }
  function changed(){generation.current++;setEntry(null);void refresh();}
  if(companyId)void refresh();
  const timer=window.setInterval(()=>void refresh(),60_000);
  for(const event of ['business-context-changed','subscription-warning-policy-changed','online','offline','focus'])window.addEventListener(event,changed);
  return()=>{active=false;generation.current++;window.clearInterval(timer);for(const event of ['business-context-changed','subscription-warning-policy-changed','online','offline','focus'])window.removeEventListener(event,changed);};
 },[companyId,client]);
 const notice=entry?.scope.isCurrent()&&entry.data.company_id===companyId?entry.data.notice:null;
 if(!notice)return null;
 return <aside aria-label="Subscription notice" className={`subscription-banner${notice.severity==='error'?' subscription-banner-error':''}`} role={notice.severity==='error'?'alert':'status'} aria-live={notice.severity==='error'?'assertive':'polite'} aria-atomic="true"><p>{notice.message}</p></aside>;
}
