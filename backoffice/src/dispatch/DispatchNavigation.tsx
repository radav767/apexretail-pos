import {useEffect,useState} from 'react';
import {api} from '../api/client';
import {contextGeneration} from '../api/businessSession';
export default function DispatchNavigation({companyId,active,onOpen}:{companyId:string;active:boolean;onOpen:()=>void}){
 const [visible,setVisible]=useState(false);
 useEffect(()=>{let alive=true;const epoch=contextGeneration();setVisible(false);void api.get(`/dispatch/${companyId}/availability`).then(({data})=>{if(alive&&epoch===contextGeneration())setVisible(data.historical_evidence===true||(data.business_enabled===true&&data.explicit_entitlement===true))}).catch(()=>{});const retire=()=>{if(contextGeneration()!==epoch)setVisible(false)};window.addEventListener('business-context-changed',retire);return()=>{alive=false;window.removeEventListener('business-context-changed',retire)}},[companyId]);
 return visible?<button className={active?'active':''} onClick={onOpen}>Delivery dispatch</button>:null
}
