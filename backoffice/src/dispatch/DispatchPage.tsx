import {useEffect,useRef,useState} from 'react';
import {api} from '../api/client';
import {contextGeneration} from '../api/businessSession';
import DispatchWorkspace from './DispatchWorkspace';
/** Operational menu destination; administration is a separate settings child. */
export default function DispatchPage({companyId}:{companyId:string}){
 const [branches,setBranches]=useState<any[]>([]),[branch,setBranch]=useState(''),[message,setMessage]=useState(''),[posting,setPosting]=useState(false);const generation=useRef(0);
 useEffect(()=>{const revision=++generation.current,epoch=contextGeneration();setBranches([]);setBranch('');void api.get(`/devices/branches/${companyId}`).then(({data})=>{if(revision===generation.current&&epoch===contextGeneration()){setBranches(data);if(data.length===1)setBranch(data[0].id)}}).catch(()=>{if(revision===generation.current&&epoch===contextGeneration())setMessage('Permitted source locations are unavailable.')});return()=>{generation.current++}},[companyId]);
 useEffect(()=>{const epoch=contextGeneration();let active=true;setPosting(false);void api.get(`/dispatch/${companyId}/availability`).then(({data})=>{if(active&&epoch===contextGeneration())setPosting(data.posting_available===true)}).catch(()=>{});return()=>{active=false}},[companyId,branch]);
 return <><label>Dispatch source location<select value={branch} onChange={e=>setBranch(e.target.value)}><option value="">Choose permitted location</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label><p role="status">{message}</p>{branch&&<DispatchWorkspace key={companyId+':'+branch} companyId={companyId} branchId={branch} actorId={sessionStorage.getItem('backoffice_user_id')||''} client={api} postingQualified={posting}/>}</>
}
