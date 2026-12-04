import {useEffect,useState} from 'react';
import {createPrintScope} from '../printing/context';
import {DEFAULT_SELLING,cachedSellingValues,sellingValues,type SellingValues} from './selling';
import {useResolvedToolTheme} from '../preferences/appearance';
type Client={get:<T>(url:string,config:{params:Record<string,string>;signal:AbortSignal})=>Promise<{data:T}>};
export function useSellingPreferences(company:string,branch:string,identity:string,client:Client,enabled:boolean,cacheIdentity=identity){
 const scope=JSON.stringify([company,branch,identity,enabled]),cacheKey=`apex_pos_selling_appearance_v1:${company}:${branch}:${cacheIdentity}`,[saved,setSaved]=useState<{scope:string;values:SellingValues;fresh:boolean}|null>(null),[epoch,setEpoch]=useState(0);
 useEffect(()=>{const changed=()=>setEpoch(n=>n+1);for(const event of ['focus','online','pos-selling-preferences-changed','apex-session-invalidated'])window.addEventListener(event,changed);return()=>{for(const event of ['focus','online','pos-selling-preferences-changed','apex-session-invalidated'])window.removeEventListener(event,changed)}},[]);
 useEffect(()=>{const controller=new AbortController(),context=createPrintScope();
  let cached=DEFAULT_SELLING;try{cached=cachedSellingValues(JSON.parse(localStorage.getItem(cacheKey)||'null'))}catch{/* Appearance failure never changes authentication or queues. */}
  setSaved(previous=>previous?.scope===scope?previous:{scope,values:cached,fresh:false});
  if(enabled&&company&&branch){const device=localStorage.getItem('device_id');void client.get<{contract_version:string;effective:unknown}>(`/settings/pos-preferences/${company}`,{params:{branch_id:branch,...(device?{device_id:device}:{})},signal:controller.signal}).then(({data})=>{
   if(!controller.signal.aborted&&context.isCurrent()){if(data.contract_version==='pos-selling-preferences-v1'){const values=sellingValues(data.effective);setSaved({scope,values,fresh:true});try{localStorage.setItem(cacheKey,JSON.stringify(cachedSellingValues(values)))}catch{/* Keep current appearance without clearing business evidence. */}}else setSaved({scope,values:cached,fresh:false})}
  }).catch((error:any)=>{if(!controller.signal.aborted&&context.isCurrent()&&error.response)setSaved({scope,values:cached,fresh:false})});}
  return()=>controller.abort();
 },[company,branch,identity,client,enabled,scope,cacheKey,epoch]);
 const current=saved?.scope===scope?saved:null,values=enabled&&current?current.values:DEFAULT_SELLING;return {values,loaded:enabled&&Boolean(current?.fresh),theme:useResolvedToolTheme(values.color_scheme)};
}
