export const DISPLAY_PREFIX='apexpos-customer-display-v1:';
export const DISPLAY_STALE_MS=3500;
export type DisplayLine={name:string;quantity:string;amount:string};
export type DisplaySnapshot={lines:DisplayLine[];subtotal:string;tax:string;total:string;currency:string;discount:string};
export function validDisplayToken(value:unknown):value is string{return typeof value==='string'&&/^[a-f0-9]{32}$/.test(value)}
/** This channel deliberately carries no identity, customer, credentials or payment status. */
export function safeDisplaySnapshot(raw:unknown):DisplaySnapshot|null{
 if(!raw||typeof raw!=='object')return null;const r=raw as Record<string,unknown>,bounded=(s:unknown,n:number)=>typeof s==='string'&&s.length<=n&&!/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(s);
 if(!Array.isArray(r.lines)||r.lines.length>500||!['subtotal','tax','total','currency','discount'].every(key=>bounded(r[key],key==='currency'?16:80)))return null;
 const lines:DisplayLine[]=[];for(const line of r.lines){if(!line||typeof line!=='object')return null;const p=line as Record<string,unknown>;if(!bounded(p.name,320)||!bounded(p.quantity,60)||!bounded(p.amount,80))return null;lines.push({name:p.name as string,quantity:p.quantity as string,amount:p.amount as string})}
 return {lines,subtotal:r.subtotal as string,tax:r.tax as string,total:r.total as string,currency:r.currency as string,discount:r.discount as string};
}
export function displayTokenFromHash(hash:string):string|null{const token=hash.startsWith('#customer-display=')?hash.slice('#customer-display='.length):'';return validDisplayToken(token)?token:null}
