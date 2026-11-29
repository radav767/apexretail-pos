import {useEffect,useRef,useState} from 'react';
import {api} from '../api/client';
import {createPrintScope} from '../../../pos-web/src/printing/context';
import type {WarningPolicy} from '../../../pos-web/src/subscriptions/SubscriptionNotice';

type Command={contract_version:'subscription-warning-policy-v1';company_id:string;request_id:string;version:number;reminder_days:number[]};
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function days(value:unknown):value is number[]{return Array.isArray(value)&&value.length<=12&&value.every((n,i)=>Number.isInteger(n)&&n>=1&&n<=90&&(i===0||value[i-1]>n));}
function valid(value:any,companyId:string):value is Command{return value&&Object.keys(value).sort().join(',')==='company_id,contract_version,reminder_days,request_id,version'&&value.contract_version==='subscription-warning-policy-v1'&&value.company_id===companyId&&uuid.test(value.request_id)&&Number.isInteger(value.version)&&value.version>=0&&value.version<=2147483646&&days(value.reminder_days);}
/** BO-only configuration. A retained command is never replaced after a lost response. */
export default function SubscriptionWarningPolicy({companyId}:{companyId:string}){
 const actor=sessionStorage.getItem('backoffice_user_id')||'',key=`apexretail_warning_pending_v1:${companyId}:${actor}`;
 const [data,setData]=useState<WarningPolicy|null>(null),[input,setInput]=useState(''),[pending,setPending]=useState<Command|null>(null),[blocked,setBlocked]=useState(false),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[tick,setTick]=useState(0);
 const epoch=useRef(0),lock=useRef(false),pendingRef=useRef<Command|null>(null),identity=useRef(key);identity.current=key;
 const owner=useRef<ReturnType<typeof createPrintScope>|null>(null);
 useEffect(()=>{const changed=()=>{epoch.current++;setData(null);setPending(null);pendingRef.current=null;lock.current=false;setBusy(false);setTick(n=>n+1)};window.addEventListener('business-context-changed',changed);return()=>window.removeEventListener('business-context-changed',changed)},[]);
 useEffect(()=>{
  const scope=createPrintScope(),request=++epoch.current;owner.current=scope;let active=true;
  const current=()=>active&&request===epoch.current&&identity.current===key&&scope.isCurrent();
  setData(null);setMessage('');setBlocked(false);setBusy(false);lock.current=false;pendingRef.current=null;setPending(null);
  try{const raw=sessionStorage.getItem(key);if(raw){const original=JSON.parse(raw);if(!valid(original,companyId))throw Error();pendingRef.current=original;setPending(original);setInput(original.reminder_days.join(', '));}}
  catch{setBlocked(true);setMessage('Retained warning request needs authorized review. Nothing was removed.');}
  void api.get<WarningPolicy>(`/subscriptions/${companyId}/warning-policy`).then(({data:loaded})=>{if(!current())return;if(loaded.company_id!==companyId||loaded.contract_version!=='subscription-warning-policy-v1'||loaded.advisory_only!==true||!days(loaded.reminder_days))throw Error();setData(loaded);if(!pendingRef.current)setInput(loaded.reminder_days.join(', '));}).catch(()=>{if(current())setMessage('Warning policy cannot be loaded with the current account. Reopen this section when connected.');});
  return()=>{active=false;epoch.current++};
 },[companyId,key,tick]);
 function scope(){const proof=createPrintScope(),request=epoch.current,originalKey=key;return()=>proof.isCurrent()&&request===epoch.current&&identity.current===originalKey;}
 function acknowledge(command:Command,result:any){if(result?.request_id!==command.request_id||result.company_id!==companyId||result.kind!=='subscription_warning'||!uuid.test(result.id)||!Number.isInteger(result.version)||result.payload?.contract_version!==command.contract_version||JSON.stringify(result.payload?.reminder_days)!==JSON.stringify(command.reminder_days))throw Error('Original acknowledgment differs');}
 function clear(){sessionStorage.removeItem(key);pendingRef.current=null;setPending(null);window.dispatchEvent(new Event('subscription-warning-policy-changed'));setTick(n=>n+1);}
 async function save(){
  if(lock.current||blocked||!data?.can_manage||!actor||!owner.current?.isCurrent())return;
  if(!navigator.onLine){setMessage('Reconnect to save. Retained requests remain unchanged.');return;}
  const parsed=input.trim()?input.split(',').map(v=>/^\s*\d+\s*$/.test(v)?Number(v):NaN):[];
  if(!pendingRef.current&&!days(parsed)){setMessage('Use up to 12 unique whole days from 90 to 1, in descending order, separated by commas.');return;}
  const command=pendingRef.current||{contract_version:'subscription-warning-policy-v1' as const,company_id:companyId,request_id:crypto.randomUUID(),version:data.version,reminder_days:parsed};
  const current=scope();lock.current=true;setBusy(true);setMessage('');
  try{sessionStorage.setItem(key,JSON.stringify(command));}catch{lock.current=false;setBusy(false);setMessage('This browser could not retain the request. Nothing was sent.');return;}
  pendingRef.current=command;setPending(command);
  try{const {data:result}=await api.put(`/subscriptions/${companyId}/warning-policy`,command);if(!current())return;acknowledge(command,result);clear();}
  catch{if(current())setMessage('Save not confirmed. The original request is retained for retry or review.');}
  finally{if(current()){lock.current=false;setBusy(false)}}
 }
 async function review(){
  const command=pendingRef.current;if(!command||lock.current||blocked||!data?.can_manage||!owner.current?.isCurrent())return;
  const current=scope();lock.current=true;setBusy(true);setMessage('');
  try{const {data:result}=await api.post(`/inventory/workflows/commands/${command.request_id}/cancel`,{company_id:companyId,request_id:command.request_id,original_kind:'subscription_warning',original_payload:command,reason:'Operator reviewed unconfirmed subscription warning request'});if(!current())return;if(result.company_id!==companyId||result.actor_id!==actor||result.request_id!==command.request_id||!['committed','cancelled'].includes(result.status))throw Error();if(result.status==='committed')acknowledge(command,result.result);clear();}
  catch{if(current())setMessage('Review not confirmed. The original request is retained.');}
  finally{if(current()){lock.current=false;setBusy(false)}}
 }
 const current=owner.current?.isCurrent()&&data?.company_id===companyId;
 return <section className="settings-card subscription-warning-policy" aria-label="Subscription warning policy"><h3>Subscription reminders</h3><p>Choose advance reminders in days before the existing renewal date. Empty means no advance reminders. Expiry, suspension and grace notices remain visible. This does not change subscription terms.</p>
  {current&&data&&!data.can_manage&&<p>Only the business owner or administrator can change this policy.</p>}
  <label>Reminder days before renewal<input value={input} onChange={e=>setInput(e.target.value)} disabled={!current||!data?.can_manage||busy||!!pending||blocked} inputMode="text" placeholder="For example: 7, 3, 1" aria-describedby="warning-days-help"/></label><p id="warning-days-help">Up to 12 unique whole days, from 90 to 1, largest first. This company currently uses: {current&&data?data.reminder_days.join(', ')||'no advance reminders':'unavailable'}.</p>
  <button type="button" onClick={()=>void save()} disabled={!current||!data?.can_manage||busy||blocked}>{busy?'Working…':pending?'Retry original warning save':'Save warning policy'}</button>
  {pending&&current&&<aside aria-label="Retained warning request"><p>Original request {pending.request_id}. Review recovers a committed result or permanently cancels an uncommitted request before new input is allowed.</p><button type="button" disabled={busy||blocked||!data?.can_manage} onClick={()=>void review()}>Review / cancel original warning request</button></aside>}
  {message&&<p role="status" aria-live="polite">{message}</p>}
 </section>;
}
