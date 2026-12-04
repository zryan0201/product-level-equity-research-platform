import { useEffect, useState } from "react";
import { FileCheck2, ExternalLink, ChevronDown, ChevronUp, RotateCcw, X } from "lucide-react";
import { api } from "../api/client";
import type { FilingHighlight, FilingHighlightsResponse } from "../api/types";
import "./company-offerings.css";

const human = (s: string) => s.replace(/_/g, " ");
const amount = (r: FilingHighlight) => `${r.currency} ${(r.amount / 1e6).toLocaleString("en-US", {maximumFractionDigits: 3})}M`;

export default function FilingHighlights({ticker, reportingPeriod, onPeriodChange}: {ticker: string; reportingPeriod?: string; onPeriodChange?: (p: string) => void}) {
  const [data, setData] = useState<FilingHighlightsResponse | null>(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [period, setPeriod] = useState("");
  const [all, setAll] = useState(false);
  const [selected, setSelected] = useState<FilingHighlight | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    setData(null); setError(false); setPeriod(""); setSelected(null); setAll(false);
    api.filingHighlights(ticker, controller.signal).then(setData).catch(e => {
      if (e.name !== "AbortError") setError(true);
    });
    return () => controller.abort();
  }, [ticker, retry]);
  const chosen = (reportingPeriod ? data?.periods.find(p => `${p.period_end}|${p.period_type}` === reportingPeriod) : undefined) ?? data?.periods.find(p => p.key === period) ?? data?.periods[0];
  useEffect(() => {setSelected(null);setAll(false);}, [chosen?.key]);
  const entries = data?.highlights.filter(h => h.period_key === chosen?.key) ?? [];
  return <section className="filing-highlights" aria-label="Filing highlights">
    <header className="offering-heading"><div><div className="revenue-eyebrow">OFFICIAL FINANCIAL EVIDENCE</div><h2>Filing highlights</h2></div>
      <span className="offering-muted">Revenue-focused</span></header>
    {error ? <div role="alert" className="offering-warning">Evidence is temporarily unavailable.
      <button className="offering-icon" aria-label="Retry filing highlights" title="Retry filing highlights" onClick={() => setRetry(n => n + 1)}><RotateCcw size={16}/></button></div> :
      !data ? <p role="status" className="offering-muted">Loading filing evidence...</p> : <>
      <div className="highlight-coverage"><span>{data.verified_product_count} source-verified identities in the revenue / reviewed-profile dataset</span>
        <span>Selected offering chains: {data.selected_offering_chain_reviewed ? "Reviewed" : "Not yet reviewed"}</span>
        {data.latest_filed_date && <span>Newest source in snapshot: {data.latest_filed_date} ({data.days_since_latest_filing} days old)</span>}</div>
      {data.status === "needs_source_backfill" ? <p className="offering-muted">No eligible revenue facts in the current evidence snapshot. Source backfill pending; missing values are not zero.</p> : <>
        <div className="offering-toolbar"><span className="offering-muted">{chosen?.period_start} to {chosen?.period_end} · {chosen?.currency}</span>
          <label>Period <select aria-label="Filing highlight period" value={chosen?.key} onChange={e => {
            setPeriod(e.target.value);setSelected(null);setAll(false);
            const p = data.periods.find(p => p.key === e.target.value);
            if (p) onPeriodChange?.(`${p.period_end}|${p.period_type}`);
          }}>
            {data.periods.map(p => <option key={p.key} value={p.key}>{p.period_type === "Q" ? "Quarter" : "Annual"} ended {p.period_end} · {p.currency}</option>)}
          </select></label></div>
        <div className="highlight-list">{(all ? entries : entries.slice(0, 6)).map(h => <article className="highlight-row" key={h.id}>
          <div><h3>{h.label}</h3><span className="offering-muted">{human(h.scope_kind)} · {human(h.basis)}</span>
            {!h.is_global_product_total && h.sales_scope === "regional_or_customer_subset" && <p className="offering-warning">Limited scope: {human(h.geography)}; {human(h.customer_scope)}. Not a global product total.</p>}
          </div><div className="highlight-value"><strong>{["reported_rounded", "approximately_reported"].includes(h.value_qualifier) ? "~ " : ""}{amount(h)}</strong>
            <span className="offering-muted">{h.yoy_percent == null ? "YoY not verified" : `${h.yoy_percent >= 0 ? "+" : ""}${h.yoy_percent.toFixed(2)}% YoY`}</span></div>
          <button className="offering-icon" title="Inspect filing highlight evidence" aria-label={`Inspect ${h.label} highlight evidence`} onClick={() => setSelected(h)}><FileCheck2 size={18}/></button>
        </article>)}</div>
        {entries.length > 6 && <button className="highlight-more" aria-expanded={all} onClick={() => setAll(v => !v)}>{all ? <ChevronUp size={16}/> : <ChevronDown size={16}/>} {all ? "Show fewer" : `All ${entries.length} reported scopes`}</button>}
        {selected && <aside className="offering-evidence" aria-label="Filing highlight evidence"><div className="offering-heading"><strong>{selected.label} · {human(selected.method)}</strong>
          <button className="offering-icon" aria-label="Close highlight evidence" title="Close highlight evidence" onClick={() => setSelected(null)}><X size={16}/></button></div>
          <p>{selected.scope_note}</p><p>{human(selected.value_qualifier)} · {human(selected.comparison_basis)}</p>
          {selected.calculation_note && <p>{selected.calculation_note}</p>}
          {selected.prior_amount != null && <p>YoY = (current revenue / prior-year revenue − 1) × 100. Prior: {selected.currency} {(selected.prior_amount / 1e6).toLocaleString("en-US")}M.</p>}
          {selected.evidence.map((e, i) => <div className="highlight-evidence-row" key={`${e.source_sha256}:${e.period_start}`}>
            <p>{i ? "Comparison" : "Current"} period: {e.period_start} to {e.period_end} · Filed {e.source_filed_date}</p>
            <p>{e.source_quote}</p>{e.xbrl_member && <p className="offering-code">{e.xbrl_axis} · {e.xbrl_member} · {e.xbrl_context}</p>}
            <a href={e.source_url} target="_blank" rel="noreferrer" className="offering-source">Official source<ExternalLink size={13}/></a>
            <span className="offering-code"> · SHA-256 {e.source_sha256.slice(0, 16)}</span>
          </div>)}
        </aside>}
      </>}
      <p className="offering-warning">Reporting scopes can overlap. Not additive and not automatically individual product revenue.</p>
      <p className="offering-muted">Cached evidence, checked {data.evaluated_as_of}. Newer filings have not been checked by this summary.</p>
      <details className="offering-disclosure"><summary>Coverage and remaining research</summary>
        <ul>{data.limitations.map(l => <li key={l}>{l}</li>)}</ul><ul>{data.next_steps.map(s => <li key={s}>{s}</li>)}</ul>
        {!!Object.keys(data.rejected_observations).length && <p className="offering-warning">{Object.values(data.rejected_observations).reduce((n, v) => n + v, 0)} observations withheld by evidence checks.</p>}
      </details>
    </>}
  </section>;
}
