import {splitCollectionPaymentRows,type SplitCollectionAccounting} from "../refunds/splitCollectionReceipt";
import {collectionPaymentRows,type CollectionAccounting} from './collectionReceipt';
import { splitPaymentRows } from './splitReceipt';
import type { SplitAccounting } from './splitReceipt';
export default function AllocationDetails({accounting,collection,combined,total,method}:{accounting?:SplitAccounting|null;collection?:CollectionAccounting|null;combined?:SplitCollectionAccounting|null;total:string;method:string}) {
  if (method==='split_collection_refund') return <dl aria-label="Recorded original split-credit allocations">{splitCollectionPaymentRows(combined,total).map(([label,value],index)=><div key={index} style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,1fr)',gap:8,padding:4}}><dt>{label}</dt><dd style={{margin:0,overflowWrap:'anywhere'}}>{value}</dd></div>)}</dl>;
  if (method==='collection_refund') return <dl aria-label="Recorded collected-credit allocations">{collectionPaymentRows(collection,total).map(([label,value],index)=><div key={index} style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,1fr)',gap:8,padding:4}}><dt>{label}</dt><dd style={{margin:0,overflowWrap:'anywhere'}}>{value}</dd></div>)}</dl>;
  if (!['split','split_refund'].includes(method)) return null;
  return <dl aria-label="Recorded split allocations">{splitPaymentRows(accounting,total,method).map(([label,value],index)=><div key={index} style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,1fr)',gap:8,padding:4}}><dt>{label}</dt><dd style={{margin:0,overflowWrap:'anywhere'}}>{value}</dd></div>)}</dl>;
}
