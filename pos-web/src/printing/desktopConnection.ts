import {createDesktopBridge, DesktopUnavailable} from './desktopBridge.ts';
import type {DesktopScope} from './desktopBridge.ts';
type Client={post:<T=any>(url:string,body?:unknown)=>Promise<{data:T}>};
type Connection={scope:DesktopScope;actorKey:string;stationIds:readonly string[];
  current:()=>boolean;currentRevision:()=>number|null;bridge:ReturnType<typeof createDesktopBridge>};
let active:Connection|undefined;
let generation=0;
if(typeof window!=='undefined')window.addEventListener('business-context-changed',()=>{active=undefined;generation++;});
/** Session-memory pairing only. Disconnect never deletes pending requests/queues. */
export function disconnectDesktopConnection(){active=undefined;generation++;}
export function prepareDesktopConnection(input:{scope:DesktopScope;actorKey:string;stationIds:readonly string[];
  port:number;pairingSecret:string;current:()=>boolean;currentRevision:()=>number|null;client:Client;fetch?:typeof fetch}) {
  if(!input.actorKey || !input.stationIds.length)throw new DesktopUnavailable('Select an authenticated actor and original configured station');
  const epoch=generation, scope=Object.freeze({...input.scope});
  const current=()=>epoch===generation && input.current() && input.currentRevision()===scope.assignmentRevision;
  const bridge=createDesktopBridge({...input,scope,current,issue:async body=>(await input.client.post('/printing/desktop/grants',body)).data});
  return Object.freeze({scope,actorKey:input.actorKey,stationIds:Object.freeze([...input.stationIds]),current,currentRevision:input.currentRevision,bridge});
}
export function activateDesktopConnection(connection:Connection){if(!connection.current())throw new DesktopUnavailable('Original connection context changed');active=connection;}
export function getDesktopConnection(stationId:string):Connection {
  if(!active || !active.current() || !active.stationIds.includes(stationId))throw new DesktopUnavailable('Unlock the explicitly paired desktop bridge for this original station and current register first');
  return active;
}
