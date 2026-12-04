import {useRef} from 'react';
import {api} from '../api/client';
import {createPrintScope} from './context';
import DesktopConnectionPanel from './DesktopConnectionPanel';
/** Minimal device setting only. No owner fallback, catalog/admin hierarchy or
 * default register revision; original employee/terminal remains explicit.
 */
export default function PosDesktopConnection({companyId,canConfigure=false}:{companyId:string;canConfigure?:boolean}){
  const original=useRef(createPrintScope());
  const employee=localStorage.getItem('employee_id'),token=localStorage.getItem('employee_token');
  const device=localStorage.getItem('device_id'),branch=localStorage.getItem('branch_id'),stored=localStorage.getItem('device_assignment_revision');
  const revision=stored&&/^[1-9][0-9]*$/.test(stored)?Number(stored):null;
  const target=employee&&token&&device&&branch&&localStorage.getItem('company_id')===companyId&&revision&&Number.isSafeInteger(revision)?{companyId,branchId:branch,deviceId:device,assignmentRevision:revision}:null;
  const current=()=>original.current.isCurrent()&&localStorage.getItem('employee_id')===employee&&localStorage.getItem('employee_token')===token&&localStorage.getItem('company_id')===companyId&&localStorage.getItem('device_id')===device&&localStorage.getItem('branch_id')===branch;
  return <DesktopConnectionPanel target={target} actorKey={employee?'employee:'+employee:''} api={api} canConfigure={canConfigure} canUnlock={Boolean(target)} current={current} currentRevision={()=>{const now=localStorage.getItem('device_assignment_revision');return now&&/^[1-9][0-9]*$/.test(now)?Number(now):null;}}/>;
}
