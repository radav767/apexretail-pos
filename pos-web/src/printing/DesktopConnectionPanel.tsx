import {useEffect,useRef,useState} from 'react';
import type {DesktopScope} from './desktopBridge';
import {activateDesktopConnection,disconnectDesktopConnection,prepareDesktopConnection} from './desktopConnection';
import {deliverDesktopJob} from './desktopDelivery';
import {deliverJob} from './queue';
import type {PrintJob,Station} from './queue';
type Api={get:<T=any>(url:string)=>Promise<{data:T}>;post:<T=any>(url:string,body?:unknown)=>Promise<{data:T}>};
type Target=Omit<DesktopScope,'pairingId'>;
/** Mount only in authorized Backoffice / minimal device-printer settings.
 * A real authenticated target revision is mandatory; no POS identity inference.
 */
export default function DesktopConnectionPanel({target,actorKey,api,current,currentRevision,canConfigure=false,canUnlock=false}:{
  target:Target|null;actorKey:string;api:Api;current:()=>boolean;currentRevision:()=>number|null;canConfigure?:boolean;canUnlock?:boolean;
}) {
  const [profile,setProfile]=useState<Record<string,any>|null>(null),[secret,setSecret]=useState('');
  const [queues,setQueues]=useState<Array<{id:string;name:string;device_status:string}>>([]),[selected,setSelected]=useState('');
  const [message,setMessage]=useState(''),[busy,setBusy]=useState(false),[jobId,setJobId]=useState(''),[reviewed,setReviewed]=useState(false);
  const connection=useRef<ReturnType<typeof prepareDesktopConnection>|null>(null);
  const enumeration=useRef<ReturnType<ReturnType<typeof prepareDesktopConnection>['bridge']['prepare']>|null>(null);
  const generation=useRef(0),selectedTarget=useRef('');
  const fingerprint=JSON.stringify({target,actorKey});if(selectedTarget.current!==fingerprint){selectedTarget.current=fingerprint;generation.current++;}
  const priorTarget=useRef(fingerprint);
  useEffect(()=>{if(priorTarget.current!==fingerprint){priorTarget.current=fingerprint;disconnectDesktopConnection();connection.current=null;enumeration.current=null;setProfile(null);setSecret('');setQueues([]);setSelected('');setMessage('Business/register context changed. Re-pair the current workstation; original requests were retained.');}},[fingerprint]);
  const guard=()=>current()&&target!==null&&currentRevision()===target.assignmentRevision&&selectedTarget.current===fingerprint;
  async function run(work:()=>Promise<void>){if(busy||!guard())return;const epoch=generation.current;setBusy(true);setMessage('');try{await work();}catch{if(epoch===generation.current&&guard())setMessage('Original connection/request could not be confirmed. Retained requests and queues were preserved; review scope, commissioning and original evidence.');}finally{if(epoch===generation.current&&guard())setBusy(false);}}
  async function read(file:File|undefined){
    if(!file)return;const epoch=generation.current;
    try{
      if(file.size>16384)throw Error();const p=JSON.parse(await file.text());
      if(!guard()||epoch!==generation.current)return;
      const allowed=['contract_version','enabled','company_id','branch_id','device_id','assignment_revision','pairing_id','pairing_sha256','origins','backend_origin','allowed_queues','port','cert','key','state'];
      if(!p||Object.keys(p).sort().join('|')!==allowed.sort().join('|')||p.contract_version!=='desktop-print-profile-v1'||p.enabled!==true||!Array.isArray(p.origins)||!p.origins.includes(location.origin)||p.company_id!==target!.companyId||p.branch_id!==target!.branchId||p.device_id!==target!.deviceId||p.assignment_revision!==target!.assignmentRevision)throw Error();
      disconnectDesktopConnection();setProfile(p);connection.current=null;enumeration.current=null;setQueues([]);setSelected('');setMessage('Public profile matches the selected register. Private pairing stays in this session memory.');
    }catch{if(guard())setMessage('Use the commissioned public profile.json for this exact authenticated register/revision. Do not upload a private key or pairing.secret.');}
  }
  async function connect(){
    if(!profile||!target||!guard())throw Error();
    if(!connection.current){
      const {data:stations}=await api.get<Station[]>(`/printing/stations/${target.companyId}`);if(!guard())return;
      const ids=stations.filter(s=>s.active&&s.branch_id===target.branchId&&s.device_id===target.deviceId).map(s=>s.id);
      const candidate=prepareDesktopConnection({scope:{...target,pairingId:profile.pairing_id},actorKey,stationIds:ids,port:profile.port,pairingSecret:secret,current:guard,currentRevision,client:api});
      if(canConfigure)enumeration.current=candidate.bridge.prepare('enumerate');
      else {const {data:job}=await api.get<PrintJob>(`/printing/desktop/jobs/${jobId}`);if(!guard()||job.id!==jobId||!ids.includes(job.station_id)||job.payload.printer.transport!=='system'||!/^desktop:[a-f0-9]{64}$/.test(job.payload.printer.address))throw Error();enumeration.current=candidate.bridge.prepare('status',{jobId});}
      connection.current=candidate;
    }
    const result=await enumeration.current!.retry();if(!guard())return;
    if(!canConfigure){if(!Array.isArray(result.attempts))throw Error();activateDesktopConnection(connection.current);setSecret('');setMessage('Local session unlocked for permitted original jobs. Queue configuration remains with authorized management; paper status is unknown.');return;}
    if(!Array.isArray(result.printers)||result.printers.some((p:any)=>typeof p.id!=='string'||typeof p.name!=='string'||p.device_status!=='unknown'))throw Error();
    activateDesktopConnection(connection.current);setSecret('');setQueues(result.printers as typeof queues);setMessage('Paired OS queues available. Physical printer status remains unknown.');
  }
  async function select(){if(!connection.current||!selected)throw Error();const result=await connection.current.bridge.prepare('select',{printerId:selected}).retry();if(guard()){if(result.selected_printer_id!==selected||result.device_status!=='unknown')throw Error();setMessage('Local queue selected. Use the address shown for future station jobs; saved historical jobs are not redirected.');}}
  async function recover(resume:boolean,authorizedRetry=false,newPending=false){
    if(!connection.current||!target||!guard()||!/^[a-f0-9-]{36}$/.test(jobId))throw Error();
    const {data:found}=await api.get<PrintJob>(`/printing/desktop/jobs/${jobId}`);if(!guard())return;
    if(found.id!==jobId||!connection.current.stationIds.includes(found.station_id)||found.payload.printer.transport!=='system'||!/^desktop:[a-f0-9]{64}$/.test(found.payload.printer.address))throw Error();
    if(newPending){if(found.status!=='pending')throw Error();await deliverJob(found,{client:api as any});if(guard())setMessage('Original pending job submitted to its paired OS queue. Physical output remains unconfirmed.');return;}
    if(resume){if(authorizedRetry&&!reviewed)throw Error();await deliverDesktopJob(found,api,guard,()=>{throw Error('No original output retained; never regenerate historical output');},sessionStorage,authorizedRetry);if(guard())setMessage('Original delivery acknowledgement recovered. OS submission does not confirm paper output.');}
    else {const status=await connection.current.bridge.prepare('status',{jobId:found.id}).retry();if(guard()){const rows=Array.isArray(status.attempts)?status.attempts:[];setMessage(rows.length?rows.map((r:any)=>String(r.status)+' · '+String(r.spool_reference||'no OS receipt')).join('; '):'No retained local attempt was found. Do not infer output or clear the cloud job.');}}
  }
  if(!canConfigure&&!canUnlock)return <p>Desktop bridge configuration requires printer-management permission.</p>;
  if(!target)return <p>Select the authenticated branch/register and its current assignment revision to configure this workstation.</p>;
  return <section aria-label="Desktop printer connection" className="printer-management"><h3>Desktop printer connection</h3>
    <p>Requires a commissioned local HTTPS bridge and explicit server enablement. No printer or TLS trust is installed here. Pairing expires from memory when this business context changes.</p>
    <p>Register {target.deviceId} · revision {target.assignmentRevision}</p>
    <label>Public local profile.json<input type="file" accept="application/json,.json" disabled={busy} onChange={e=>void read(e.target.files?.[0])}/></label>
    <label>Private local pairing (this session only)<input type="password" autoComplete="off" value={secret} disabled={busy||Boolean(connection.current)} onChange={e=>setSecret(e.target.value)}/></label>
    <label>Existing original job reference<input value={jobId} maxLength={36} disabled={busy} onChange={e=>setJobId(e.target.value)}/></label>
    <button disabled={busy||!profile||(!secret&&!connection.current)||(!canConfigure&&!jobId)} onClick={()=>void run(connect)}>{connection.current?'Retry original enumeration':'Verify paired OS queues'}</button>
    <button disabled={busy} onClick={()=>{disconnectDesktopConnection();generation.current++;connection.current=null;enumeration.current=null;setSecret('');setQueues([]);setMessage('Disconnected. Original requests, local journal and offline queues were preserved.');}}>Disconnect local session</button>
    {queues.length>0&&<><label>Approved OS queue<select value={selected} disabled={busy} onChange={e=>setSelected(e.target.value)}><option value="">Choose a queue</option>{queues.map(q=><option key={q.id} value={q.id}>{q.name} · status unknown</option>)}</select></label><button disabled={busy||!selected} onClick={()=>void run(select)}>Select local queue</button>{selected&&<label>System station address for future jobs<input readOnly value={'desktop:'+selected}/></label>}</>}
    {connection.current&&<><button disabled={busy||!jobId} onClick={()=>void run(()=>recover(true,false,true))}>Print original pending job</button><button disabled={busy||!jobId} onClick={()=>void run(()=>recover(false))}>Inspect original local status</button><button disabled={busy||!jobId} onClick={()=>void run(()=>recover(true))}>Resume original retained request</button><label><input type="checkbox" checked={reviewed} disabled={busy} onChange={e=>setReviewed(e.target.checked)}/> I inspected actual output and obtained the existing server retry authorization</label><button disabled={busy||!jobId||!reviewed} onClick={()=>void run(()=>recover(true,true))}>Retry saved bytes after server authorization</button><p>Resume uses only this actor/register's saved original bytes/claim. A started attempt is inspected without a new print; uncertain output requires review. No new claim or output is fabricated.</p></>}
    {message&&<p role="status" aria-live="polite">{message}</p>}
  </section>;
}
