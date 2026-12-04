/** E03 loopback protocol only. Cloud credentials stay inside the injected API client.
 * No auto retry, new cloud claim, offline authorization or OS-success assertion.
 */
export type DesktopScope = Readonly<{
  companyId: string; branchId: string; deviceId: string;
  assignmentRevision: number; pairingId: string;
}>;
type Grant = {contract_version: string; grant_id: string; token: string;
  expires_at: string; purpose: string; pairing_id: string};
type Options = {scope: DesktopScope; port: number; pairingSecret: string;
  current: () => boolean; currentRevision: () => number | null;
  issue: (body: Readonly<Record<string, unknown>>) => Promise<Grant>;
  fetch?: typeof fetch; uuid?: () => string};
export type DesktopOperation = 'enumerate' | 'select' | 'print' | 'status' | 'recover-output';
export class DesktopContextChanged extends Error {}
export class DesktopUnavailable extends Error {}
const uuidPattern=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const hashPattern=/^[0-9a-f]{64}$/;
const opaquePattern=/^[A-Za-z0-9_-]{43}$/;
export function createDesktopBridge(options: Options) {
  const scope=Object.freeze({...options.scope}), revision=scope.assignmentRevision;
  if (![scope.companyId,scope.branchId,scope.deviceId,scope.pairingId].every(x=>uuidPattern.test(x)) ||
      !Number.isSafeInteger(revision) || revision<1 || !Number.isSafeInteger(options.port) ||
      options.port<1024 || options.port>65535 || !opaquePattern.test(options.pairingSecret))
    throw new DesktopUnavailable('An explicitly commissioned local profile is required');
  const localFetch=options.fetch ?? fetch, newUuid=options.uuid ?? (()=>crypto.randomUUID());
  const check=()=>{
    if (!options.current() || options.currentRevision()!==revision)
      throw new DesktopContextChanged('Original print identity/register changed; retain the original request');
  };
  /** Prepare once and retain the returned original request until resolved.
   * retry() reuses that body/grant/bytes. Expiry requires explicit review, never
   * silently renews or re-renders a possibly submitted job.
   */
  function prepare(operation: DesktopOperation, data: {
    requestId?: string; jobId?: string; claimToken?: string; payloadHash?: string;
    printerId?: string; output?: Uint8Array;
  } = {}) {
    check();
    if (data.printerId!==undefined && !hashPattern.test(data.printerId)) throw new DesktopUnavailable('Invalid local queue identity');
    if ((operation==='select' || operation==='print') && !data.printerId) throw new DesktopUnavailable('Select the original approved queue');
    if ((operation==='status' || operation==='recover-output' || operation==='print') && (!data.jobId || !uuidPattern.test(data.jobId))) throw new DesktopUnavailable('Original job identity required');
    if (operation==='print' && (!data.claimToken || data.claimToken.length<32 || data.claimToken.length>120 || !data.payloadHash || !hashPattern.test(data.payloadHash) || !data.output || data.output.length<1 || data.output.length>2*1024*1024)) throw new DesktopUnavailable('Exact original claim, source and bounded bytes required');
    const original=data.output?.slice(), requestId=data.requestId ?? newUuid();
    if(!uuidPattern.test(requestId))throw new DesktopUnavailable('Original request identity is invalid');
    const base=Object.freeze({contract_version:'desktop-print-grant-v1',request_id:requestId,
      company_id:scope.companyId,branch_id:scope.branchId,device_id:scope.deviceId,
      assignment_revision:revision,pairing_id:scope.pairingId,
      purpose:operation==='recover-output'?'status':operation,
      ...((operation==='print'||operation==='status'||operation==='recover-output')?{job_id:data.jobId}:{})});
    // All primitive inputs captured before the first await; callers cannot edit
    // an outstanding original claim or printer through the data object.
    const claim=data.claimToken,payload=data.payloadHash,printer=data.printerId;
    let envelope: Readonly<Record<string,unknown>> | undefined, localBody: string | undefined;
    let grant: Grant | undefined, issuing: Promise<Grant> | undefined, executing=false;
    async function requestGrant() {
      check();
      if (!envelope) {
        let extra={};
        if (operation==='print') {
          const bytes=original!;
          const digest=await crypto.subtle.digest('SHA-256',bytes); check();
          extra={claim_token:claim,payload_hash:payload,printer_id:printer,
            output_sha256:Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join(''),output_bytes:bytes.length};
        }
        envelope=Object.freeze({...base,...extra});
      }
      const result=await options.issue(envelope); check();
      if (result.contract_version!=='desktop-print-grant-v1' || result.purpose!==base.purpose ||
          result.pairing_id!==scope.pairingId || !uuidPattern.test(result.grant_id) || !opaquePattern.test(result.token) ||
          !Number.isFinite(Date.parse(result.expires_at)) || Date.parse(result.expires_at)<=Date.now())
        throw new DesktopUnavailable('Original desktop grant is invalid or expired');
      return Object.freeze({...result});
    }
    return Object.freeze({requestId, originalRequest:()=>envelope,
      async retry(): Promise<Readonly<Record<string,unknown>>> {
        check();
        if (executing) throw new DesktopUnavailable('Original request is already in progress');
        executing=true;
        try {
          if (!grant) {
            // Lost issue response is retried using this exact original envelope.
            // Failed promises are discarded, never the original request identity.
            issuing ??=requestGrant();
            try {grant=await issuing;} finally {issuing=undefined;}
          }
          check();
          if (Date.parse(grant.expires_at)<=Date.now()) throw new DesktopUnavailable('Original grant expired; inspect retained cloud/local evidence before another authorized attempt');
          if (!localBody) {
            let raw: string | undefined;
            if (original) {let s=''; for (const byte of original) s+=String.fromCharCode(byte); raw=btoa(s);}
            localBody=JSON.stringify({grant_id:grant.grant_id,token:grant.token,
              ...((operation==='print'||operation==='select')?{printer_id:printer}:{}),
              ...(operation==='print'?{raw_data_base64:raw}:{})});
          }
          check();
          const response=await localFetch(`https://127.0.0.1:${options.port}/${operation}`,{
            method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+options.pairingSecret},
            body:localBody,credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'});
          check();
          // Bound before decoding; a local error never becomes a fake success.
          const reader=response.body?.getReader(); if (!reader) throw new DesktopUnavailable('Local bridge response unavailable');
          const chunks: Uint8Array[]=[]; let size=0;
          while (true) {const next=await reader.read(); check(); if(next.done)break;
            size+=next.value.length; if(size>3*1024*1024){await reader.cancel();throw new DesktopUnavailable('Local response exceeds its bound');} chunks.push(next.value);}
          if (!response.ok) throw new DesktopUnavailable('Local operation was rejected; retain the original request');
          const bytes=new Uint8Array(size);let at=0;for(const chunk of chunks){bytes.set(chunk,at);at+=chunk.length;}
          let result: Record<string,unknown>;try {result=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch{throw new DesktopUnavailable('Invalid local response');}
          check();
          if (!result || typeof result!=='object' || Array.isArray(result) || result.physical_output_confirmed!==false)
            throw new DesktopUnavailable('Local output cannot attest physical printing');
          return Object.freeze(result);
        } finally {executing=false;}
      }
    });
  }
  return Object.freeze({prepare});
}
