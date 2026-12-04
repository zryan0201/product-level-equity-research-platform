import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, ArrowUpRight, Download, ExternalLink, RefreshCw, Search } from "lucide-react";
import { api } from "../api/client";
import type { ComparisonLibraryResponse, ComparisonRecord } from "../api/comparison-library";
import { humanize, safeSourceUrl } from "../lib/research";

const labels: Record<string, string> = {
  editorial_inference: "Source-backed analyst inference", ecosystem: "Ecosystem relationship",
  identity_candidate: "Identity-only candidate", legacy_human_review: "Historical human review",
  nlp_candidate: "NLP candidate", legacy_pipeline_claim: "Legacy pipeline claim",
  quarantined: "Quarantined", rejected_or_review: "Rejected / review flagged",
};
const levels: Record<string, string> = {company:"Company relationship", entity:"Product / entity match", lane:"Category / lane match", offering:"Offering / function match"};

function RecordDetail({record:r}:{record:ComparisonRecord}) {
  return <div className="comparison-record">
    <div className="research-section-heading"><strong>{labels[r.status] ?? humanize(r.status)}</strong><small>{r.id}</small></div>
    <p className="research-warning">{r.restriction}</p>
    <dl className="research-definitions"><dt>Recorded relationship tier</dt><dd>{humanize(r.tier)}</dd>
      <dt>Original review label</dt><dd>{labels[r.recorded_review] ?? humanize(r.recorded_review)}</dd>
      <dt>Stored explanation</dt><dd>{r.note}</dd>
      {r.difference && <><dt>Scope differences</dt><dd>{r.difference}</dd></>}
      <dt>Stored retrieval score</dt><dd>{r.score == null ? "Not supplied" : `${r.score.toFixed(4)} (not a probability)`}</dd>
      <dt>Stored confidence label</dt><dd>{r.confidence || "Not supplied"}</dd>
    </dl>
    {r.sources.length ? <div>{r.sources.map((s,i)=>{
      const href=safeSourceUrl(s.url);
      return <div className="comparison-source" key={`${s.url}:${i}`}>
        {href ? <a href={href} className="research-source" target="_blank" rel="noreferrer">{s.title}<ExternalLink size={13}/></a> : <span>{s.title}: source URL unavailable</span>}
        {(s.filed_at || s.retrieved_at) && <p className="research-muted">{s.filed_at ? `Filed: ${s.filed_at}` : `Retrieved: ${s.retrieved_at}`}</p>}
        {s.evidence_quote && <blockquote>{s.evidence_quote}</blockquote>}
      </div>;
    })}</div> : <p className="research-muted">No original source URL is attached to this relationship record. Evidence freshness is not recorded.</p>}
    <details><summary>Original record and provenance</summary><pre className="comparison-provenance">{JSON.stringify(r.provenance,null,2)}</pre></details>
  </div>;
}

export default function ComparisonLibrary({ticker, offering, expanded=true}:{ticker:string; offering?:{id:string; name:string}; expanded?:boolean}) {
  const [data,setData]=useState<ComparisonLibraryResponse | null>(null), [failed,setFailed]=useState(false), [attempt,setAttempt]=useState(0);
  const [query,setQuery]=useState(""), [level,setLevel]=useState("all"), [status,setStatus]=useState("all");
  const [anchor,setAnchor]=useState("all"), [scope,setScope]=useState("all"), [audit,setAudit]=useState(false), [page,setPage]=useState(0);
  useEffect(()=>{
    const controller=new AbortController(); setData(null); setFailed(false);
    api.comparisonLibrary(ticker,controller.signal).then(d=>{if(!controller.signal.aborted)setData(d);})
      .catch(()=>{if(!controller.signal.aborted)setFailed(true);});
    return ()=>controller.abort();
  },[ticker,attempt]);
  useEffect(()=>setPage(0),[query,level,status,anchor,scope,audit,offering?.id]);
  const groups=data?.groups ?? [];
  const anchors=useMemo(()=>[...new Set(groups.filter(g=>g.level!=="company").map(g=>g.anchor))].sort(),[data]);
  const filtered=groups.filter(g=> (audit || !g.audit_only) && (level==="all" || g.level===level)
    && (status==="all" || g.statuses.includes(status)) && (anchor==="all" || g.anchor===anchor)
    && (scope==="all" || (!!offering && g.offering_ids.includes(offering.id)))
    && `${g.peer_company} ${g.peer_ticker ?? ""} ${g.anchor} ${g.peer_product ?? ""} ${g.tiers.join(" ")}`.toLowerCase().includes(query.trim().toLowerCase()));
  const pages=Math.max(1,Math.ceil(filtered.length/15)), current=Math.min(page,pages-1);
  const shown=filtered.slice(current*15,current*15+15);
  const exportAll=()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download=`${ticker}-complete-comparison-library.json`;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  return <section className="research-band comparison-library" id="comparable-library" aria-label="Complete comparison library" data-library-ticker={ticker}>
    <div className="research-section-heading"><h3>Company & product comparable library</h3>
      {data && expanded && <button className="research-command" onClick={exportAll}><Download size={15}/> Export all records</button>}</div>
    {failed ? <div role="alert" className="research-warning">Comparison library unavailable. This does not mean no peers exist.
      <button className="research-icon" title="Retry comparison library" aria-label="Retry comparison library" onClick={()=>setAttempt(v=>v+1)}><RefreshCw size={16}/></button></div>
      : !data ? <p role="status">Loading comparison library...</p> : <>
        <div className="comparison-totals"><div><strong>{data.summary.legacy_company_records}</strong><span>Legacy company records</span></div>
          <div><strong>{data.summary.legacy_product_records}</strong><span>Legacy product records</span></div>
          <div><strong>{data.summary.all_records-data.summary.legacy_company_records-data.summary.legacy_product_records}</strong><span>New evidence-layer records</span></div>
          <div><strong>{data.summary.relationship_groups}</strong><span>Grouped relationships</span></div></div>
        {expanded && <p className="research-muted">Company-wide relationships, separate from the selected offering above. Historical review labels are retained, not revalidated. Retrieval scores are not substitution probabilities; no peer revenue is attributed to a product.</p>}
        {data.unavailable.length>0 && <p className="research-warning" role="status">Partial library: {data.unavailable.map(humanize).join(", ")} unavailable. Legacy records and serving restrictions remain intact.</p>}
        {expanded && <><div className="comparison-filters">
          <label className="research-filter"><Search size={16}/><input aria-label="Search comparable library" placeholder="Company, ticker or product" value={query} onChange={e=>setQuery(e.target.value)}/></label>
          <label className="research-select-label">Relationship scope<select aria-label="Comparable relationship scope" value={level} onChange={e=>setLevel(e.target.value)}><option value="all">All scopes</option>{Object.entries(levels).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label>
          <label className="research-select-label">Evidence status<select aria-label="Comparable evidence status" value={status} onChange={e=>{setStatus(e.target.value);if(["quarantined","rejected_or_review"].includes(e.target.value))setAudit(true);}}><option value="all">All evidence statuses</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v} ({data.summary.status_records[k] ?? 0} records)</option>)}</select></label>
          <label className="research-select-label">Anchor product<select aria-label="Comparable anchor product" value={anchor} onChange={e=>setAnchor(e.target.value)}><option value="all">All anchor products</option>{anchors.map(a=><option key={a} value={a}>{a}</option>)}</select></label>
          {offering && <label className="research-select-label">Catalog scope<select aria-label="Comparable catalog scope" value={scope} onChange={e=>setScope(e.target.value)}><option value="all">Entire company</option><option value="selected">{offering.name}: explicit IDs / exact aliases only</option></select></label>}
        </div>
        <label className="comparison-audit"><input type="checkbox" checked={audit} onChange={e=>{setAudit(e.target.checked);if(!e.target.checked && ["quarantined","rejected_or_review"].includes(status))setStatus("all");}}/> Include quarantined / rejected / review-flagged groups ({data.summary.audit_only_groups})</label>
        {data.policy.legacy_quarantined && <p className="research-warning">{ticker}'s legacy relationships are quarantined by the serving policy. They remain available for inspection; quarantine does not mean each relationship was individually disproven.</p>}
        <div className="research-section-heading comparison-result-count"><p role="status">{filtered.length} of {groups.length} groups · {filtered.reduce((n,g)=>n+g.record_count,0)} underlying records{!audit && data.summary.audit_only_groups ? ` · ${data.summary.audit_only_groups} audit-only groups hidden` : ""}</p>
          <button className="research-icon" title="Reset comparison filters" aria-label="Reset comparison filters" onClick={()=>{setQuery("");setLevel("all");setStatus("all");setAnchor("all");setScope("all");setAudit(false);setPage(0);}}><RefreshCw size={16}/></button></div>
        {shown.map(g=><details className="comparison-group" key={g.id} data-comparison-group={g.id}>
          <summary><span className="comparison-pair"><strong>{g.level==="company" ? `${ticker} → ${g.peer_ticker ?? g.peer_company}` : `${g.anchor} → ${g.peer_product || "Unspecified peer product"}`}</strong>
            <span>{g.peer_company}{g.peer_ticker && g.peer_company!==g.peer_ticker ? ` · ${g.peer_ticker}` : ""} · {levels[g.level] ?? humanize(g.level)}</span></span>
            <span className="comparison-badges">{g.statuses.map(s=><span key={s} className={g.audit_only ? "research-warning" : "research-muted"}>{labels[s] ?? humanize(s)}</span>)}<small>{g.record_count} record{g.record_count===1 ? "" : "s"}{g.mixed_judgments ? " · mixed judgments" : ""}</small></span>
          </summary>
          {g.peer_ticker && g.peer_in_universe ? <Link className="research-source" to={`/research/${encodeURIComponent(g.peer_ticker)}?view=compare`}>Research {g.peer_ticker}<ArrowUpRight size={14}/></Link> : <p className="research-muted">Peer research profile is not in this company universe.</p>}
          {g.mixed_judgments && <p className="research-warning">Different judgments are retained below. No winning tier or combined score has been inferred.</p>}
          {g.records.map(r=><RecordDetail key={r.id} record={r}/>)}
        </details>)}
        {!shown.length && <p className="research-empty">{groups.length ? "No relationships match these filters. Audit-only records may be excluded." : "No comparison records are stored for this company. This is a coverage gap, not evidence of no competitors."}</p>}
        <div className="comparison-pagination"><button className="research-icon" title="Previous comparison page" aria-label="Previous comparison page" disabled={current===0} onClick={()=>setPage(current-1)}><ArrowLeft size={17}/></button>
          <span>Page {current+1} of {pages}</span><button className="research-icon" title="Next comparison page" aria-label="Next comparison page" disabled={current>=pages-1} onClick={()=>setPage(current+1)}><ArrowRight size={17}/></button></div></>}
        {!expanded && <p className="research-muted">Historical and new evidence records retained. {data.summary.audit_only_groups} grouped relationships are audit-only, not accepted peers.</p>}
      </>}
  </section>;
}
