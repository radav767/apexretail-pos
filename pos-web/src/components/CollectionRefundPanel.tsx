import {useEffect,useMemo,useRef,useState} from 'react';
import {api,getApiErrorMessage} from '../api/client';
import {createBootstrapScope} from '../api/authLifecycle';
import {refundActorStorageId} from '../refundCommand';
import {CollectionRefundCommands,type CollectionCommand} from '../collectionRefundCommand';
function localActor(){try{return refundActorStorageId()}catch{return ''}}
type Preview={base_currency_code:string;requested_base:string;debt_reduction_base:string;cash_payout_base:string;allocations:CollectionCommand['allocations']};
export default function CollectionRefundPanel({company,sale,branch,reason,items,onConfirmed}:{company:string;sale:string;branch:string;reason:string;items:CollectionCommand['items'];onConfirmed:(receipt:string)=>void}){
  const actor=localActor(),commands=useMemo(()=>new CollectionRefundCommands(company,sale,actor),[company,sale,actor]);
  const activeCommands=useRef(commands);activeCommands.current=commands;
  const deviceContext=useMemo(()=>({device:localStorage.getItem('device_id'),revision:localStorage.getItem('device_assignment_revision')}),[commands]);
  const scope=useMemo(()=>createBootstrapScope(),[commands]);const alive=useRef(true),busyRef=useRef(false);
  const [precisionReason,setPrecisionReason]=useState('');
  const [blocked,setBlocked]=useState(false),[available,setAvailable]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[preview,setPreview]=useState<{body:Omit<CollectionCommand,'expected_total'|'expected_debt_reduction'|'allocations'>;quote:Preview;input:string}|null>(null),[pending,setPending]=useState<CollectionCommand|null>(null),[generation,setGeneration]=useState(0);
  const input=JSON.stringify({reason,items});
  function current(){return Boolean(actor)&&alive.current&&activeCommands.current===commands&&scope.isCurrent()&&localActor()===actor&&localStorage.getItem('device_id')===deviceContext.device&&localStorage.getItem('device_assignment_revision')===deviceContext.revision;}
  useEffect(()=>{alive.current=true;try{const f=commands.load();setGeneration(f.generation);if(f.pending){if(f.pending.actor!==actor)throw Error('Another account owns this pending request. Return to the original account.');setPending(f.pending.body);}}catch(e){setBlocked(true);setError(String((e as Error).message));}
    void api.get(`/sales/v3/collection-refunds/availability/${company}`).then(r=>{if(current()){setAvailable(r.data.posting_available===true);setPrecisionReason(r.data.financial_precision?.reason||'')}}).catch(()=>{if(current())setAvailable(false)});
    return ()=>{alive.current=false};
  },[commands,scope,company,actor]);
  async function review(){if(busyRef.current||!current())return;busyRef.current=true;setBusy(true);setError('');try{
    if(!reason.trim()||!items.length)throw Error('Enter a reason and original item quantities first.');
    const revision=Number(localStorage.getItem('device_assignment_revision')),device=localStorage.getItem('device_id');if(!device||!Number.isSafeInteger(revision)||revision<1)throw Error('Reconnect the authorized register before review.');
    const shift=await api.get('/shifts/current');if(!current())return;if(!shift.data?.id||shift.data.device_id!==device)throw Error('Open the current cashier shift first.');
    const body={contract_version:'collection-refund-v1' as const,request_id:crypto.randomUUID(),company_id:company,original_sale_id:sale,branch_id:branch,device_id:device,assignment_revision:revision,shift_id:shift.data.id as string,reason:reason.trim(),items};
    const response=await api.post('/sales/v3/collection-refunds/review',body);if(current())setPreview({body,quote:response.data as Preview,input});
  }catch(e){if(current())setError(getApiErrorMessage(e,'Refund review is unavailable.'));}finally{busyRef.current=false;if(current())setBusy(false);}}
  async function submit(){if(busyRef.current||!current())return;busyRef.current=true;setBusy(true);setError('');try{
    let body=pending;
    if(!body){if(!preview||preview.input!==input)throw Error('Item quantities or reason changed; review again.');
      body=await commands.prepare({...preview.body,expected_total:preview.quote.requested_base,expected_debt_reduction:preview.quote.debt_reduction_base,allocations:preview.quote.allocations.map(r=>({collection_id:r.collection_id,payment_currency_code:r.payment_currency_code,payment_places_snapshot:r.payment_places_snapshot,exchange_rate_snapshot:r.exchange_rate_snapshot,amount_base:r.amount_base,amount_original:r.amount_original}))},generation);if(!current())return;setPending(body);}
    if(body.device_id!==localStorage.getItem('device_id')||body.assignment_revision!==Number(localStorage.getItem('device_assignment_revision')))throw Error('Return to the original register assignment to recover this request.');
    const response=await api.post('/sales/v3/collection-refunds',body);if(!current())return;await commands.confirm(response.data);if(current())onConfirmed(response.data.sale.receipt_number as string);
  }catch(e){if(current())setError(getApiErrorMessage(e,'Refund not confirmed. Retain and retry the original request.'));}finally{busyRef.current=false;if(current())setBusy(false);}}
  return <section aria-label="Collected-credit refund"><h3>Collected-credit refund</h3><p>Original debt and cash allocations. Recorded accounting does not confirm an external payout.</p>
    {error&&<p role="alert">{error}</p>}
    {precisionReason&&<p role="status">{precisionReason}</p>}
    {!available&&!pending&&<p>Collected-credit posting is unavailable pending release qualification. Original unpaid-debt refunds use the existing refund action.</p>}
    {available&&!pending&&!blocked&&<button type="button" disabled={busy} onClick={()=>void review()}>Review collected-credit refund</button>}
    {preview&&!pending&&!blocked&&<><dl><dt>Original base refund</dt><dd>{preview.quote.requested_base} {preview.quote.base_currency_code}</dd><dt>Debt reduction</dt><dd>{preview.quote.debt_reduction_base} {preview.quote.base_currency_code}</dd><dt>Recorded cash refund</dt><dd>{preview.quote.cash_payout_base} {preview.quote.base_currency_code}</dd>{preview.quote.allocations.map(r=><div key={r.collection_id}><dt>Original {r.payment_currency_code} cash</dt><dd>{r.amount_original}</dd></div>)}</dl><button type="button" disabled={busy||preview.input!==input} onClick={()=>void submit()}>Record reviewed collected-credit refund</button></>}
    {pending&&<><p>Original request {pending.request_id} is unconfirmed. Item, currency and allocation values are retained unchanged.</p><button type="button" disabled={busy} onClick={()=>void submit()}>Retry original collected-credit refund</button></>}
  </section>;
}

/** Discover retained commands independently of receipt pagination/date filters. No automatic posting. */
export function PendingCollectionRefunds({company,refresh,onRecover}:{company:string;refresh:number;onRecover:(sale:string)=>void}){
  const [tick,setTick]=useState(0),actor=localActor();
  useEffect(()=>{const changed=()=>setTick(n=>n+1);window.addEventListener('storage',changed);return()=>window.removeEventListener('storage',changed)},[]);
  const entries=useMemo(()=>{const found:Array<{sale:string;request:string;owned:boolean;register:boolean}>=[],prefix='apexpos_collection_refund_v1:'+encodeURIComponent(company)+':';
    for(let n=0;n<localStorage.length;n++){const key=localStorage.key(n);if(!key?.startsWith(prefix))continue;try{const sale=decodeURIComponent(key.slice(prefix.length));const pending=new CollectionRefundCommands(company,sale,actor).load().pending;if(pending)found.push({sale,request:pending.body.request_id,owned:pending.actor===actor,register:pending.body.device_id===localStorage.getItem('device_id')&&pending.body.assignment_revision===Number(localStorage.getItem('device_assignment_revision'))});}catch{/* Unreadable commands remain untouched; the original receipt review exposes the blocking error. */}}
    return found.sort((a,b)=>a.request.localeCompare(b.request));
  },[company,actor,refresh,tick]);
  if(!actor||!entries.length)return null;
  return <section aria-label="Pending collected-credit refunds"><h3>Retained collected-credit requests</h3><p>These requests remain discoverable outside receipt pages and date filters. Opening review does not send them.</p>{entries.map(entry=><div key={entry.request}><span>{entry.request}</span> <button type="button" disabled={!entry.owned||!entry.register} onClick={()=>onRecover(entry.sale)}>Recover original collected-credit request</button>{!entry.owned&&<p>Original account required.</p>}{entry.owned&&!entry.register&&<p>Original register assignment required.</p>}</div>)}</section>;
}
