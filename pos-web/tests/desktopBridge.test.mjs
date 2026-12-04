import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createDesktopBridge, DesktopContextChanged, DesktopUnavailable} from '../src/printing/desktopBridge.ts';
const id='11111111-1111-4111-8111-111111111111', hash='c'.repeat(64);
function fixture() {
  let current=true, revision=1; const issued=[], local=[];
  const opts={scope:{companyId:id,branchId:id,deviceId:id,assignmentRevision:1,pairingId:id},port:17443,pairingSecret:'P'.repeat(43),
    current:()=>current,currentRevision:()=>revision,uuid:()=>id,
    issue:async body=>{issued.push(structuredClone(body));return {contract_version:'desktop-print-grant-v1',grant_id:id,token:'G'.repeat(43),expires_at:new Date(Date.now()+30000).toISOString(),purpose:body.purpose,pairing_id:id};},
    fetch:async(url,init)=>{local.push([url,init]);return Response.json({status:'submitted',physical_output_confirmed:false});}};
  return {opts,issued,local,setCurrent:v=>current=v,setRevision:v=>revision=v};
}
const print={jobId:id,claimToken:'C'.repeat(40),payloadHash:hash,printerId:hash,output:new Uint8Array([27,64,10])};
test('exact lost local response recovery retains original grant, bytes and request with no cloud bearer',async()=>{
  const f=fixture(), raw=print.output.slice(), data={...print,output:raw};let attempt=0;
  const transport=f.opts.fetch;f.opts.fetch=async(...args)=>{const result=await transport(...args);if(++attempt===1)throw Error('synthetic lost response');return result;};
  const pending=createDesktopBridge(f.opts).prepare('print',data);raw[0]=0;data.printerId='f'.repeat(64);
  await assert.rejects(pending.retry(),/lost response/);const result=await pending.retry();
  assert.equal(result.status,'submitted');assert.equal(f.issued.length,1);assert.equal(f.local.length,2);
  assert.equal(f.local[0][1].body,f.local[1][1].body);assert.equal(f.issued[0].request_id,id);
  const local=JSON.parse(f.local[0][1].body);assert.deepEqual([...Buffer.from(local.raw_data_base64,'base64')],[27,64,10]);
  assert.equal(local.printer_id,hash);assert.deepEqual(Object.keys(local).sort(),['grant_id','printer_id','raw_data_base64','token']);
  assert.equal(f.local[0][1].headers.Authorization,'Bearer '+'P'.repeat(43));
  assert.equal(f.local[0][1].credentials,'omit');assert.equal(f.local[0][1].redirect,'error');
});
test('lost cloud response reuses exact envelope, changed revision fences local handoff',async()=>{
  const f=fixture(), issue=f.opts.issue;let attempt=0;
  f.opts.issue=async body=>{const result=await issue(body);if(++attempt===1)throw Error('lost grant response');return result;};
  const pending=createDesktopBridge(f.opts).prepare('print',print);
  await assert.rejects(pending.retry(),/lost grant/);await pending.retry();assert.deepEqual(f.issued[0],f.issued[1]);
  const g=fixture(), next=g.opts.issue;g.opts.issue=async body=>{const grant=await next(body);g.setRevision(2);return grant;};
  await assert.rejects(createDesktopBridge(g.opts).prepare('print',print).retry(),DesktopContextChanged);assert.equal(g.local.length,0);
});
test('old-tab/logout during deferred local response cannot publish result or renew authority',async()=>{
  const f=fixture();let resolve;f.opts.fetch=()=>new Promise(r=>resolve=r);
  const pending=createDesktopBridge(f.opts).prepare('status',{jobId:id});const result=pending.retry();
  while(!resolve)await new Promise(r=>setImmediate(r));f.setCurrent(false);
  resolve(Response.json({physical_output_confirmed:false,attempts:[]}));await assert.rejects(result,DesktopContextChanged);
  await assert.rejects(pending.retry(),DesktopContextChanged);assert.equal(f.issued.length,1);
});
test('expired, false physical success and unbounded local responses fail without reissue',async()=>{
  const f=fixture(), issue=f.opts.issue;f.opts.issue=async body=>({...await issue(body),expires_at:new Date(0).toISOString()});
  await assert.rejects(createDesktopBridge(f.opts).prepare('enumerate').retry(),DesktopUnavailable);assert.equal(f.local.length,0);
  for(const payload of [{physical_output_confirmed:true},['not an authority'],{physical_output_confirmed:false,data:'x'.repeat(3*1024*1024)}]){
    const g=fixture();g.opts.fetch=async()=>Response.json(payload);
    await assert.rejects(createDesktopBridge(g.opts).prepare('enumerate').retry(),DesktopUnavailable);
  }
});
test('recover-output is explicit read authority, never re-renders or submits',async()=>{
  const f=fixture();f.opts.fetch=async(url,init)=>{f.local.push([url,init]);return Response.json({physical_output_confirmed:false,attempts:[],raw_data_base64:'G0AK'});};
  const result=await createDesktopBridge(f.opts).prepare('recover-output',{jobId:id}).retry();
  assert.equal(f.issued[0].purpose,'status');assert.equal(f.local[0][0],'https://127.0.0.1:17443/recover-output');
  assert.equal(result.raw_data_base64,'G0AK');assert.equal('claim_token' in f.issued[0],false);
  assert.deepEqual(Object.keys(JSON.parse(f.local[0][1].body)).sort(),['grant_id','token']);
});
