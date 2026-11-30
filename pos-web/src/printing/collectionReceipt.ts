/** Frozen original-collection disclosure, separate from split tender acceptance. */
export type CollectionAccounting = {
  version: 'collection-receipt-v1'; scope: 'recorded accounting only'; provider_confirmed: false;
  original_sale_id: string; base_code: string; debt_reduction_base: string; cash_refund_base: string;
  legs: Array<{collection_id: string;currency_code: string;currency_places: number;amount_base: string;amount_original: string;rate: string}>;
};
function units(value: string, places: number): bigint {
  if (!Number.isInteger(places)||places<0||places>4||!/^\d{1,18}(\.\d{1,10})?$/.test(value)) throw Error('Invalid original amount');
  const [whole,fraction='']=value.split('.');if (/[1-9]/.test(fraction.slice(places))) throw Error('Invalid saved precision');
  return BigInt(whole)*10n**BigInt(places)+BigInt(fraction.slice(0,places).padEnd(places,'0')||'0');
}
function money(value: string,places: number,code: string){const n=units(value,places),d=10n**BigInt(places);return `${n/d}${places?'.'+(n%d).toString().padStart(places,'0'):''} ${code}`;}
export function collectionPaymentRows(value: CollectionAccounting|null|undefined,total: string): Array<[string,string]> {
  try {
    if (!value||value.version!=='collection-receipt-v1'||value.scope!=='recorded accounting only'||value.provider_confirmed!==false||!/^-[0-9]/.test(total)||!/^[A-Z0-9]{1,8}$/.test(value.base_code)||value.legs.length>500) throw Error('Missing original evidence');
    const debt=units(value.debt_reduction_base,2),cash=units(value.cash_refund_base,2);
    if (debt+cash!==units(total.slice(1),2)||value.legs.reduce((s,r)=>s+units(r.amount_base,2),0n)!==cash||new Set(value.legs.map(r=>r.collection_id)).size!==value.legs.length) throw Error('Original allocations differ');
    const rows: Array<[string,string]>=[['Payment','COLLECTED CREDIT REFUND'],['Scope','Recorded accounting only'],['Debt reduction',money(value.debt_reduction_base,2,value.base_code)]];
    for (const r of value.legs){
      if (!/^[A-Z0-9]{1,8}$/.test(r.currency_code)||!/^[0-9a-f-]{36}$/i.test(r.collection_id)||!/^\d{1,10}(\.\d{1,10})?$/.test(r.rate)||/^0(?:\.0+)?$/.test(r.rate)||units(r.amount_base,2)<=0n||units(r.amount_original,r.currency_places)<=0n) throw Error('Invalid original collection');
      rows.push(['Cash refund',money(r.amount_original,r.currency_places,r.currency_code)],['Base reversal',money(r.amount_base,2,value.base_code)],['Original collection',r.collection_id]);
      if(r.currency_code!==value.base_code)rows.push(['Rate 1 '+value.base_code,r.rate+' '+r.currency_code]);
    }
    return rows;
  }catch{return [['Collected-credit detail','UNAVAILABLE'],['Action','Review original receipt']];}
}
