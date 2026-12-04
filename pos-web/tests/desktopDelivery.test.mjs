import {test} from 'node:test';import assert from 'node:assert/strict';
import {prepareDesktopConnection,activateDesktopConnection,disconnectDesktopConnection} from '../src/printing/desktopConnection.ts';
import {deliverDesktopJob} from '../src/printing/desktopDelivery.ts';
import {DesktopContextChanged,DesktopUnavailable} from '../src/printing/desktopBridge.ts';
const id='11111111-1111-4111-8111-111111111111',hash='d'.repeat(64),queue='a'.repeat(64),pair='22222222-2222-4222-8222-222222222222';
const store=()=>{const data=new Map();return {getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),data};};
function fixture(){disconnectDesktopConnection();let current=true,revision=1;const calls=[],local=[],grants=new Map(),history=[];let lostLocal=false,lostResult=false,claimLost=false;
 const client={post:async(path,body)=>{
  calls.push([path,structuredClone(body)]);
  if(path.endsWith('/grants')){const gid=crypto.randomUUID();grants.set(gid,body);return {data:{contract_version:'desktop-print-grant-v1',grant_id:gid,token:'G'.repeat(43),expires_at:new Date(Date.now()+30000).toISOString(),purpose:body.purpose,pairing_id:pair}};}
  if(path.endsWith('/claim')&&claimLost){claimLost=false;throw Error('lost original claim');}
  if(path.endsWith('/result')&&lostResult){lostResult=false;throw Error('lost original result');}
  return {data:{}};
 }};
 const fetch=async(url,init)=>{local.push([url,init.body]);const envelope=JSON.parse(init.body),grant=grants.get(envelope.grant_id);
  if(url.endsWith('/status'))return Response.json({attempts:history,physical_output_confirmed:false});
  assert.ok(url.endsWith('/print'));const claim=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(grant.claim_token)))),b=>b.toString(16).padStart(2,'0')).join('');
  history.push({claim_hash:claim,status:'submitted',output_sha256:grant.output_sha256,original_assignment_revision:1,spool_reference:'fixture-only:7',physical_output_confirmed:false});
  if(lostLocal){lostLocal=false;throw Error('lost original local response');}
  return Response.json({status:'submitted',output_sha256:grant.output_sha256,physical_output_confirmed:false});
 };
 const bind=(actorKey='synthetic-user')=>activateDesktopConnection(prepareDesktopConnection({scope:{companyId:id,branchId:id,deviceId:id,assignmentRevision:1,pairingId:pair},actorKey,stationIds:[id],port:17443,pairingSecret:'P'.repeat(43),current:()=>current,currentRevision:()=>revision,client,fetch}));bind();
 const job={id,station_id:id,status:'pending',attempts:0,payload_hash:hash,payload:{printer:{address:'desktop:'+queue}}};
 return {client,calls,local,history,job,storage:store(),current:()=>current,bind,revision:v=>revision=v,logout:()=>current=false,loseLocal:()=>lostLocal=true,loseResult:()=>lostResult=true,loseClaim:()=>claimLost=true};
}
test('lost local response recovery reads original receipt, never re-renders/reclaims/reprints',async()=>{
 const f=fixture();f.loseLocal();let renders=0;const render=()=>{renders++;return new Uint8Array([27,64,10]);};
 await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,render,f.storage),/lost original local/);
 const before=[...f.storage.data.values()][0];await deliverDesktopJob({...f.job,status:'sending'},f.client,f.current,()=>{throw Error('must not rerender');},f.storage);
 assert.equal(renders,1);assert.equal(f.local.filter(([url])=>url.endsWith('/print')).length,1);assert.equal(f.local.filter(([url])=>url.endsWith('/status')).length,1);
 assert.equal(f.calls.filter(([url])=>url.endsWith('/claim')).length,1);const frame=JSON.parse([...f.storage.data.values()][0]);assert.equal(frame.phase,'submitted');assert.equal(frame.raw,JSON.parse(before).raw);assert.equal(frame.claim,JSON.parse(before).claim);
 assert.equal([...f.storage.data.values()][0].includes('PPPP'),false);assert.equal([...f.storage.data.values()][0].includes('GGGG'),false);
});
test('lost result acknowledgement retries exact original token and no local operation',async()=>{
 const f=fixture();f.loseResult();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>new Uint8Array([10]),f.storage),/lost original result/);
 await deliverDesktopJob({...f.job,status:'submitted'},f.client,f.current,()=>{throw Error('no rerender');},f.storage);
 const result=f.calls.filter(([url])=>url.endsWith('/result'));assert.equal(result.length,2);assert.deepEqual(result[0][1],result[1][1]);assert.equal(f.local.length,1);
});
test('lost claim retains original token and output; a conflicting claim is fenced by readiness',async()=>{
 const f=fixture();f.loseClaim();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>new Uint8Array([10]),f.storage),/lost original claim/);
 const original=JSON.parse([...f.storage.data.values()][0]);let ready=false;const post=f.client.post;
 f.client.post=async(path,body)=>{if(path.endsWith('/claim')){const error=Error('same claim in flight');error.response={status:409};throw error;}if(path.endsWith('/ready'))ready=true;return post(path,body);};
 await deliverDesktopJob({...f.job,status:'sending'},f.client,f.current,()=>{throw Error('no rerender');},f.storage);
 assert.ok(ready);assert.equal(JSON.parse([...f.storage.data.values()][0]).claim,original.claim);assert.equal(f.local.length,1);
 const g=fixture();g.loseClaim();await assert.rejects(deliverDesktopJob(g.job,g.client,g.current,()=>new Uint8Array([10]),g.storage));
 g.client.post=async()=>{const error=Error('different original claim');error.response={status:409};throw error;};
 await assert.rejects(deliverDesktopJob({...g.job,status:'sending'},g.client,g.current,()=>{throw Error();},g.storage));assert.equal(g.local.length,0);
});
test('actor/revision/logout changes preserve pending evidence and cannot hand off or inherit frame',async()=>{
 const f=fixture();f.loseLocal();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>new Uint8Array([10]),f.storage));const saved=[...f.storage.data.values()][0];
 f.revision(2);await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>{throw Error();},f.storage),DesktopUnavailable);assert.equal([...f.storage.data.values()][0],saved);
 f.revision(1);f.bind('another-synthetic-user');await assert.rejects(deliverDesktopJob({...f.job,status:'sending'},f.client,f.current,()=>{throw Error();},f.storage),DesktopUnavailable);
 f.logout();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>{throw Error();},f.storage),DesktopUnavailable);assert.equal(f.local.length,1);assert.equal([...f.storage.data.values()][0],saved);
});
test('changed source, unknown/no local outcome or storage failure never creates replacement output',async()=>{
 const f=fixture();f.loseLocal();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>new Uint8Array([10]),f.storage));
 await assert.rejects(deliverDesktopJob({...f.job,payload_hash:'0'.repeat(64)},f.client,f.current,()=>{throw Error();},f.storage),DesktopUnavailable);
 f.history[0].status='uncertain';await assert.rejects(deliverDesktopJob({...f.job,status:'sending'},f.client,f.current,()=>{throw Error();},f.storage),/uncertain/);assert.equal(f.local.filter(([url])=>url.endsWith('/print')).length,1);
 const g=fixture();await assert.rejects(deliverDesktopJob({...g.job,status:'sending'},g.client,g.current,()=>{throw Error();},g.storage),DesktopUnavailable);assert.equal(g.calls.length,0);
 const h=fixture();h.storage.setItem=()=>{throw Error('synthetic quota');};await assert.rejects(deliverDesktopJob(h.job,h.client,h.current,()=>new Uint8Array([10]),h.storage),/quota/);assert.equal(h.calls.length,0);
});

test('only explicit server-authorized retry archives original attempt and reuses saved bytes',async()=>{
 const f=fixture();f.loseLocal();await assert.rejects(deliverDesktopJob(f.job,f.client,f.current,()=>new Uint8Array([27,64,10]),f.storage));
 const original=JSON.parse([...f.storage.data.values()][0]);
 await assert.rejects(deliverDesktopJob({...f.job,status:'sending',attempts:1},f.client,f.current,()=>{throw Error();},f.storage,true),/server-authorized/);
 await assert.rejects(deliverDesktopJob({...f.job,status:'pending',attempts:0},f.client,f.current,()=>{throw Error();},f.storage,true),/server-authorized/);
 await deliverDesktopJob({...f.job,status:'pending',attempts:1},f.client,f.current,()=>{throw Error('never rerender');},f.storage,true);
 const frames=[...f.storage.data.values()].map(JSON.parse),archived=frames.find(x=>x.request_id===original.request_id),next=frames.find(x=>x.request_id!==original.request_id);
 assert.deepEqual(archived,original);assert.equal(next.raw,original.raw);assert.notEqual(next.claim,original.claim);assert.equal(f.local.filter(([url])=>url.endsWith('/print')).length,2);
});
