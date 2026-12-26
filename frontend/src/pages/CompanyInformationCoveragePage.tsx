import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, Search, RefreshCw, GitCompareArrows } from "lucide-react";
import { api } from "../api/client";
import type { InformationCoverageResponse } from "../api/company-information";
import "../components/company-information.css";
import { CompanyAgentLink } from "../components/AgentLink";

export default function CompanyInformationCoveragePage() {
  const [data, setData] = useState<InformationCoverageResponse | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setFailed(false);
    api.informationCoverage(controller.signal).then(setData).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [attempt]);
  const rows = (data?.companies ?? []).filter(r => `${r.ticker} ${r.company_name}`.toLowerCase().includes(query.toLowerCase()) &&
    (filter === "all" || filter === "named" && r.named_offerings > 0 || filter === "missing_names" && !r.named_offerings ||
     filter === "no_financials" && !r.revenue_facts || filter === "reviewed" && r.selected_editorial_profile_available));
  const pages = Math.max(1, Math.ceil(rows.length / 40));
  const summary = data?.summary;
  return <div className="information-coverage">
    <div className="information-toolbar"><h1>Company information coverage</h1><Link to="/revenue-coverage">Revenue coverage <ArrowRight size={16}/></Link></div>
    <p className="information-muted">All-company evidence replay · {summary?.as_of ?? "Snapshot unavailable"}</p>
    {failed && <p role="alert">Evidence release unavailable. <button className="information-icon" title="Retry coverage" aria-label="Retry coverage" onClick={() => retry(x=>x+1)}><RefreshCw size={17}/></button></p>}
    {!data && !failed && <p role="status">Loading coverage...</p>}
    {data?.status === "unavailable" && <p>No company-information release is available.</p>}
    {summary && <>
      <div className="coverage-metrics"><div><strong>{summary.company_count}</strong><span>Companies processed</span></div><div><strong>{summary.companies_with_named_offerings}</strong><span>With source-checked names</span></div><div><strong>{summary.companies_with_revenue_facts}</strong><span>With extracted revenue facts</span></div><div><strong>{summary.companies_with_reconciled_partitions}</strong><span>With reconciled splits</span></div></div>
      <p className="information-caution">Processing coverage is not complete product coverage. Machine checks do not establish exhaustive catalogs, current availability, comparable substitutability or individual-product revenue. Previously reviewed profiles remain separate.</p>
      <div className="information-toolbar"><label className="information-search"><Search size={17}/><input aria-label="Search company evidence coverage" placeholder="Company or ticker" value={query} onChange={e=>{setQuery(e.target.value);setPage(0);}}/></label><label>Coverage <select aria-label="Company evidence filter" value={filter} onChange={e=>{setFilter(e.target.value);setPage(0);}}><option value="all">All companies</option><option value="named">Has named offerings</option><option value="missing_names">Needs named-offering evidence</option><option value="no_financials">Needs USD inline revenue facts</option><option value="reviewed">Has selected editorial profile</option></select></label></div>
      <div className="information-table-wrap"><table><thead><tr><th>Company</th><th>Research</th><th>Named offerings</th><th>Revenue facts</th><th>Financial facts</th><th>Reconciled splits</th><th>Latest cached filing</th><th>Review</th></tr></thead><tbody>{rows.slice(page*40,(page+1)*40).map(r=><tr key={r.ticker}><td><Link to={`/company/${encodeURIComponent(r.ticker)}`}>{r.ticker}</Link><small>{r.company_name}</small></td><td><div className="flex items-center"><Link className="information-icon" to={`/research/${encodeURIComponent(r.ticker)}`} aria-label={`Research ${r.ticker}`} title={`Research ${r.company_name}`}><GitCompareArrows size={17}/></Link><CompanyAgentLink ticker={r.ticker} compact/></div></td><td>{r.named_offerings}</td><td>{r.revenue_facts}</td><td>{r.financial_facts}</td><td>{r.reconciled_partitions}</td><td>{r.latest_cached_filing_date ?? "Unavailable"}</td><td>{r.selected_editorial_profile_available ? "Selected profile reviewed" : "Machine checked / partial"}</td></tr>)}</tbody></table></div>
      {!rows.length && <p className="information-empty">No matching companies.</p>}
      <div className="information-pagination"><span>{rows.length} companies · {page+1}/{pages}</span><button className="information-icon" title="Previous page" aria-label="Previous page" disabled={page === 0} onClick={()=>setPage(p=>p-1)}><ArrowLeft size={17}/></button><button className="information-icon" title="Next page" aria-label="Next page" disabled={page+1 >= pages} onClick={()=>setPage(p=>p+1)}><ArrowRight size={17}/></button></div>
    </>}
  </div>;
}
