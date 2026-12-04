import {useEffect,useRef,useState} from 'react';
import DesktopConnectionPanel from '../../../pos-web/src/printing/DesktopConnectionPanel';
import {contextGeneration} from '../api/businessSession';
type Device={id:string;name:string;branch_id:string|null;assignment_revision:number;active:boolean;deleted?:boolean;removed_at?:string|null;deactivated_at?:string|null};
type Api={get:<T=any>(url:string)=>Promise<{data:T}>;post:<T=any>(url:string,body?:unknown)=>Promise<{data:T}>};
/** Backoffice identity only. Never infer owner/target from POS browser state. */
export default function BackofficeDesktopConnection({companyId,api,canConfigure=false}:{companyId:string;api:Api;canConfigure?:boolean}){
  const[devices,setDevices]=useState<Device[]>([]),[selected,setSelected]=useState(''),[message,setMessage]=useState('');
  const currentDevices=useRef(devices),selection=useRef(selected);currentDevices.current=devices;selection.current=selected;
  const epoch=contextGeneration(),token=sessionStorage.getItem('backoffice_token'),actor=sessionStorage.getItem('backoffice_user_id'),company=sessionStorage.getItem('backoffice_company_id');
  const current=()=>epoch===contextGeneration()&&Boolean(token&&actor)&&company===companyId&&sessionStorage.getItem('backoffice_token')===token&&sessionStorage.getItem('backoffice_user_id')===actor&&sessionStorage.getItem('backoffice_company_id')===company;
  async function refresh(){if(!canConfigure||!current())return;try{const{data}=await api.get<Device[]>(`/devices/${companyId}`);if(!current())return;const rows=data.filter(d=>d.active&&!d.deleted&&!d.removed_at&&!d.deactivated_at&&d.branch_id&&Number.isSafeInteger(d.assignment_revision)&&d.assignment_revision>0);setDevices(rows);if(selection.current&&!rows.some(d=>d.id===selection.current))setSelected('');setMessage('');}catch{if(current())setMessage('Current authorized register metadata is unavailable. No default revision, permission or subscription override was used.');}}
  useEffect(()=>{void refresh();},[companyId,canConfigure,epoch,token,actor]);
  const device=devices.find(d=>d.id===selected),target=device&&device.branch_id?{companyId,branchId:device.branch_id,deviceId:device.id,assignmentRevision:device.assignment_revision}:null;
  const selectedNow=selected,currentTarget=()=>current()&&selection.current===selectedNow;
  return <section aria-label="Backoffice desktop printer setup"><h3>Local workstation printer</h3><p>Administration remains in Backoffice. Only explicitly paired workstation queues can use silent desktop printing. Existing devices and printer stations are preserved.</p>
    {canConfigure?<><label>Current authorized register<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Choose register</option>{devices.map(d=><option value={d.id} key={d.id}>{d.name} · revision {d.assignment_revision}</option>)}</select></label><button onClick={()=>void refresh()}>Refresh authorized registers</button></>:<p>Printer/device-management access is required.</p>}
    {message&&<p role="status">{message}</p>}
    <DesktopConnectionPanel target={target} actorKey={actor?'user:'+actor:''} api={api} canConfigure={canConfigure} current={currentTarget} currentRevision={()=>currentDevices.current.find(d=>d.id===selectedNow)?.assignment_revision??null}/>
  </section>;
}
