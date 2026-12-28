import { useEffect, useState, type ReactNode } from "react";
import { useParams, useNavigate, useLocation, Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type {
  CompanyProfile,
  GrowthResponse,
  InsightResponse,
  ComparablesResponse,
  RevenueSource,
  SegmentsResponse,
  OfferingProfile,
} from "../api/types";
import { money, pct, pctColor, subColor, hexAlpha } from "../lib/format";
import RevenueMix from "../components/RevenueMix";
import EvidenceDrawer from "../components/EvidenceDrawer";
import LoadingHint from "../components/LoadingHint";
import ProductRevenue from "../components/ProductRevenue";
import CompanyOfferings from "../components/CompanyOfferings";
import FilingHighlights from "../components/FilingHighlights";
import CompanyInformation from "../components/CompanyInformation";
import { RecentFilings } from "../components/MarketFeed";
import { CompanyQuarterlyFiling } from "../components/QuarterlyFilingCard";
import { GitCompareArrows } from "lucide-react";
import { CompanyAgentLink } from "../components/AgentLink";

export default function CompanyPage() {
  const { ticker = "" } = useParams();
  const t = ticker.toUpperCase();
  const navigate = useNavigate();
  const catalogMatch = useLocation().state?.catalogMatch;

  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [growth, setGrowth] = useState<GrowthResponse | null>(null);
  const [insight, setInsight] = useState<InsightResponse | null>(null);
  const [insightUnavailable, setInsightUnavailable] = useState(false);
  const [comps, setComps] = useState<ComparablesResponse | null>(null);
  const [segments, setSegments] = useState<SegmentsResponse | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [profileError, setProfileError] = useState(false);
  const [offerings, setOfferings] = useState<OfferingProfile | null>(null);
  const [offeringError, setOfferingError] = useState(false);
  const [reportingPeriod, setReportingPeriod] = useState("");

  useEffect(() => {
    let active = true;
    setProfile(null); setGrowth(null); setInsight(null); setInsightUnavailable(false); setComps(null); setSegments(null); setNotFound(false); setProfileError(false); setEvidenceOpen(false);
    setOfferings(null); setOfferingError(false);
    setReportingPeriod("");
    window.scrollTo(0, 0);
    api.company(t).then(r => active && setProfile(r)).catch(e => {if(active) {if(e instanceof ApiError && e.status === 404) setNotFound(true); else setProfileError(true);}});
    api.growth(t, true).then(r => active && setGrowth(r)).catch(() => {});
    api.insight(t).then(r => active && setInsight(r)).catch(() => {if (active) setInsightUnavailable(true);});
    api.comparables(t, "entity", 0.8).then(r => active && setComps(r)).catch(() => {});
    api.segments(t).then(r => active && setSegments(r)).catch(() => {});
    api.offerings(t).then(r => active && setOfferings(r)).catch(() => {if(active) setOfferingError(true);});
    return () => {active = false;};
  }, [t]);

  if (profileError) return <div className="revenue-empty" role="alert">Company data is temporarily unavailable. <button className="revenue-command" onClick={() => window.location.reload()}>Retry</button></div>;

  if (notFound) {
    return (
      <div className="mx-auto max-w-2xl px-5 py-20 text-center">
        <div className="text-2xl font-semibold mb-2">Unknown ticker “{t}”.</div>
        <p className="text-dim mb-6">It isn’t in the ICB Technology universe.</p>
        <Link to="/" className="chip hover:!text-ink">← back to the galaxy</Link>
      </div>
    );
  }
  if (!profile) {
    return (
      <div className="mx-auto max-w-[1100px] px-5 py-24">
        <LoadingHint label={`Loading ${t}…`} />
      </div>
    );
  }

  const c = profile.company;
  const accent = subColor(c.primary_subsector_code);
  const company = growth?.metrics.find((m) => m.scope === "company");

  // SEC market_platform rows are synthetic (listing_id=null) — never filter them.
  // Legacy rows: dedupe to the PRIMARY listing (avoids the duplicate-rows bug
  // where an "adjacent" listing repeats the same segments)
  const isSecBreakdown = profile.revenue_breakdown_source?.startsWith("market_platform") ?? false;
  const primaryIds = new Set(
    profile.listings.filter((l: any) => l.comparison_scope === "primary_subsector").map((l: any) => l.id)
  );
  let revSources: RevenueSource[] = profile.revenue_sources.filter(
    (r) =>
      r.percent != null &&
      (isSecBreakdown || primaryIds.size === 0 || primaryIds.has((r as any).listing_id))
  );
  // safety dedupe by segment name
  const seen = new Set<string>();
  revSources = revSources.filter((r) => (seen.has(r.name) ? false : (seen.add(r.name), true)));

  return (
    <div>
      {/* HERO */}
      <div className="border-b border-edge/60" style={{ background: `linear-gradient(180deg, ${hexAlpha(accent, 0.12)}, transparent)` }}>
        <div className="mx-auto max-w-[1100px] px-5 pt-5 pb-6">
          <Link to="/" className="inline-block text-sm text-dim hover:text-ink mb-4">← Explore</Link>
          {typeof catalogMatch === "string" && <p role="status" className="catalog-note">
            <strong>{catalogMatch}</strong> · Catalog match only. No unique research profile was found for this product. Showing company evidence instead.
          </p>}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-4">

            <div className="min-w-0">
              <h1 className="text-3xl font-bold leading-tight">{c.name}</h1>
              <div className="mt-1.5 flex items-center gap-2 flex-wrap text-sm">
                <span className="font-mono text-accent2">{c.ticker}</span>
                <span className="text-faint">·</span>
                <span className="chip" style={{ borderColor: accent + "66" }}>
                  <span className="h-2 w-2 rounded-full" style={{ background: accent }} />
                  {c.subsector_label}
                </span>
                <span className="text-faint">·</span>
                <span className="text-dim">{c.sector_label}</span>
              </div>
            </div>
            <div className="flex-1" />
            <div className="flex items-stretch flex-wrap gap-3 max-w-full">
              <HeroStat label="Market cap" value={money(c.market_cap_usd)} />
              {company && (
                <HeroStat
                  label={company.forecast_method?.startsWith("annual") ? "Rev YoY (annual)" : "Rev YoY (TTM)"}
                  value={pct(company.yoy_pct)} color={pctColor(company.yoy_pct)}
                />
              )}
              {company?.forecast_next_yoy_pct != null && (
                <HeroStat label="Forecast next-yr" value={pct(company.forecast_next_yoy_pct)} color={pctColor(company.forecast_next_yoy_pct)} />
              )}
              <button onClick={() => setEvidenceOpen(true)} className="rounded-xl border border-accent/50 bg-accent/10 px-4 text-sm font-medium hover:bg-accent/20 transition flex items-center gap-2">
                <DocIcon /> Evidence
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-[1100px] px-5 py-6 space-y-5">
        <div className="company-paths">
          <Link to={`/research/${encodeURIComponent(t)}?view=compare#comparison`}><GitCompareArrows size={17}/> Compare products</Link>
          <Link to={`/research/${encodeURIComponent(t)}`}>Open product research</Link>
          <CompanyAgentLink ticker={t} catalogMatch={typeof catalogMatch==="string" ? catalogMatch : undefined}/>
        </div>
        <CompanyQuarterlyFiling ticker={t}/>
        <RecentFilings ticker={t}/>
        {offerings?.status === "available" ? <FilingHighlights key={`filings:${t}`} ticker={t} reportingPeriod={reportingPeriod} onPeriodChange={setReportingPeriod}/> :
          <details className="text-sm text-dim"><summary className="cursor-pointer">Existing revenue-dataset highlights</summary><FilingHighlights key={`filings:${t}`} ticker={t}/></details>}
        {offerings?.status === "available" && <CompanyOfferings key={`offerings:${t}`} data={offerings} reportingPeriod={reportingPeriod} onPeriodChange={setReportingPeriod}/>}
        {(offerings && offerings.status !== "available" || offeringError) && <CompanyInformation key={`information:${t}`} ticker={t}/>}
        {offeringError && <p className="revenue-warning" role="status">Detailed offering evidence is temporarily unavailable. Existing company data remains available.</p>}
        <ProductRevenue key={`revenue:${t}`} ticker={t} matches={comps?.matches ?? []}/>
        {/* INSIGHT */}
        <InsightFrame reviewed={offerings?.status === "available"}>
        {insight ? (
          <section className="card p-5">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <SparkIcon /><h2 className="font-semibold">AI insight</h2>
              <span className="chip !py-0 max-w-full break-all !whitespace-normal">{insight.method}</span>
            </div>
            <p className="text-[15px] text-ink/90 mb-3">{insight.summary}</p>
            <ul className="space-y-2">
              {insight.bullets.map((b, i) => (
                <li key={i} className="flex gap-2.5">
                  <span className="mt-2 h-1.5 w-1.5 rounded-full bg-accent2 shrink-0" />
                  <span className="text-sm">{b.point} <span className="text-[11px] text-faint">· {b.basis}</span></span>
                </li>
              ))}
            </ul>
            {insight.caveats.length > 0 && (
              <div className="mt-3 text-xs text-warn/90 space-y-0.5">
                {insight.caveats.map((cv, i) => <div key={i}>⚠ {cv}</div>)}
              </div>
            )}
          </section>
        ) : <section className="card p-5 text-dim">{insightUnavailable ? "No company insight is available in this snapshot." : "Loading insight…"}</section>}
        </InsightFrame>

        {/* REVENUE MIX (drill-down) — the page ends here; everything else is one click in */}
        {offerings?.status === "available" && offerings.serving_policy?.catalog_mode !== "augment" ? null : revSources.length > 0 || !!profile.market_revenue_quality?.excluded_periods.length ? (
          <RevenueMix
            key={`mix:${t}`}
            sources={revSources}
            matches={comps?.matches ?? []}
            segments={segments?.segments ?? []}
            secCik={c.sec_cik}
            breakdownSource={profile.revenue_breakdown_source ?? null}
            breakdownCurrency={profile.revenue_breakdown_currency ?? "USD"}
            marketQuality={profile.market_revenue_quality}
            onPickCompany={(x) => navigate(`/company/${x}`)}
          />
        ) : (
          <section className="card p-5 text-sm text-faint">
            No verified segment-level revenue breakdown is available for {t} in this snapshot.
          </section>
        )}

        {/* slim filing strip */}
        <section className="card p-4 text-sm flex flex-wrap items-center gap-x-6 gap-y-1 text-dim">
          <span><span className="text-faint">ICB</span> {c.subsector_label} ({c.primary_subsector_code})</span>
          <span><span className="text-faint">SIC</span> {c.sec_sic_description || "—"}</span>
          <span><span className="text-faint">Filing</span> {c.annual_filing_form_type || "—"} · {c.annual_filing_date || "—"}</span>
          {c.sec_filing_url && (
            <a href={c.sec_filing_url} target="_blank" rel="noreferrer" className="text-accent2 hover:underline ml-auto">SEC EDGAR →</a>
          )}
        </section>
      </div>

      <EvidenceDrawer ticker={t} open={evidenceOpen} onClose={() => setEvidenceOpen(false)} />
    </div>
  );
}

function InsightFrame({ reviewed, children }: { reviewed: boolean; children: ReactNode }) {
  return reviewed ? <>{children}</> : <details className="text-sm text-dim"><summary className="cursor-pointer">Legacy model summary · Not revalidated by the company-evidence pass</summary>{children}</details>;
}

function HeroStat({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="card !rounded-xl px-4 py-2 bg-panel/50 text-right min-w-[110px]">
      <div className="text-[11px] text-dim">{label}</div>
      <div className="text-lg font-bold" style={color ? { color } : undefined}>{value}</div>
    </div>
  );
}
function DocIcon() {
  return (<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6" /></svg>);
}
function SparkIcon() {
  return (<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#38e8ff" strokeWidth="2"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M18.4 5.6l-2.8 2.8M8.4 15.6l-2.8 2.8" /></svg>);
}
