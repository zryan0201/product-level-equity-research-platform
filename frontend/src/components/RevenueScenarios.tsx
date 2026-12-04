import { useEffect, useState } from "react";
import { Download, ExternalLink, Pencil, RefreshCw, Save, Trash2 } from "lucide-react";
import { humanize, money, observedValue, safeSourceUrl, type ResearchOffering, type RevenueAnchor } from "../lib/research";
import { calculateProjection, comparisonKey, futureBaselineReason, futurePeriods, matchingBaseline,
  parseScenarioBook, savedProjection, scenarioExport, scenarioStorageKey, todayUTC, updateScenarioBook,
  type SavedScenario } from "../lib/scenarios";
import "./revenue-scenarios.css";

function download(value:unknown,name:string) {
  const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const signed=(n:number)=>`${n>=0?"+":""}${n.toFixed(2)}%`;

export default function RevenueScenarios({ticker,offering,anchors}:{ticker:string; offering?:ResearchOffering; anchors:RevenueAnchor[]}) {
  const [selected,setSelected]=useState(""), [targetEnd,setTargetEnd]=useState("");
  const [activity,setActivity]=useState(0), [price,setPrice]=useState(0), [ack,setAck]=useState(false);
  const [name,setName]=useState("My base case"), [note,setNote]=useState("");
  const [editing,setEditing]=useState<SavedScenario | null>(null);
  const [saved,setSaved]=useState<SavedScenario[]>([]), [chosen,setChosen]=useState<string[]>([]);
  const [storageError,setStorageError]=useState(""), [notice,setNotice]=useState("");
  const [dimension,setDimension]=useState("all"), [period,setPeriod]=useState("all");
  const [asOf,setAsOf]=useState(todayUTC);
  useEffect(()=>{
    const refresh=()=>{
      setAsOf(todayUTC());
      try{setSaved(parseScenarioBook(localStorage.getItem(scenarioStorageKey(ticker)),ticker));setStorageError("");}
      catch{setStorageError("Browser storage is unavailable or contains invalid saved data. Nothing has been overwritten; current results can still be exported.");}
    };
    refresh();
    const onStorage=(e:StorageEvent)=>{if(e.key===scenarioStorageKey(ticker) || e.key===null)refresh();};
    window.addEventListener("storage",onStorage);window.addEventListener("focus",refresh);
    return ()=>{window.removeEventListener("storage",onStorage);window.removeEventListener("focus",refresh);};
  },[ticker]);
  const anchor=anchors.find(a=>a.id===selected), targets=futurePeriods(anchor,asOf);
  const target=targets.find(p=>p.end===targetEnd) ?? null;
  const reason=futureBaselineReason(anchor,asOf);
  const result=calculateProjection(anchor,target,activity,price,ack,asOf);
  const dimensions=[...new Set(anchors.map(a=>a.granularity))].sort();
  const periods=[...new Set(anchors.map(a=>`${a.observation.period_end}|${a.observation.period_type}`))].sort().reverse();
  const shown=anchors.filter(a=>(dimension==="all" || a.granularity===dimension) && (period==="all" || `${a.observation.period_end}|${a.observation.period_type}`===period));
  const clearForm=()=>{setActivity(0);setPrice(0);setAck(false);setName("My base case");setNote("");setEditing(null);setNotice("");};
  const selectBaseline=(id:string)=>{setSelected(id);setTargetEnd("");clearForm();};
  function draft():SavedScenario | null {
    if(!anchor || !target || !result || !name.trim())return null;
    const now=new Date().toISOString();
    return {id:editing?.id ?? crypto.randomUUID(),ticker,name:name.trim(),note:note.trim(),createdAt:editing?.createdAt ?? now,updatedAt:now,
      anchor,offering:offering ? {id:offering.id,name:offering.name} : null,target,activity,price};
  }
  function save() {
    const row=draft();if(!row)return;
    try {
      const next=updateScenarioBook(localStorage,ticker,{save:row});setSaved(next);setEditing(row);setStorageError("");
      const compatible=next.filter(s=>chosen.includes(s.id) && comparisonKey(s)===comparisonKey(row) && s.id!==row.id);
      setChosen([...compatible.slice(0,2).map(s=>s.id),row.id]);setNotice(`Saved "${row.name}" in this browser.`);
    } catch(e){setStorageError(`Save failed: ${e instanceof Error ? e.message : "Browser storage unavailable"}. No cloud copy was created.`);}
  }
  function edit(s:SavedScenario) {
    if(!matchingBaseline(s,anchors))return;
    setSelected(s.anchor.id);setTargetEnd(s.target.end);setDimension("all");setPeriod("all");
    setActivity(s.activity);setPrice(s.price);setName(s.name);setNote(s.note);setEditing(s);setAck(false);setNotice("");
    document.getElementById("scenario-builder")?.scrollIntoView({behavior:"smooth",block:"start"});
  }
  function remove(s:SavedScenario) {
    if(!window.confirm(`Delete "${s.name}" from this browser?`))return;
    try{setSaved(updateScenarioBook(localStorage,ticker,{remove:s.id}));setChosen(v=>v.filter(id=>id!==s.id));if(editing?.id===s.id)clearForm();setNotice("Scenario deleted.");setStorageError("");}
    catch{setStorageError("Delete failed. Saved scenarios have not been confirmed as removed.");}
  }
  const compare=saved.filter(s=>chosen.includes(s.id) && savedProjection(s,anchors));
  const compatible=compare.length>0 && compare.every(s=>comparisonKey(s)===comparisonKey(compare[0]));
  const source=anchor ? safeSourceUrl(anchor.observation.source_url) : undefined;
  const rounded=anchor && /round|approx/.test(anchor.observation.value_qualifier);
  return <div className="research-band revenue-scenarios" id="scenario-builder">
    <div className="research-section-heading"><h3>Your revenue scenario</h3><span className="research-status">Your assumptions · No fitted model</span></div>
    <div className="scenario-form-grid">
      <label className="scenario-field">Reported revenue baseline<select aria-label="Sensitivity baseline" value={selected} onChange={e=>selectBaseline(e.target.value)}><option value="">Select a disclosed scope and period</option>{shown.map(a=><option key={a.id} value={a.id}>{a.name} · {a.observation.period_start} to {a.observation.period_end} · {a.observation.period_type} · {observedValue(a.observation)} · {a.relation==="named_reference" ? "named reference" : "broader context"}</option>)}</select></label>
      <label className="scenario-field">Future scenario window<select aria-label="Future scenario window" value={target?.end ?? ""} disabled={!targets.length} onChange={e=>{setTargetEnd(e.target.value);setAck(false);setNotice("");}}><option value="">Select a future window</option>{targets.map(p=><option value={p.end} key={p.end}>{p.start} to {p.end} · assumed {anchor?.observation.period_type==="Q" ? "quarter" : "year"}</option>)}</select></label>
    </div>
    <details className="scenario-baseline-filters"><summary>Baseline filters</summary><div className="research-controls"><label className="research-select-label">Dimension<select aria-label="Sensitivity reporting dimension" value={dimension} onChange={e=>{setDimension(e.target.value);selectBaseline("");}}><option value="all">All dimensions</option>{dimensions.map(d=><option key={d} value={d}>{humanize(d)}</option>)}</select></label><label className="research-select-label">Period<select aria-label="Sensitivity period" value={period} onChange={e=>{setPeriod(e.target.value);selectBaseline("");}}><option value="all">All periods</option>{periods.map(p=><option key={p} value={p}>{p.replace("|"," · ")}</option>)}</select></label></div></details>
    {!anchor ? <p className="research-empty">{anchors.length ? "No baseline selected. No revenue or assumptions have been assigned." : "No disclosed revenue baseline available. No amount has been imputed."}</p> : <>
      <div className="scenario-baseline-strip"><div><small>Disclosed baseline · {anchor.name}</small><strong>{observedValue(anchor.observation)}</strong><small>{anchor.observation.period_start} to {anchor.observation.period_end} · {anchor.observation.currency}</small></div>
        <div><small>Revenue boundary</small><strong>{humanize(anchor.granularity)}</strong><small>{humanize(anchor.observation.geography)} · {humanize(anchor.observation.customer_scope)}</small></div></div>
      <p className="research-warning">{anchor.relation==="reporting_context" ? `Broader reporting context, not ${offering?.name ?? "individual product"} revenue.` : "Named disclosure at its original scope, not individual component revenue."} No product allocation or competitor-driven revenue transfer.</p>
      <details className="scenario-source"><summary>Baseline evidence & assumptions</summary><p>{anchor.note}</p><p>{anchor.observation.source_quote}</p>{source && <a className="research-source" href={source} target="_blank" rel="noreferrer">Original disclosure<ExternalLink size={13}/></a>}<p className="research-muted">Filed: {anchor.observation.source_filed_date ?? "Not recorded"}. Projected window dates are assumed, not a company-confirmed fiscal calendar. Percent changes are cumulative versus this baseline, not annual growth rates. No scaling for different day counts or elapsed periods.</p><p className="research-muted">Assumes unchanged product mix, exchange rates and revenue-recognition timing. No confidence interval or probability is assigned.</p></details>
      {Number.isFinite(Date.parse(anchor.observation.period_end)) && Date.parse(asOf)-Date.parse(anchor.observation.period_end)>550*86400000 && <p className="research-warning">This baseline is over 18 months old. It is not a current revenue run rate.</p>}
      {reason ? <p className="research-warning" role="status">Scenario unavailable: {reason}</p> : <>
        {target && <p className="research-muted">Target: {target.start} to {target.end}{target.start<=asOf ? " · in-progress period; includes elapsed time" : ""}. Assumptions apply to this entire window.</p>}
        <div className="research-assumptions"><label>Business activity / volume<strong>{signed(activity)}</strong><input aria-label="Activity change percent" type="range" min={-50} max={50} step={1} value={activity} onChange={e=>{setActivity(Number(e.target.value));setNotice("");}}/><small>Total change versus the selected baseline</small></label>
          <label>Realized price / revenue per activity<strong>{signed(price)}</strong><input aria-label="Realized price change percent" type="range" min={-30} max={30} step={1} value={price} onChange={e=>{setPrice(Number(e.target.value));setNotice("");}}/><small>User assumption, not a verified product price</small></label></div>
        <label className="research-ack"><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/> I assume this revenue scope can be represented as activity × realized yield, with unchanged mix, currency and recognition timing; the future dates are assumed.</label>
        <div className="scenario-draft-fields"><label className="scenario-field">Scenario name<input aria-label="Scenario name" value={name} maxLength={60} onChange={e=>{setName(e.target.value);setNotice("");}}/></label>
          <label className="scenario-field">My reasoning (optional)<textarea aria-label="Scenario reasoning" value={note} maxLength={600} rows={2} onChange={e=>{setNote(e.target.value);setNotice("");}}/></label></div>
        {result ? <div className="research-scenario-result"><span>My conditional revenue · {anchor.name}</span><strong>{rounded ? "~ " : ""}{money(result.result,anchor.observation.currency)}</strong><p>{target!.start} to {target!.end} · {signed(result.changePercent)} versus the disclosed baseline</p><code>R × (1 + {activity}/100) × (1 + {price}/100)</code><p className="research-muted">User-assumption scenario, not a fitted forecast or a probability-weighted estimate.</p></div> : <p className="research-muted">A valid future window and acknowledged assumptions are required for a result.</p>}
        <div className="research-actions scenario-actions"><button className="research-command" onClick={save} disabled={!result || !name.trim()}><Save size={16}/>{editing ? "Update scenario" : "Save scenario"}</button>
          <button className="research-command" disabled={!result || !name.trim()} onClick={()=>{const s=draft();if(s)download(scenarioExport(ticker,[s],anchors),`${ticker}-revenue-scenario.json`);}}><Download size={16}/> Export scenario</button>
          <button className="research-icon" title="New scenario / reset assumptions" aria-label="Reset assumptions" onClick={clearForm}><RefreshCw size={16}/></button></div>
      </>}
    </>}
    {notice && <p className="research-muted" role="status">{notice}</p>}
    {storageError && <p className="research-warning" role="alert">{storageError}</p>}
    <section className="scenario-saved" aria-label="Saved revenue scenarios"><div className="research-section-heading"><h3>My saved scenarios <small>{saved.length}/12</small></h3><button className="research-command" disabled={!saved.length} onClick={()=>download(scenarioExport(ticker,saved,anchors),`${ticker}-saved-scenarios.json`)}><Download size={16}/> Export saved</button></div>
      <p className="research-muted">Stored only in this browser, not in your account or the cloud. Comparison requires the same baseline, currency and target window.</p>
      {!saved.length && <p className="research-muted">No saved scenarios for {ticker}.</p>}
      {saved.map(s=>{
        const calculated=savedProjection(s,anchors), selected=chosen.includes(s.id);
        const canCompare=!!calculated && (selected || compare.length<3 && (!compare.length || comparisonKey(compare[0])===comparisonKey(s)));
        const canEdit=!!matchingBaseline(s,anchors) && futurePeriods(s.anchor,asOf).some(p=>p.end===s.target.end && p.start===s.target.start);
        return <div className="scenario-saved-row" key={s.id} data-saved-scenario={s.id}>
          <label className="scenario-compare-check" title={canCompare ? "Compare this scenario" : "Choose up to three scenarios with the same baseline and target"}><input type="checkbox" aria-label={`Compare ${s.name}`} checked={selected} disabled={!canCompare && !selected} onChange={e=>setChosen(v=>e.target.checked ? [...v,s.id] : v.filter(id=>id!==s.id))}/></label>
          <div className="scenario-saved-name"><strong>{s.name}</strong><small>{s.anchor.name} · {s.target.start} to {s.target.end}{s.target.end<=asOf ? " · past scenario" : ""}</small>{s.note && <p>{s.note}</p>}
            {!calculated && <p className="research-warning">Baseline evidence changed or is unavailable. Excluded from comparison; saved evidence remains exportable.</p>}</div>
          <div className="scenario-saved-amount">{calculated ? `${/round|approx/.test(s.anchor.observation.value_qualifier) ? "~ " : ""}${money(calculated.result,s.anchor.observation.currency)}` : "Unavailable"}<small>{calculated ? signed(calculated.changePercent) : ""}</small></div>
          <div className="scenario-row-actions"><button className="research-icon" disabled={!canEdit} aria-label={`Edit ${s.name}`} title="Edit scenario" onClick={()=>edit(s)}><Pencil size={15}/></button><button className="research-icon" aria-label={`Delete ${s.name}`} title="Delete saved scenario" onClick={()=>remove(s)}><Trash2 size={15}/></button></div>
        </div>;
      })}
    </section>
    {compatible && <section className="scenario-comparison" aria-label="Scenario comparison"><div className="research-section-heading"><h3>Compare my views</h3><button className="research-icon" title="Clear comparison" aria-label="Clear scenario comparison" onClick={()=>setChosen([])}><RefreshCw size={16}/></button></div>
      <p className="research-muted">{compare[0].anchor.name} · {compare[0].target.start} to {compare[0].target.end} · baseline {observedValue(compare[0].anchor.observation)}. These are user views, not likelihood-ranked outcomes.</p>
      <div className="scenario-comparison-scroll" role="region" aria-label="Saved scenario comparison table" tabIndex={0}><table style={{minWidth:`${(compare.length+1)*145}px`}}><thead><tr><th>Assumption / result</th>{compare.map(s=><th key={s.id}>{s.name}</th>)}</tr></thead><tbody>
        <tr><th>Revenue scenario</th>{compare.map(s=><td key={s.id}>{/round|approx/.test(s.anchor.observation.value_qualifier) ? "~ " : ""}{money(savedProjection(s,anchors)!.result,s.anchor.observation.currency)}</td>)}</tr>
        <tr><th>Change vs. baseline</th>{compare.map(s=><td key={s.id}>{signed(savedProjection(s,anchors)!.changePercent)}</td>)}</tr>
        <tr><th>Business activity / volume</th>{compare.map(s=><td key={s.id}>{signed(s.activity)}</td>)}</tr>
        <tr><th>Realized price / yield</th>{compare.map(s=><td key={s.id}>{signed(s.price)}</td>)}</tr>
        <tr><th>My reasoning</th>{compare.map(s=><td key={s.id}>{s.note || "Not recorded"}</td>)}</tr>
      </tbody></table></div>
    </section>}
  </div>;
}
