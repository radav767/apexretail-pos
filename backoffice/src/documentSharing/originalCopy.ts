/** Original I03 manual sharing: no provider send, public PDF URL or delivery claim. */
export const MAX_COPY_BYTES = 2_000_000;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export type OriginalOutput = {id:string;company_id:string;branch_id:string|null;kind:string;payload:{format:string;content_type:string;content_digest:string;size_bytes:number}};
export function validateOriginal(output:OriginalOutput,company:string,branch:string|null) {
  if (!UUID.test(company)||!UUID.test(output.id)||output.company_id!==company||output.kind!=='document_output'||output.branch_id&&output.branch_id!==branch) throw Error('Original output scope differs.');
  const p=output.payload;
  if (p.format!=='pdf'||p.content_type!=='application/pdf'||!/^[a-f0-9]{64}$/.test(p.content_digest)||!Number.isInteger(p.size_bytes)||p.size_bytes<5||p.size_bytes>MAX_COPY_BYTES) throw Error('Choose a bounded saved original PDF.');
  return {id:output.id,digest:p.content_digest,size:p.size_bytes,filename:`apexpos-document-${output.id}.pdf`};
}
export async function verifyOriginal(blob:Blob,expected:ReturnType<typeof validateOriginal>,digest:(data:ArrayBuffer)=>Promise<ArrayBuffer>=data=>crypto.subtle.digest('SHA-256',data)) {
  if(blob.size!==expected.size||blob.size>MAX_COPY_BYTES)throw Error('Original PDF size changed. Nothing was shared.');
  const raw=await blob.arrayBuffer();
  if(new TextDecoder().decode(raw.slice(0,5))!=='%PDF-')throw Error('Original PDF signature is unavailable.');
  const checksum=Array.from(new Uint8Array(await digest(raw))).map(n=>n.toString(16).padStart(2,'0')).join('');
  if(checksum!==expected.digest)throw Error('Original PDF digest changed. Nothing was shared.');
  return new File([raw],expected.filename,{type:'application/pdf'});
}
export function whatsappIntent() {
  // No phone, reusable URL, bearer, note or document data enters the URL.
  return 'https://wa.me/?text='+encodeURIComponent('Please see the original business document PDF I am attaching.');
}
export function samePreparedScope(original:{scope:string;epoch:number;revision:number},current:{scope:string;epoch:number;revision:number}) {
  return original.scope===current.scope&&original.epoch===current.epoch&&original.revision===current.revision;
}
