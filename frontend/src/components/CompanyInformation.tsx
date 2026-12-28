import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, FileText, Layers3, Search, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import type { CompanyInformationResponse, InformationFact } from "../api/company-information";
import "./company-information.css";

const periodKey = (r: InformationFact) => `${r.period_end}|${r.period_type}`;
const label = (s: string) => s.replace(/_/g, " ");
const dollars = (n: number) => new Intl.NumberFormat("en-US", { style:"currency", currency:"USD", notation:"compact", maximumFractionDigits:2 }).format(n);
const percent = (n: number | null) => n == null ? "Not comparable" : `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;

export default function CompanyInformation({ ticker }: { ticker: string }) {
  const [data, setData] = useState<CompanyInformationResponse | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setFailed(false); setData(null);
    api.companyInformation(ticker, controller.signal).then(setData).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [ticker, attempt]);
  if (failed) return <section className="company-information" role="status"><p>Extended company evidence is temporarily unavailable. Existing data is unchanged.</p><button className="information-icon" title="Retry company evidence" aria-label="Retry company evidence" onClick={() => retry(v => v+1)}><RefreshCw size={18}/></button></section>;
  if (!data) return <section className="company-information" role="status">Loading source-checked company evidence...</section>;
  if (data.status === "unavailable") return <section className="company-information">No extended evidence release is available for this company.</section>;
  return <InformationWorkspace key={ticker} data={data}/>;
}

function InformationWorkspace({ data }: { data: CompanyInformationResponse }) {
  const allFacts = [...data.revenue_observations, ...data.financial_highlights];
  const periods = [...new Set(allFacts.map(periodKey))].sort().reverse();
  const [period, setPeriod] = useState(periods[0] ?? "");
  const [axis, setAxis] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(data.offerings[0]?.id ?? "");
  const [evidence, setEvidence] = useState<InformationFact | null>(null);
  const facts = allFacts.filter(r => periodKey(r) === period);
  const companyFacts = facts.filter(r => r.dimension === "company");
  const scopes = facts.filter(r => r.dimension !== "company");
  const axes = [...new Set(scopes.map(r => r.xbrl_axis!))];
  const chosenAxis = axes.includes(axis) ? axis : axes[0];
  const reportedAxisRows = scopes.filter(r => r.xbrl_axis === chosenAxis);
  const partition = data.revenue_partitions.filter(r => `${r.period_end}|${r.period_type}` === period && r.axis === chosenAxis).sort((a,b) => b.child_scope_ids.length-a.child_scope_ids.length)[0];
  const axisRows = partition ? reportedAxisRows.filter(r => partition.child_scope_ids.includes(r.scope_id)) : reportedAxisRows;
  const overlappingRows = partition ? reportedAxisRows.filter(r => !partition.child_scope_ids.includes(r.scope_id)) : [];
  const total = companyFacts.find(r => r.name === "Total revenue");
  const sources = Object.fromEntries(data.sources.map(s => [s.id, s]));
  const visible = data.offerings.filter(o => o.name.toLowerCase().includes(query.toLowerCase()));
  const offering = visible.find(o => o.id === selected) ?? visible[0];
  const comparisons = data.comparable_candidates.filter(c => c.anchor_offering_id === offering?.id);
  const relationships = data.offering_relationships.filter(c => c.from === offering?.id || c.to === offering?.id);
  const source = offering && sources[offering.source_id];
  return <section className="company-information" aria-label="Source-checked company information">
    <div className="information-toolbar"><h2><FileText size={20}/> Company evidence</h2><Link to="/company-information">All-company coverage <ExternalLink size={14}/></Link></div>
    <p className="information-muted">Machine-checked source evidence · Partial catalog · Snapshot {data.as_of}</p>
    <p className="information-muted">Latest cached filing: {data.latest_cached_filing_date ?? "Unavailable"}{data.days_since_latest_cached_filing != null ? ` (${data.days_since_latest_cached_filing} days before snapshot)` : ""}. No live freshness claim.</p>
    <div className="information-toolbar"><h3>Financial facts and reporting scopes</h3>{periods.length > 0 && <label>Period <select aria-label="Company evidence period" value={period} onChange={e => { setPeriod(e.target.value); setAxis(""); setEvidence(null); }}>{periods.map(p => <option key={p} value={p}>{p.replace("|", " · ")}</option>)}</select></label>}</div>
    {companyFacts.length ? <div className="information-financials">{companyFacts.map(r => <div key={r.scope_id} className="information-metric"><span>{r.name}</span><strong title={`USD ${r.revenue_amount.toLocaleString("en-US")}`}>{dollars(r.revenue_amount)}</strong><small>YoY {percent(r.yoy_percent)}</small><small>QoQ {percent(r.qoq_percent)}</small><button className="information-icon" title={`Source for ${r.name}`} aria-label={`Source for ${r.name}`} onClick={() => setEvidence(r)}><FileText size={16}/></button></div>)}</div> : <p className="information-empty">No eligible company-level USD fact for this period.</p>}
    {axes.length > 0 && <>
      <div className="information-toolbar"><label>Reporting dimension <select value={chosenAxis} aria-label="Reporting dimension" onChange={e => {setAxis(e.target.value); setEvidence(null);}}>{axes.map(a => <option key={a} value={a}>{label(scopes.find(r => r.xbrl_axis === a)!.dimension)} · {a.split(":").pop()?.replace(/Axis$/, "")}</option>)}</select></label><span className="information-muted">{partition ? "Complete partition reconciled to company revenue" : "Partial reporting context; not a complete split"}</span></div>
      <div className="information-table-wrap"><table><thead><tr><th>Reported scope</th><th>USD revenue</th><th>Share</th><th>YoY</th><th>Evidence</th></tr></thead><tbody>{axisRows.map(r => <tr key={r.scope_id}><td>{r.name}</td><td title={`USD ${r.revenue_amount.toLocaleString("en-US")}`}>{dollars(r.revenue_amount)}</td><td>{partition?.child_scope_ids.includes(r.scope_id) && total && total.revenue_amount > 0 && total.source_id === partition.source_id ? `${(r.revenue_amount / total.revenue_amount * 100).toFixed(1)}%` : "No common basis"}</td><td>{percent(r.yoy_percent)}</td><td><button className="information-icon" aria-label={`Source for ${r.name}`} title={`Source for ${r.name}`} onClick={() => setEvidence(r)}><FileText size={16}/></button></td></tr>)}</tbody></table></div>
      {overlappingRows.length > 0 && <details><summary>Other overlapping scopes ({overlappingRows.length})</summary><p className="information-caution">These are not additional components of the reconciled split above.</p>{overlappingRows.map(r => <div className="information-toolbar" key={r.scope_id}><span>{r.name} · {dollars(r.revenue_amount)}</span><button className="information-icon" title={`Source for ${r.name}`} aria-label={`Source for ${r.name}`} onClick={() => setEvidence(r)}><FileText size={16}/></button></div>)}</details>}
    </>}
    <p className="information-caution">Reporting dimensions may overlap. Segment, customer and geographic revenue are not individual product revenue. No cross-dimension nesting or automatic product allocation.</p>
    {evidence && <div className="information-evidence" role="region" aria-label="Selected financial evidence"><div className="information-toolbar"><strong>{evidence.name}</strong><a href={evidence.source_url} target="_blank" rel="noreferrer">Official filing <ExternalLink size={14}/></a></div><p>{evidence.period_start} to {evidence.period_end} · Filed {evidence.source_filed_date} · USD {evidence.revenue_amount.toLocaleString("en-US")}</p><blockquote>{evidence.source_quote}</blockquote><p className="information-muted">XBRL concept: {evidence.xbrl_concept}{evidence.xbrl_axis && ` · Axis: ${evidence.xbrl_axis} · Member: ${evidence.xbrl_member}`}</p></div>}
    <div className="information-toolbar information-section"><h3><Layers3 size={18}/> Named products and services</h3><span className="information-muted">{data.offerings.length} source-checked names</span></div>
    {data.offerings.length > 0 ? <>
      <div className="information-search"><Search size={17}/><input aria-label="Filter named offerings" placeholder="Filter offering names" value={query} onChange={e => setQuery(e.target.value)}/></div>
      <div className="information-offerings"><nav aria-label="Named offering selection">{visible.map(o => <button key={o.id} className={offering?.id === o.id ? "selected" : ""} onClick={() => setSelected(o.id)} aria-pressed={offering?.id === o.id}>{o.name}</button>)}{!visible.length && <p>No matching names.</p>}</nav>{offering && <article><h4>{offering.name}</h4>
        {!data.selected_editorial_profile_available && <Link className="research-jump" to={`/research/${encodeURIComponent(data.ticker)}?offering=${encodeURIComponent(offering.id)}`}>Research {offering.name}<span aria-hidden="true">&nbsp;→</span></Link>}
        <p className="information-muted">{label(offering.kind)} · {offering.evidence_status === "prior_guarded_identity_source_replayed" ? "Prior guarded identity; source quote replayed" : "First-party filing context matched"}</p><blockquote>{offering.description}</blockquote><p className="information-muted">Verbatim source context, not an independently reviewed product specification. Availability: {label(offering.current_availability)}.</p>{source && <a href={source.url} target="_blank" rel="noreferrer">{source.title} <ExternalLink size={14}/></a>}<p className="information-muted">{offering.revenue_scope_ids.length ? `${offering.revenue_scope_ids.length} existing validated revenue reference(s) retained in the named-revenue dataset.` : "Standalone offering revenue has not been verified in this layer."}</p>
        {(offering.reported_revenue_references ?? []).map(scope => <details key={scope.scope_id}><summary>{scope.name} · Reported {label(scope.granularity)} revenue</summary><p className="information-caution">{scope.scope_note || "Reporting-scope revenue, not an allocation to individual models."}</p><div className="information-table-wrap"><table><thead><tr><th>Period</th><th>Revenue</th><th>Basis</th><th>Source</th></tr></thead><tbody>{[...scope.observations].sort((a,b)=>b.period_end.localeCompare(a.period_end)).map(r=><tr key={r.observation_id}><td>{r.period_end} · {r.period_type}</td><td>{r.currency} {r.lower_bound != null ? `>${r.lower_bound.toLocaleString("en-US")}` : r.revenue_amount != null ? `${r.value_qualifier === "reported_rounded" ? "~" : ""}${r.revenue_amount.toLocaleString("en-US")}` : "Not disclosed"}</td><td>{label(r.value_qualifier)}</td><td><a href={r.source_url} target="_blank" rel="noreferrer" aria-label={`${scope.name} revenue source ${r.period_end}`} title="Official revenue source"><ExternalLink size={15}/></a></td></tr>)}</tbody></table></div><p className="information-muted">Historical source periods are shown explicitly; missing periods are not filled and no product forecast is inferred.</p></details>)}
        {relationships.length > 0 && <details><summary>Inclusion relationships: source-rule candidates ({relationships.length})</summary>{relationships.map((r, i) => <blockquote key={i}>{r.source_quote}</blockquote>)}</details>}
        {comparisons.length > 0 && <details><summary>Comparable candidates ({comparisons.length})</summary><p className="information-caution">Both product names have source evidence. Similar functionality and substitutability are not validated by this check.</p>{comparisons.map(c => <div className="information-peer" key={`${c.peer_ticker}:${c.peer_name}`}><Link to={`/company/${c.peer_ticker}`}>{c.peer_ticker} · {c.peer_name}</Link><a href={c.peer_source_url} target="_blank" rel="noreferrer" aria-label={`Evidence for ${c.peer_name}`} title="Peer product source"><ExternalLink size={15}/></a></div>)}</details>}
      </article>}</div>
    </> : <p className="information-empty">No named offering passed this evidence check. Existing company data remains available; generic categories were not promoted into product names.</p>}
    {data.business_evidence.length > 0 && <div className="information-section"><h3>Business and revenue-recognition context</h3>{data.business_evidence.map(b => <details key={b.topic}><summary>{b.topic} · {b.source_filed_date}</summary><blockquote>{b.text}</blockquote><a href={sources[b.source_id]?.url} target="_blank" rel="noreferrer">Company filing <ExternalLink size={14}/></a><p className="information-muted">Company-level policy context, not a verified contract model for every offering.</p></details>)}</div>}
    <details className="information-section"><summary>Coverage boundaries and gaps · {data.issue_count} extraction flags</summary><ul>{data.gaps.map(g => <li key={g}>{g}</li>)}</ul></details>
  </section>;
}
