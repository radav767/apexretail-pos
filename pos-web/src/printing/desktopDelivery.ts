/** Retained nonfinancial print requests only; never offline sales or auth storage. */
import {getDesktopConnection} from './desktopConnection.ts';
import {DesktopContextChanged,DesktopUnavailable} from './desktopBridge.ts';
type Client={post:<T=any>(url:string,body?:unknown)=>Promise<{data:T}>};
type Job={id:string;station_id:string;payload_hash:string;status:string;attempts?:number;payload:{printer:{address:string}}};
type Frame={version:1;base_attempts:number;job_id:string;station_id:string;payload_hash:string;company:string;branch:string;device:string;revision:number;actor:string;pairing:string;printer:string;claim:string;request_id:string;raw:string;phase:'prepared'|'claim_started'|'local_started'|'submitted'|'uncertain'|'not_submitted';receipt?:Record<string,unknown>};
const PREFIX='apexretail_desktop_print_request_v1:';
const encoded=(raw:Uint8Array)=>{let s='';for(const b of raw)s+=String.fromCharCode(b);return btoa(s);};
const decoded=(raw:string)=>Uint8Array.from(atob(raw),c=>c.charCodeAt(0));
const claimHash=async(token:string)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(token)))),b=>b.toString(16).padStart(2,'0')).join('');
export async function deliverDesktopJob(job:Job,client:Client,current:()=>boolean,render:()=>Uint8Array,storage:Storage=sessionStorage,authorizedRetry=false) {
  const connection=getDesktopConnection(job.station_id),s=connection.scope;
  const check=()=>{if(!current()||!connection.current())throw new DesktopContextChanged('Original print context changed; request retained');};
  check();const printer=job.payload.printer.address;
  if(!/^desktop:[a-f0-9]{64}$/.test(printer))throw new DesktopUnavailable('Original queue is not a commissioned desktop address');
  const key=PREFIX+[s.companyId,connection.actorKey,s.deviceId,s.assignmentRevision,job.id].join(':');
  const raw=storage.getItem(key);if(raw && raw.length>3*1024*1024)throw new DesktopUnavailable('Retained print request exceeds its bound; preserve it for review');
  let frame:Frame;
  if(raw){try{frame=JSON.parse(raw);}catch{throw new DesktopUnavailable('Original retained print request needs review');}}
  else {
    if(job.status!=='pending')throw new DesktopUnavailable('No original request is retained in this tab; inspect cloud/local evidence without a new claim');
    const output=render();if(output.length<1||output.length>2*1024*1024)throw new DesktopUnavailable('Original output exceeds its bound');
    frame={version:1,base_attempts:Number.isSafeInteger(job.attempts)?job.attempts!:0,job_id:job.id,station_id:job.station_id,payload_hash:job.payload_hash,company:s.companyId,branch:s.branchId,device:s.deviceId,revision:s.assignmentRevision,actor:connection.actorKey,pairing:s.pairingId,printer,claim:crypto.randomUUID(),request_id:crypto.randomUUID(),raw:encoded(output),phase:'prepared'};
  }
  const expected={version:1,job_id:job.id,station_id:job.station_id,payload_hash:job.payload_hash,company:s.companyId,branch:s.branchId,device:s.deviceId,revision:s.assignmentRevision,actor:connection.actorKey,pairing:s.pairingId,printer};
  if(!frame || Object.entries(expected).some(([k,v])=>frame[k as keyof Frame]!==v) || !['prepared','claim_started','local_started','submitted','uncertain','not_submitted'].includes(frame.phase) || typeof frame.raw!=='string' || typeof frame.claim!=='string' || frame.claim.length<32 || !/^[0-9a-f-]{36}$/.test(frame.request_id))throw new DesktopUnavailable('Original retained source/context differs; nothing is replaced');
  const save=()=>{check();storage.setItem(key,JSON.stringify(frame));};
  if(authorizedRetry){
    // Only an explicit operator action after the EXISTING server retry command
    // returned this job to pending may start another claim. Keep every original
    // attempt frame byte-for-byte; use its saved bytes, never render again.
    if(job.status!=='pending'||!Number.isSafeInteger(job.attempts)||!Number.isSafeInteger(frame.base_attempts)||job.attempts!<=frame.base_attempts)throw new DesktopUnavailable('Current server-authorized retry evidence is required');
    const archive=key+':attempt:'+frame.request_id,original=JSON.stringify(frame),saved=storage.getItem(archive);
    if(saved!==null&&saved!==original)throw new DesktopUnavailable('Original archived attempt differs; nothing is replaced');
    check();storage.setItem(archive,original);
    frame={...frame,base_attempts:job.attempts!,claim:crypto.randomUUID(),request_id:crypto.randomUUID(),phase:'prepared',receipt:undefined};
  }
  save();
  if(frame.phase==='uncertain'||frame.phase==='not_submitted')throw new DesktopUnavailable('Original local attempt needs explicit cloud/printer review; no automatic resubmission');
  if(frame.phase==='submitted') {
    await client.post(`/printing/jobs/${job.id}/result`,{token:frame.claim,outcome:'submitted'});check();return;
  }
  if(frame.phase==='local_started') {
    // Recovery may run after expiry/logout/reload. A NEW READ-ONLY status grant
    // cannot submit, reclaim, re-render or replace the original print attempt.
    const recovered=await connection.bridge.prepare('status',{jobId:job.id}).retry();check();
    if(!Array.isArray(recovered.attempts))throw new DesktopUnavailable('Original local evidence unavailable');
    const originalClaim=await claimHash(frame.claim);check();
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',decoded(frame.raw))),b=>b.toString(16).padStart(2,'0')).join('');check();
    const matches=recovered.attempts.filter((a:any)=>a.claim_hash===originalClaim&&a.output_sha256===digest&&a.original_assignment_revision===frame.revision);
    if(matches.length!==1)throw new DesktopUnavailable('Original local outcome is not proven; retain request and inspect before explicit retry');
    const attempt=matches[0];
    if(attempt.status!=='submitted')throw new DesktopUnavailable('Original local outcome is '+String(attempt.status)+'; no automatic resubmission');
    frame.phase='submitted';frame.receipt=attempt;save();
    await client.post(`/printing/jobs/${job.id}/result`,{token:frame.claim,outcome:'submitted'});check();return;
  }
  frame.phase='claim_started';save();
  try{await client.post(`/printing/jobs/${job.id}/claim`,{token:frame.claim});check();}
  catch(error){check();if((error as {response?:{status?:number}}).response?.status!==409)throw error;}
  // Exact original token confirms either an acknowledged claim or a lost first
  // response. A conflicting claim never reaches the local service.
  await client.post(`/printing/jobs/${job.id}/ready`,{token:frame.claim});check();
  const original=connection.bridge.prepare('print',{requestId:frame.request_id,jobId:job.id,claimToken:frame.claim,payloadHash:frame.payload_hash,printerId:printer.slice(8),output:decoded(frame.raw)});
  frame.phase='local_started';save();
  const receipt=await original.retry();check();
  const state=receipt.status;
  if(state!=='submitted'&&state!=='uncertain'&&state!=='not_submitted')throw new DesktopUnavailable('Original local receipt is unavailable; inspect retained evidence');
  frame.phase=state;frame.receipt=receipt;save();
  if(state!=='submitted')throw new DesktopUnavailable('Original local outcome is '+state+'; no automatic resubmission');
  await client.post(`/printing/jobs/${job.id}/result`,{token:frame.claim,outcome:'submitted'});check();
}
