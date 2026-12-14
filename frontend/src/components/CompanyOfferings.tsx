import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { ExternalLink, Layers3, Link2, FileCheck2, ChevronRight, X } from "lucide-react";
import type { OfferingProfile, OfferingRevenue } from "../api/types";
import "./company-offerings.css";
import RevenueHierarchy from "./RevenueHierarchy";

const money = (n: number | null) => n == null ? "Not verified" : "$" + (n / 1e6).toLocaleString("en-US", {maximumFractionDigits: 3}) + "M";
const percent = (n: number | null, unit = "%") => n == null ? "Unavailable" : n.toFixed(2) + unit;
const human = (s: string) => s.replace(/_/g, " ");

export default function CompanyOfferings({data, reportingPeriod, onPeriodChange}: {data: OfferingProfile; reportingPeriod?: string; onPeriodChange?: (p: string) => void}) {
  const [selected, setSelected] = useState(data.offerings[0].id);
  const availableDimensions = [...new Set(data.revenue_observations.map(r => r.dimension))].filter(d => d !== "company" && d !== "geography_rollup");
  const dimensionLabels: Record<string,string> = {customer_segment:"Customer type",geography:"Geography",customer_geography:"U.S. customer mix",segment:"Business segments",product_service_category:"Product / service categories",service_type:"Service type"};
  const tabs = [...(data.revenue_trees?.length ? [["hierarchy",data.revenue_tree_label ?? "U.S. / international"]] : []), ...availableDimensions.map(d => [d,dimensionLabels[d] ?? human(d)])];
  const [dimension, setDimension] = useState(tabs[0]?.[0] ?? "company");
  const periods = [...new Set(data.revenue_observations.map(r => `${r.period_end}|${r.period_type}`))].sort((a,b) => b.slice(0,10).localeCompare(a.slice(0,10)) || a.localeCompare(b));
  const [localPeriod, setPeriod] = useState(periods[0]);
  const period = reportingPeriod || localPeriod;
  const [detailTab, setDetailTab] = useState("profile");
  const [customerContext, setCustomerContext] = useState<OfferingRevenue | null>(null);
  const [evidence, setEvidence] = useState<OfferingRevenue | null>(null);
  useEffect(() => { setEvidence(null); }, [period]);
  const offering = data.offerings.find(o => o.id === selected) ?? data.offerings[0];
  const sources = Object.fromEntries(data.sources.map(s => [s.id, s]));
  const names = Object.fromEntries(data.offerings.map(o => [o.id, o.name]));
  const rows = data.revenue_observations.filter(r => `${r.period_end}|${r.period_type}` === period &&
    (dimension === "geography_rollup" ? r.dimension === "geography_rollup" || r.name === "United States" : r.dimension === dimension));
  const total = data.revenue_observations.find(r => `${r.period_end}|${r.period_type}` === period && r.dimension === "company");
  const tree = data.revenue_trees?.find(t => `${t.period_end}|${t.period_type}` === period);
  const peers = data.comparables.filter(c => c.anchor_id === offering.id);
  const matches = (o: typeof offering, r: OfferingRevenue) => o.revenue_context_scope_ids?.includes(r.scope_id) || (r.dimension === "customer_segment" && o.customer_scopes.includes(r.name));
  const visibleOfferings = data.offerings.filter(o => !customerContext || matches(o,customerContext));
  const drill = (r: OfferingRevenue) => {
    setCustomerContext(r); setSelected(data.offerings.find(o => matches(o,r))?.id ?? offering.id); setDetailTab("profile");
    document.getElementById(`offering-platforms-${data.ticker}`)?.scrollIntoView({behavior:"smooth",block:"start"});
  };
  const citation = (id: string, label?: string) => <a className="offering-source" href={sources[id]?.url} target="_blank" rel="noreferrer" title={sources[id]?.title}>
    {label ?? "Source"}<ExternalLink size={13}/></a>;
  return <section className="offering-workspace" aria-label="Verified business and offering profile">
    <header className="offering-heading"><div><div className="revenue-eyebrow">BUSINESS &amp; OFFERING PROFILE</div><h2>How {data.ticker} earns revenue</h2></div>
      <span className="offering-muted">Reviewed {data.reviewed_at}</span></header>
    <div className="offering-financial">
      <div className="offering-toolbar"><h3>Reported revenue dimensions</h3><label>Period <select aria-label="Offering revenue period" value={period} onChange={e => {setPeriod(e.target.value);onPeriodChange?.(e.target.value);setEvidence(null);}}>
        {!periods.includes(period) && <option value={period}>{period.split("|")[1] === "FY" ? "Annual" : "Quarter"} ended {period.split("|")[0]} · Breakdown unavailable</option>}
        {periods.map(p => <option key={p} value={p}>{p.split("|")[1] === "FY" ? "Annual" : "Quarter"} ended {p.split("|")[0]}</option>)}</select></label></div>
      <div className="offering-tabs" role="tablist" aria-label="Revenue dimension">
        {tabs.map(([key,label]) =>
          <button key={key} role="tab" aria-selected={dimension === key} onClick={() => {setDimension(key);setEvidence(null);}}>{label}</button>)}
      </div>
      <p className="offering-period">Company total: <strong>{money(total?.revenue_amount ?? null)}</strong> · USD · Period ended {period.split("|")[0]}</p>
      {!periods.includes(period) && <p className="offering-warning">This profile has no verified breakdown for the selected period. Other periods are not substituted.</p>}
      {dimension.includes("geography") && <p className="offering-muted">{data.geography_definition}</p>}
      {dimension === "customer_geography" && <p className="offering-warning">Rounded U.S. amounts only. Not a complete company partition; international customer splits are not inferred.</p>}
      {dimension === "hierarchy" && tree ? <RevenueHierarchy key={period} root={tree.root} rows={data.revenue_observations.filter(r => `${r.period_end}|${r.period_type}` === period)} onEvidence={setEvidence} onOfferings={drill} hasOfferings={r => data.offerings.some(o => matches(o,r))}/> :
      <div className="offering-table-scroll"><table className="offering-table"><thead><tr><th>Revenue scope</th><th>Revenue</th><th>Company share</th><th>YoY</th><th>QoQ</th><th title="Change in this scope divided by prior-year company total, multiplied by 100">Growth contribution (pp)</th><th>Evidence</th></tr></thead><tbody>
        {rows.map(r => <tr key={r.scope_id}><td>{data.offerings.some(o => matches(o,r)) ? <button className="offering-drill" aria-label={`Show offerings associated with ${r.name}`} onClick={() => drill(r)}>{r.name}<ChevronRight size={15}/></button> : r.name}<small>{r.method === "sum_disclosed_geographies" ? "Calculated subtotal" : r.value_qualifier === "reported_rounded" ? "Rounded disclosure" : "Direct filing fact"}</small></td>
          <td>{r.value_qualifier === "reported_rounded" ? "~ " : ""}{money(r.revenue_amount)}</td><td>{percent(r.share_of_company_percent)}</td><td>{percent(r.yoy_percent)}</td><td>{r.period_type === "FY" ? "Not applicable" : percent(r.qoq_percent)}</td><td>{percent(r.yoy_growth_contribution_pp, " pp")}</td>
          <td><button className="offering-icon" aria-label={`Inspect ${r.name} revenue evidence`} title="Inspect revenue evidence" onClick={() => setEvidence(r)}><FileCheck2 size={18}/></button></td></tr>)}
      </tbody></table></div>}
      {!rows.length && !(dimension === "hierarchy" && tree) && <p className="offering-muted">This dimension is not verified for the selected period.</p>}
      <p className="offering-warning">Reporting scopes may overlap. Do not add across dimensions or assign broad revenue to named offerings. Missing quarters are not filled.</p>
      {evidence && <aside className="offering-evidence"><strong>{evidence.name} · {evidence.period_start} to {evidence.period_end}</strong>
        <p>{human(evidence.method)} · Filed {evidence.source_filed_date}</p>
        {evidence.xbrl_member && <p className="offering-code">XBRL member: {evidence.xbrl_member}</p>}
        {evidence.calculation_note && <p>{evidence.calculation_note}</p>}
        <p>Source fingerprint: <span className="offering-code">{evidence.source_sha256.slice(0,16)}</span></p>{citation(evidence.source_id,"Official filing")}</aside>}
    </div>

    {!!data.financial_highlights?.length && <div className="offering-financial"><h3>Company financial facts</h3><p className="offering-muted">{period.split("|")[1] === "FY" ? "Annual" : "Quarter"} ended {period.split("|")[0]} · USD · Not product-level amounts</p>
      <dl className="offering-financial-facts">{data.financial_highlights.filter(r => `${r.period_end}|${r.period_type}` === period).map(r => <div key={r.metric}><dt>{r.name}</dt><dd>{money(r.amount)} {citation(r.source_id)}</dd></div>)}</dl>
      {!data.financial_highlights.some(r => `${r.period_end}|${r.period_type}` === period) && <p className="offering-muted">No matched-period company metrics in this profile.</p>}
    </div>}

    <div id={`offering-platforms-${data.ticker}`} className="offering-toolbar offering-platform-title"><h3><Layers3 size={18}/> Products, platforms and services</h3><span className="offering-muted">{data.offerings.length} reviewed offerings · {data.offerings.reduce((n,o) => n+o.components.length,0)} components and capabilities</span></div>
    <p className="offering-muted">{data.catalog_scope ?? "Selected source-backed offerings; not an exhaustive company catalog."}</p>
    {customerContext && <div className="offering-context"><span>Reporting context: {customerContext.name} · Not an exclusive assignment or revenue allocation</span><button className="offering-icon" aria-label="Show all offerings" title="Show all offerings" onClick={() => setCustomerContext(null)}><X size={16}/></button></div>}
    <div className="offering-platform-tabs" role="tablist" aria-label={`${data.ticker} offerings`}>
      {visibleOfferings.map(o => <button key={o.id} role="tab" aria-selected={o.id === offering.id} onClick={() => setSelected(o.id)}>{o.name}</button>)}
    </div>
    <article className="offering-detail">
      <div className="offering-heading"><h3>{offering.name}</h3><span className="offering-label">{human(offering.offering_type)}</span>
        <Link className="research-jump" to={`/research/${encodeURIComponent(data.ticker)}?offering=${encodeURIComponent(offering.id)}`}>Research {offering.name}<span aria-hidden="true">&nbsp;→</span></Link></div>
      <p className="offering-description">{offering.description} {citation(offering.source_id)}</p>
      <div className="offering-tabs" role="tablist" aria-label="Offering detail">
        {[["profile","Business profile"],["components","Components"],["relations","Relationships & comparables"],["revenue","Revenue evidence"]].map(([key,label]) =>
          <button key={key} role="tab" aria-selected={detailTab === key} onClick={() => setDetailTab(key)}>{label}</button>)}
      </div>
      {detailTab === "profile" && <dl className="offering-dl">
        <dt>Users</dt><dd>{offering.audience}</dd><dt>Use cases</dt><dd>{offering.use_cases.join("; ")}</dd>
        <dt>{data.reporting_context_label ?? "Customer context"}</dt><dd>{offering.customer_scopes.join(" / ")}<p className="offering-muted">{offering.customer_scope_basis} {citation(offering.customer_scope_source_id)}</p></dd>
        <dt>Deployment</dt><dd>{offering.deployment} {citation(offering.deployment_source_id)}</dd>
        <dt>Pricing evidence</dt><dd>{offering.pricing}</dd><dt>Aliases</dt><dd>{offering.aliases.join("; ") || "None recorded"}</dd>
      </dl>}
      {detailTab === "components" && <div>{offering.components.map(c => <div className="offering-component" key={c.id}>
        <div><h4>{c.name}</h4><span className="offering-muted">{human(c.kind)}</span></div><p>{c.description}</p>{citation(c.source_id)}</div>)}
        <p className="offering-warning">A named model or capability does not establish standalone revenue. Separate pricing has not been audited here.</p></div>}
      {detailTab === "relations" && <div>
        {data.relationships.some(r => r.from === offering.id || r.to === offering.id) && <h4 className="offering-subheading"><Link2 size={16}/> Within {data.ticker}</h4>}
        {data.relationships.filter(r => r.from === offering.id || r.to === offering.id).map(r => <div className="offering-relation" key={r.from+r.to}>
          <strong>{names[r.from]} → {names[r.to]}</strong><span>{r.description} {citation(r.source_id)}</span></div>)}
        {data.ecosystem_relationships?.some(r => r.anchor_id === offering.id) && <h4 className="offering-subheading"><Link2 size={16}/> Ecosystem relationships</h4>}
        {data.ecosystem_relationships?.filter(r => r.anchor_id === offering.id).map(r => <div className="offering-relation" key={r.peer_ticker+r.peer_product}>
          <strong>Partner technology · {r.peer_company} · {r.peer_product}</strong><span>{r.description}</span><div>{r.source_ids.map(id => <span key={id}>{citation(id,sources[id].title)} </span>)}</div></div>)}
        <h4 className="offering-subheading">Function-level comparisons</h4>
        {peers.length ? peers.map(p => <article className="offering-peer" key={p.peer_product}>
          <h4>{p.anchor_component} ↔ {p.peer_company} · {p.peer_product}</h4><span className="offering-label">Partial functional overlap</span>
          <dl className="offering-dl"><dt>Overlap</dt><dd>{p.overlap}</dd><dt>Difference</dt><dd>{p.difference}</dd><dt>Evidence status</dt><dd>{p.basis}</dd><dt>Substitution</dt><dd>{p.substitutability} · No calibrated similarity score</dd></dl>
          <div className="offering-citations">{p.source_ids.map(id => <span key={id}>{citation(id,sources[id].title)}</span>)}</div>
        </article>) : <p className="offering-muted">No source-supported function-level comparable has been established in this profile.</p>}
      </div>}
      {detailTab === "revenue" && <div className="offering-revenue-status">
        <dl className="offering-dl"><dt>Named-scope evidence</dt><dd>{offering.revenue.reference_scopes?.length ? "Reported references below, at their original scopes and dates" : "Not separately verified"}</dd><dt>New revenue estimate</dt><dd>Not released</dd><dt>Product forecast</dt><dd>Not released</dd></dl>
        {offering.revenue.reference_scopes?.map(s => <div className="offering-revenue-reference" key={s.scope_id}><h4>{s.name}</h4><p>{s.scope_note}</p>
          {s.observations.map(r => <div key={r.observation_id}><strong>{r.value_qualifier === "strict_lower_bound" ? "> " + money(r.lower_bound) : (r.value_qualifier.includes("round") || r.value_qualifier.includes("approx") ? "~ " : "") + money(r.revenue_amount)}</strong><p>{r.period_type} · {r.period_start} to {r.period_end} · {human(r.value_qualifier)}</p><p>{r.source_quote}</p><a className="offering-source" href={r.source_url} target="_blank" rel="noreferrer">Official disclosure<ExternalLink size={13}/></a></div>)}
        </div>)}
        <p>Broader reporting scopes are not assigned to {offering.name}. {offering.revenue_link_note}</p>
        <h4>Evidence still needed</h4><ul>{offering.revenue.needed_evidence.map(n => <li key={n}>{n}</li>)}</ul>
      </div>}
    </article>
    <details className="offering-disclosure"><summary>Company-level commercial models</summary><p className="offering-muted">These contract types are not a verified allocation of revenue across the named offerings.</p>
      {data.commercial_models.map(m => <div className="offering-model" key={m.id}><h4>{m.name}</h4><p>{m.monetization}</p><p className="offering-muted">{m.recognition} {citation(m.source_id)}</p></div>)}</details>
    <details className="offering-disclosure"><summary>Catalog changes and evidence limits</summary>
      {data.changes.map((c,i) => <p key={i}>{c.description} {citation(c.source_id)}</p>)}<ul>{data.limitations.map(l => <li key={l}>{l}</li>)}</ul></details>
    <details className="offering-disclosure"><summary>Source register · {data.sources.length} official documents</summary>
      {data.sources.map(s => <div key={s.id} className="offering-source-row">{citation(s.id,s.title)}<span className="offering-muted">{s.filed_at ? `Filed ${s.filed_at}` : `Retrieved ${s.retrieved_at?.slice(0,10) ?? "not recorded"}`} · Reviewed {s.reviewed_at}</span><span className="offering-code">SHA-256 {s.sha256.slice(0,16)}</span></div>)}</details>
  </section>;
}
