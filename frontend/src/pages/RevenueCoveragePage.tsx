import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, Search, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import type { RevenueCoverageResponse } from "../api/types";
import { CompanyAgentLink } from "../components/AgentLink";

export default function RevenueCoveragePage() {
  const [data, setData] = useState<RevenueCoverageResponse | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setError(false);
    api.revenueCoverage(controller.signal).then(setData).catch(e => { if(e.name !== "AbortError") setError(true); });
    return () => controller.abort();
  }, [attempt]);
  const rows = data?.companies.filter(c => (status === "all" || c.status === status || (status === "derived" && (c.derived_observation_count ?? 0) > 0)) &&
    `${c.ticker} ${c.company_name}`.toLowerCase().includes(query.toLowerCase())) ?? [];
  const pages = Math.max(1, Math.ceil(rows.length / 40));
  return <div className="revenue-coverage-page">
    <div className="revenue-heading"><div><div className="revenue-eyebrow">TECHNOLOGY UNIVERSE</div><h1>Revenue evidence coverage</h1></div><Link className="revenue-text-link" to="/">Company map <ArrowRight size={16}/></Link></div>
    <Link className="revenue-text-link" to="/company-information">Company information and offering coverage <ArrowRight size={16}/></Link>
    {!data && !error && <p role="status">Loading company coverage...</p>}
    {error && <div className="revenue-empty" role="alert">Verified revenue snapshot unavailable.<button className="revenue-command" onClick={() => setAttempt(a => a+1)}><RefreshCw size={15}/>Retry</button></div>}
    {data && <>
      <div className="coverage-metrics">
        <div><strong>{data.count}</strong><span>Companies accounted for</span></div>
        <div><strong>{data.summary.named_revenue_companies}</strong><span>Named revenue evidence</span></div>
        <div><strong>{data.summary.broader_revenue_only_companies}</strong><span>Broader categories only</span></div>
        <div><strong>{data.summary.unresolved_companies}</strong><span>Numeric evidence unresolved</span></div>
      </div>
      <p className="revenue-scope-note">Company coverage is not individual-product revenue coverage. Unresolved means evidence has not been verified, not that revenue is zero.</p>
      <div className="coverage-controls"><label className="revenue-search"><Search size={16}/><input aria-label="Search revenue coverage" placeholder="Company or ticker" value={query} onChange={e => {setQuery(e.target.value);setPage(0);}}/></label>
        <label className="coverage-status">Evidence status<select aria-label="Evidence status" value={status} onChange={e => {setStatus(e.target.value);setPage(0);}}>
          <option value="all">All companies</option><option value="named_revenue_available">Named revenue</option><option value="derived">Has official-share calculations</option><option value="broader_revenue_only">Broader context only</option><option value="no_verified_revenue_evidence">Needs numeric evidence</option>
        </select></label></div>
      <div className="revenue-table-scroll"><table className="revenue-table coverage-table"><thead><tr><th>Company</th><th>Evidence status</th><th>Named scopes</th><th title="Separate calculated observations, not directly disclosed product revenue">Derived observations</th><th>Verified products</th><th>Company classification</th></tr></thead><tbody>
        {rows.slice(page*40,(page+1)*40).map(c => <tr key={c.ticker}><td><div className="flex items-center justify-between gap-2"><Link to={`/company/${c.ticker}`}><strong>{c.ticker}</strong><span>{c.company_name}</span></Link><CompanyAgentLink ticker={c.ticker} compact/></div></td>
          <td className={c.status === "named_revenue_available" ? "revenue-good" : ""}>{c.status === "named_revenue_available" ? "Named revenue" : c.status === "broader_revenue_only" ? "Broader context only" : "Needs numeric evidence"}</td>
          <td>{c.named_scope_count}</td><td>{c.derived_observation_count ?? 0}</td><td>{c.verified_product_count}</td><td>{c.company_scope_status.replace(/_/g," ")}</td></tr>)}
      </tbody></table></div>
      {!rows.length && <p className="revenue-empty">No companies match the current filters.</p>}
      <div className="coverage-pagination"><span>{rows.length} companies · snapshot {data.release.built_at.slice(0,10)}</span><div>
        <button className="revenue-icon" title="Previous page" aria-label="Previous page" disabled={page === 0} onClick={() => setPage(p=>p-1)}><ArrowLeft size={17}/></button>
        <span>{page+1} / {pages}</span><button className="revenue-icon" title="Next page" aria-label="Next page" disabled={page+1 >= pages} onClick={() => setPage(p=>p+1)}><ArrowRight size={17}/></button>
      </div></div>
    </>}
  </div>;
}
