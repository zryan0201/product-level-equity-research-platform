import { useEffect, useMemo, useState } from "react";
import { ExternalLink, FileCheck2, Search, RefreshCw, ChevronRight, X, CircleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Comparable, ProductRevenueResponse, RevenueObservation, RevenueScope } from "../api/types";

function dollars(value: number) {
  const scale = value >= 1e9 ? 1e9 : value >= 1e6 ? 1e6 : 1;
  const suffix = scale === 1e9 ? "B" : scale === 1e6 ? "M" : "";
  return "$" + (value / scale).toLocaleString("en-US", { maximumFractionDigits: 3 }) + suffix;
}

export function revenueValue(row: RevenueObservation) {
  if (row.estimated_revenue_low != null && row.estimated_revenue_high != null)
    return `${dollars(row.estimated_revenue_low)} to ${dollars(row.estimated_revenue_high)}`;
  const value = row.revenue_amount ?? row.lower_bound;
  if (value == null) return "Not verified";
  const amount = dollars(value);
  if (row.lower_bound != null) return (row.value_qualifier === "at_least" ? ">= " : "> ") + amount;
  return row.value_qualifier === "approximately_reported" || row.value_qualifier === "reported_rounded" ? "~ " + amount : amount;
}

function human(text: string) { return text.replace(/_/g, " "); }
function identity(text: string) { return text.toLowerCase().replace(/[^a-z0-9]/g, ""); }
function grain(text: string) {
  return ({ specific_model: "Specific model", bundled_portfolio: "Combined portfolio", product_family: "Product family",
    platform_family: "Platform", branded_service_suite: "Branded service / suite", named_reporting_scope: "Named reporting scope",
    product_service_category: "Product / service category", segment: "Business segment", customer: "Customer scope",
    geography: "Geographic scope", end_market: "End market" } as Record<string, string>)[text] || human(text);
}

export default function ProductRevenue({ ticker, matches }: { ticker: string; matches: Comparable[] }) {
  const [data, setData] = useState<ProductRevenueResponse | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [tab, setTab] = useState<"named" | "derived" | "context" | "products">("named");
  const [period, setPeriod] = useState<"FY" | "Q">("FY");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState("");
  const [evidence, setEvidence] = useState<RevenueObservation | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    setData(null); setError(false); setSelected(""); setEvidence(null); setQuery(""); setTab("named");
    api.productRevenue(ticker, controller.signal).then(result => {
      setData(result);
      if (!result.named_scopes.length && result.reported_context.length) setTab("context");
      const initialScopes = result.named_scopes.length ? result.named_scopes : result.reported_context;
      setPeriod(initialScopes.some(s => s.observations.some(o => o.period_type === "FY")) ? "FY" : "Q");
    }).catch(e => { if (e.name !== "AbortError") setError(true); });
    return () => controller.abort();
  }, [ticker, attempt]);
  const list = (tab === "context" ? data?.reported_context : tab === "derived" ? data?.derived_scopes : data?.named_scopes) ?? [];
  const filtered = useMemo(() => list.filter(s => s.name.toLowerCase().includes(query.toLowerCase()) &&
    s.observations.some(o => o.period_type === period)), [list, period, query]);
  const scope = filtered.find(s => s.scope_id === selected) ?? filtered[0];
  const products = data?.products.filter(p => p.name.toLowerCase().includes(query.toLowerCase())) ?? [];
  const scopeProducts = data?.products.filter(p => p.same_scope_ids.includes(scope?.scope_id ?? "")) ?? [];
  const exactNames = new Set([scope?.name ?? "", ...scopeProducts.map(p => p.name)].map(identity));
  const peers = matches.filter(m => m.tier !== "reject" && exactNames.has(identity(m.anchor_product))).slice(0, 8);
  useEffect(() => { setEvidence(null); }, [scope?.scope_id, tab, period]);

  return <section className="revenue-workspace" aria-label="Product revenue evidence">
    <div className="revenue-heading">
      <div><div className="revenue-eyebrow">OFFICIAL REVENUE EVIDENCE</div><h2>Product revenue</h2></div>
      <Link to="/revenue-coverage" className="revenue-text-link">Universe coverage <ChevronRight size={15}/></Link>
    </div>
    {error ? <div className="revenue-empty" role="alert"><CircleAlert size={20}/><p>Product revenue evidence is temporarily unavailable. Existing company data is unaffected.</p>
      <button className="revenue-command" onClick={() => setAttempt(v => v + 1)}><RefreshCw size={15}/>Retry</button></div>
    : !data ? <div className="revenue-empty" role="status">Loading verified revenue evidence...</div>
    : <>
      <div className="revenue-summary" data-testid="revenue-summary">
        <span><strong>{data.named_scope_count}</strong> named scopes</span><span><strong>{data.named_observation_count}</strong> observations</span>
        {!!data.derived_observation_count && <span><strong>{data.derived_observation_count}</strong> separate derived observations</span>}
        <span><strong>{data.verified_product_count}</strong> verified identities in this revenue snapshot</span>
        <span>Snapshot {data.release.built_at.slice(0, 10)}</span>
        {data.offering_profile_reviewed_at && <span>Offering update {data.offering_profile_reviewed_at}</span>}
      </div>
      {data.company_scope_status !== "current_subsector_validated" && <p className="revenue-warning">Company classification: {human(data.company_scope_status)}. Revenue evidence does not change its reviewed industry classification.</p>}
      <div className="revenue-controls">
        <div className="revenue-tabs" role="tablist" aria-label="Revenue evidence views">
          {([["named", "Named revenue"], ["derived", "Derived revenue"], ["context", "Reported context"], ["products", "Products"]] as const).map(([key,label]) =>
            <button key={key} role="tab" aria-selected={tab === key} onClick={() => {
              setTab(key); setQuery(""); setSelected("");
              if (key === "derived" && data.derived_scopes?.length)
                setPeriod(data.derived_scopes.some(s => s.observations.some(o => o.period_type === "FY")) ? "FY" : "Q");
            }}>{label}</button>)}
        </div>
        {tab !== "products" && <div className="revenue-segmented" role="group" aria-label="Reporting period">
          <button aria-pressed={period === "FY"} onClick={() => setPeriod("FY")}>Annual</button>
          <button aria-pressed={period === "Q"} onClick={() => setPeriod("Q")}>Quarterly</button></div>}
      </div>
      <label className="revenue-search"><Search size={16}/><input aria-label="Filter product revenue" placeholder={tab === "products" ? "Find a verified product" : "Find a reporting scope"} value={query} onChange={e => setQuery(e.target.value)}/></label>
      {tab === "context" && <p className="revenue-warning">These are broader financial categories, not individual product revenue. Categories may overlap and must not be added together.</p>}
      {tab === "derived" && <p className="revenue-warning">Official revenue multiplied by an explicitly disclosed product share. Values are calculated, not directly disclosed product revenue. Ranges reflect assumed rounding, not statistical confidence intervals.</p>}
      {tab === "products" ? <div className="revenue-products">
        {products.length === 0 ? <p className="revenue-empty">No verified product identities match this view. This is an evidence gap, not proof that the company has no products.</p>
        : products.map(p => <article key={p.product_id} className="revenue-product-row">
          <div className="revenue-item-heading"><h3>{p.name}</h3><span className="revenue-badge">{human(p.entity_type)}</span></div>
          <p>{p.description || "A source-verified identity is available; its product description needs further evidence."}</p>
          <div className="revenue-product-footer"><span className={p.same_scope_ids.length ? "revenue-good" : "revenue-muted"}>{p.same_scope_ids.length ? "Same-name reporting scope available" : "Product revenue not verified"}</span>
          {p.source_url && <a href={p.source_url} target="_blank" rel="noreferrer">Product source <ExternalLink size={14}/></a>}
          {p.same_scope_ids.length > 0 && <button className="revenue-text-link" onClick={() => {
            const target = data.named_scopes.find(s => s.scope_id === p.same_scope_ids[0]);
            setTab("named"); setQuery(""); setSelected(p.same_scope_ids[0]);
            setPeriod(target?.observations.some(o => o.period_type === "FY") ? "FY" : "Q");
          }}>Revenue evidence <ChevronRight size={14}/></button>}</div>
        </article>)}
      </div> : !scope ? <div className="revenue-empty"><p>No verified {tab === "named" ? "named-product" : tab === "derived" ? "derived" : "broader-category"} {period === "Q" ? "quarterly" : "annual"} revenue matches this view.</p>
        <span className="revenue-muted">Missing evidence is not zero revenue.</span></div>
      : <div className="revenue-split">
        <nav className="revenue-scope-list" aria-label="Reporting scopes">
          {filtered.map(s => <button key={s.scope_id} aria-current={scope.scope_id === s.scope_id ? "true" : undefined} onClick={() => setSelected(s.scope_id)}>
            <span>{s.name}<small>{grain(s.granularity)}</small></span><ChevronRight size={16}/></button>)}
        </nav>
        <div className="revenue-detail">
          <div className="revenue-item-heading"><h3>{scope.name}</h3><span className="revenue-badge">{grain(scope.granularity)}</span></div>
          {scope.scope_note && <p className="revenue-scope-note">{scope.scope_note}</p>}
          {[...new Set(scope.observations.filter(r => r.period_type === period && r.sales_scope === "regional_or_customer_subset")
            .map(r => `${human(r.geography)}; ${human(r.customer_scope)}`))].map(note =>
            <p key={note} className="revenue-warning">Partial sales scope: {note}. This is not worldwide model revenue.</p>)}
          <ObservationTable scope={scope} period={period} onEvidence={setEvidence}/>
          <p className="revenue-footnote">USD. Reporting scopes may overlap. Family or portfolio revenue is not assigned to individual models. No product-level forecast is verified for this evidence.</p>
          {evidence && <div className="revenue-evidence" data-testid="revenue-evidence">
            <div className="revenue-item-heading"><h4>Source evidence</h4><button className="revenue-icon" title="Close evidence" aria-label="Close evidence" onClick={() => setEvidence(null)}><X size={16}/></button></div>
            <blockquote>{evidence.source_quote}</blockquote>
            <dl><dt>Revenue period</dt><dd>{evidence.period_start} to {evidence.period_end}</dd><dt>Disclosure date</dt><dd>{evidence.source_filed_date || "Not recorded"}</dd>
              <dt>Measurement</dt><dd>{human(evidence.value_qualifier)}</dd><dt>Geography</dt><dd>{human(evidence.geography)}</dd><dt>Customers</dt><dd>{human(evidence.customer_scope)}</dd>
              {evidence.calculation && <><dt>Calculation</dt><dd>{dollars(evidence.calculation.reported_parent_revenue)} x {evidence.calculation.reported_share_percent}% = {dollars(evidence.estimated_revenue_mid!)} midpoint</dd>
                <dt>Reported denominator</dt><dd>{evidence.calculation.parent_name}</dd>
                <dt>Range assumption</dt><dd>{evidence.calculation.range_assumption}</dd></>}
              {evidence.xbrl_member && <><dt>XBRL member</dt><dd>{evidence.xbrl_member}</dd></>}</dl>
            <a href={evidence.source_url} target="_blank" rel="noreferrer">Official source <ExternalLink size={14}/></a>
          </div>}
          {tab === "named" && <div className="revenue-exact-peers"><h4>Existing exact-name comparable matches</h4>
            {peers.length ? peers.map((m,i) => <Link key={i} to={`/company/${m.peer_ticker}`}><span>{m.peer_ticker} <strong>{m.peer_product}</strong></span><span>{human(m.tier || "unreviewed")} · {m.score.toFixed(2)}<ChevronRight size={15}/></span></Link>)
              : <p className="revenue-muted">No exact-name product comparable is linked to this reporting scope. Company-level similarity is not substituted.</p>}
          </div>}
        </div>
      </div>}
    </>}
  </section>;
}

function ObservationTable({scope, period, onEvidence}: {scope: RevenueScope; period: string; onEvidence: (r:RevenueObservation) => void}) {
  const derived = scope.observations.some(r => r.calculation);
  return <div className="revenue-table-scroll"><table className="revenue-table"><thead><tr><th>Period ended</th><th>{derived ? "Derived revenue range" : "Reported revenue"}</th><th>Basis</th><th>Evidence</th></tr></thead><tbody>
    {scope.observations.filter(r => r.period_type === period).map(r => <tr key={r.observation_id}>
      <td><time>{r.period_end}</time><small>{r.period_start} to {r.period_end}</small></td>
      <td className="revenue-amount" title={r.calculation ? r.calculation.range_assumption : r.revenue_amount == null ? `Official lower bound: USD ${r.lower_bound?.toLocaleString()}` : `USD ${r.revenue_amount.toLocaleString()}`}>{revenueValue(r)}
        {r.estimated_revenue_mid != null && <small>Midpoint {dollars(r.estimated_revenue_mid)}</small>}</td>
      <td>{r.calculation ? "Official-share calculation" : r.lower_bound != null ? "Official lower bound" : r.method.includes("narrative") ? "Official rounded disclosure" : "Official filing"}
        {r.sales_scope === "regional_or_customer_subset" && <small className="revenue-warning">Partial sales scope: {human(r.geography)}; {human(r.customer_scope)}</small>}</td>
      <td><button className="revenue-icon" title={`View evidence for ${r.period_end}`} aria-label={`View evidence for ${r.period_end}`} onClick={() => onEvidence(r)}><FileCheck2 size={18}/></button></td>
    </tr>)}
  </tbody></table></div>;
}
