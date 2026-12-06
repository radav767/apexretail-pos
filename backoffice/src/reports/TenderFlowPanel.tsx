import {useEffect, useRef, useState} from "react";
import {api} from "../api/client";
import {contextGeneration} from "../api/businessSession";

type Event = {event_id:string; kind:string; occurred_at:string; receipt_number:string|null; method:string;
  base_code:string|null; currency_code:string|null; applied_base:string|null; debt_delta:string|null;
  original_net:string|null; tender:string|null; change:string|null; rate:string|null; unknown_provenance:boolean};
type Total = {base_code:string|null; method:string; applied_base:string|null; debt_delta:string|null;
  known_drawer_valuation:string|null; known_allocation_variance:string|null; known_tender_change_variance:string|null; unknown_count:number};
type Native = {currency_code:string|null; known_tender:string|null; known_change:string|null; known_net:string|null; unknown_count:number};
type Revenue = {base_code:string|null; billed:string|null; tax:string|null; cost:string|null; unknown_cost_receipts:number; unknown_tax_receipts:number};
type Report = {cost_visible:boolean; valuation_evidence_contract:"saved-tax-cost-evidence-v1"; start_inclusive:string; end_exclusive:string; event_count:number; events:Event[];
  totals:Total[]; cash_original_units:Native[]; revenue:Revenue[]; provider_confirmed:false};
export function amount(value:string|null|undefined, code:string|null) {
  return value == null ? "Unavailable" : `${value} ${code || "(currency unavailable)"}`;
}
export function eventLabel(event:Event) {
  if(event.event_id.startsWith("split-original-tender-refund:")) return "Original cash tender reversal";
  if(event.event_id.startsWith("split-credit-collection-refund:") || event.event_id.startsWith("collection-refund:")) return "Collected-credit cash reversal";
  return ({original_payment:"Original payment",credit_origination:"Credit debt originated",credit_collection:"Credit collection",debt_reduction:"Unpaid debt reduction",paid_refund:"Original payment refund"} as Record<string,string>)[event.kind] || "Recorded event";
}

/** One read-only server snapshot; native currencies and debt never share a total. */
export default function TenderFlowPanel({companyId}:{companyId:string}) {
  const [start,setStart]=useState(()=>new Date(Date.now()-86400000).toISOString().slice(0,19));
  const [end,setEnd]=useState(()=>new Date().toISOString().slice(0,19));
  const [report,setReport]=useState<Report|null>(null),[offset,setOffset]=useState(0);
  const [busy,setBusy]=useState(false),[message,setMessage]=useState("");
  const sequence=useRef(0),controller=useRef<AbortController|null>(null),alive=useRef(true);
  const scope=useRef(companyId);scope.current=companyId;
  function retire() {sequence.current++;controller.current?.abort();setReport(null);setBusy(false)}
  useEffect(()=>{alive.current=true;const changed=()=>retire();window.addEventListener("business-context-changed",changed);
    return()=>{alive.current=false;sequence.current++;controller.current?.abort();window.removeEventListener("business-context-changed",changed)}},[]);
  useEffect(()=>{retire();setOffset(0);setMessage("")},[companyId,start,end]);
  async function load(next=0) {
    const from=new Date(start+"Z"),to=new Date(end+"Z");
    if(!Number.isFinite(+from)||!Number.isFinite(+to)||+to<=+from||+to-+from>366*86400000){setMessage("Choose a positive UTC period of at most 366 days.");return}
    controller.current?.abort();const abort=new AbortController();controller.current=abort;
    const request=++sequence.current,epoch=contextGeneration(),company=companyId;
    const current=()=>alive.current&&request===sequence.current&&epoch===contextGeneration()&&company===scope.current&&!abort.signal.aborted;
    setBusy(true);setMessage("");
    try {
      const {data}=await api.get<Report>(`/reports/tender-flows/${company}`,{params:{start:from.toISOString(),end:to.toISOString(),limit:25,offset:next},signal:abort.signal});
      if(!current())return;
      if(data.valuation_evidence_contract!=="saved-tax-cost-evidence-v1"||data.provider_confirmed!==false||!Array.isArray(data.events)||data.events.length>25)throw Error("Unsupported report");
      setReport(data);setOffset(next);
    }catch{if(current()){setReport(null);setMessage("Recorded payments are unavailable for this account, connection or period.")}}
    finally{if(current())setBusy(false)}
  }
  return <section className="reports-panel" aria-label="Recorded payments and debt">
    <h3>Recorded payments and debt</h3>
    <p>This separate payment period uses UTC start inclusive and end exclusive. Sales, collections and returns keep their original event dates. Recorded accounting does not confirm provider transactions or a physical cash count.</p>
    <div className="reports-filters">
      <label>Payment report start (UTC)<input type="datetime-local" step="1" value={start} onChange={e=>setStart(e.target.value)} disabled={busy}/></label>
      <label>Payment report end (UTC)<input type="datetime-local" step="1" value={end} onChange={e=>setEnd(e.target.value)} disabled={busy}/></label>
      <button type="button" disabled={busy||!companyId} onClick={()=>void load(0)}>{busy?"Reading recorded payments…":"Read recorded payments"}</button>
    </div>
    {message&&<p role="status">{message}</p>}
    {report&&<>
      <p>{report.start_inclusive} ≤ event date &lt; {report.end_exclusive}. {report.event_count} recorded events; summary covers the full period, independent of the current page.</p>
      <div className="reports-table-wrapper"><table><caption>Payments and debt by base currency and method</caption><thead><tr><th scope="col">Base/method</th><th scope="col">Applied payments less refunds</th><th scope="col">Debt change</th><th scope="col">Known frozen-rate cash value</th><th scope="col">Allocation FX variance</th><th scope="col">Tender/change rounding</th><th scope="col">Unknown evidence</th></tr></thead><tbody>
        {report.totals.map(row=><tr key={`${row.base_code}:${row.method}`}><th scope="row">{row.base_code||"Unavailable"} / {row.method}</th><td>{amount(row.applied_base,row.base_code)}</td><td>{amount(row.debt_delta,row.base_code)}</td><td>{amount(row.known_drawer_valuation,row.base_code)}</td><td>{amount(row.known_allocation_variance,row.base_code)}</td><td>{amount(row.known_tender_change_variance,row.base_code)}</td><td>{row.unknown_count}</td></tr>)}
      </tbody></table></div>
      <p>Known subtotals exclude unknown evidence. Frozen-rate cash value is separate from billed revenue and current exchange value.</p>
      <div className="reports-table-wrapper"><table><caption>Original cash units, separately for each currency</caption><thead><tr><th scope="col">Currency</th><th scope="col">Known tender less refunds</th><th scope="col">Known change</th><th scope="col">Known native net</th><th scope="col">Unknown evidence</th></tr></thead><tbody>
        {report.cash_original_units.map(row=><tr key={row.currency_code||"unknown"}><th scope="row">{row.currency_code||"Unavailable"}</th><td>{amount(row.known_tender,row.currency_code)}</td><td>{amount(row.known_change,row.currency_code)}</td><td>{amount(row.known_net,row.currency_code)}</td><td>{row.unknown_count}</td></tr>)}
      </tbody></table></div>
      <div className="reports-table-wrapper"><table><caption>Billed revenue, separately from payments</caption><thead><tr><th scope="col">Base currency</th><th scope="col">Billed sales less returns</th><th scope="col">Tax billed less returns</th>{report.cost_visible&&<th scope="col">Saved cost</th>}</tr></thead><tbody>
        {report.revenue.map(row=><tr key={row.base_code||"unknown"}><th scope="row">{row.base_code||"Unavailable"}</th><td>{amount(row.billed,row.base_code)}</td><td>{row.unknown_tax_receipts!==0?"Unavailable (saved tax evidence missing)":amount(row.tax,row.base_code)}</td>{report.cost_visible&&<td>{row.unknown_cost_receipts!==0?"Unavailable (saved cost evidence missing)":amount(row.cost,row.base_code)}</td>}</tr>)}
      </tbody></table></div>
      <div className="reports-table-wrapper"><table><caption>Original payment, collection and refund events</caption><thead><tr><th scope="col">Saved date</th><th scope="col">Receipt</th><th scope="col">Event</th><th scope="col">Method</th><th scope="col">Applied base</th><th scope="col">Debt change</th><th scope="col">Native net</th><th scope="col">Native tender</th><th scope="col">Native change</th><th scope="col">Frozen rate</th><th scope="col">Evidence</th></tr></thead><tbody>
        {report.events.map(row=><tr key={row.event_id}><td>{row.occurred_at}</td><th scope="row">{row.receipt_number||"Original reference unavailable"}</th><td>{eventLabel(row)}</td><td>{row.method}</td><td>{amount(row.applied_base,row.base_code)}</td><td>{amount(row.debt_delta,row.base_code)}</td><td>{amount(row.original_net,row.currency_code)}</td><td>{amount(row.tender,row.currency_code)}</td><td>{amount(row.change,row.currency_code)}</td><td>{row.rate??"Unavailable"}</td><td>{row.unknown_provenance?"Incomplete original evidence":"Saved original evidence"}</td></tr>)}
      </tbody></table></div>
      {!report.events.length&&<p>No recorded events in this period.</p>}
      <button type="button" disabled={busy||offset===0} onClick={()=>void load(Math.max(0,offset-25))}>Previous payment events</button>
      <button type="button" disabled={busy||offset+25>=report.event_count} onClick={()=>void load(offset+25)}>Older payment events</button>
    </>}
  </section>;
}
