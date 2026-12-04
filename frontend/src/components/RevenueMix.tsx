import { useMemo, useState } from "react";
import type { CompanyProfile, RevenueSource, Comparable, SegmentSeries } from "../api/types";
import { money } from "../lib/format";
import RevenueChart from "./RevenueChart";

const SEG_COLORS = ["#5b8cff", "#3ddc97", "#ffb454", "#ff5d7a", "#a78bfa", "#38e8ff", "#ff7ad5", "#7effc2"];

const STOP = new Set([
  "and", "the", "for", "with", "our", "other", "offerings", "general", "review", "inc",
  "revenue", "products", "product", "services", "solutions", "no", "source", "not",
  "applicable", "disclosed", "separate", "segment", "platform", "platforms",
]);
function tokens(s: string | null | undefined): Set<string> {
  if (!s) return new Set();
  return new Set(s.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length >= 4 && !STOP.has(w)));
}
function overlap(a: Set<string>, b: Set<string>): boolean {
  for (const x of a) if (b.has(x)) return true;
  return false;
}
function tierLabel(t: string | null): { txt: string; core: boolean } {
  const s = (t || "").toLowerCase();
  if (s.includes("core")) return { txt: "CORE PEER", core: true };
  if (s.includes("partial")) return { txt: "PARTIAL PEER", core: false };
  if (s.includes("adjacent")) return { txt: "ADJACENT", core: false };
  return { txt: (t || "PEER").replace(/_/g, " ").toUpperCase(), core: false };
}

interface Props {
  sources: RevenueSource[];
  matches: Comparable[];
  segments?: SegmentSeries[];
  secCik?: number | null;
  breakdownSource?: string | null;
  breakdownCurrency?: string;
  marketQuality?: CompanyProfile["market_revenue_quality"];
  onPickCompany: (t: string) => void;
}

export default function RevenueMix({ sources, matches, segments = [], secCik, breakdownSource, breakdownCurrency = "USD", marketQuality, onPickCompany }: Props) {
  const [open, setOpen] = useState<number | null>(0);
  const total = useMemo(
    () => sources.reduce((s, r) => s + (r.revenue_usd_millions || 0), 0),
    [sources]
  );
  const sec = breakdownSource?.startsWith("market_platform") ?? false;
  const secLatestQ = breakdownSource === "market_platform_latest_quarter";
  const fxConverted = sec && breakdownCurrency !== "USD";
  const listedShares = sec && marketQuality?.share_basis === "listed_segments_only";
  const held = marketQuality?.excluded_periods.length ?? 0;

  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
        <div className="text-[11px] uppercase tracking-wider text-faint flex flex-wrap items-center gap-2 min-w-0">
          Revenue breakdown
          {sec && (
            <span className="chip !py-0 !text-[10px] !border-good/50 !text-good normal-case tracking-normal"
              title={secLatestQ
                ? "Filing-based segment amounts from the latest usable quarter"
                : "Filing-based segment amounts from four consecutive, comparable quarters"}>
              {secLatestQ ? "Filing-based · latest usable quarter" : "Filing-based · TTM"}
            </span>
          )}
          {sec && marketQuality?.period_end && <span>Ended {marketQuality.period_end}</span>}
          {fxConverted && (
            <span className="chip !py-0 !text-[10px] !border-accent2/50 !text-accent2 normal-case tracking-normal"
              title={`Filed in ${breakdownCurrency}; converted to USD at the quarterly-average exchange rate (Yahoo Finance). Shares are currency-neutral; USD totals are approximate.`}>
              {breakdownCurrency}→USD @ quarterly avg
            </span>
          )}
        </div>
        {total > 0 && <div className="text-sm text-dim" title="Sum of listed categories; not necessarily an exhaustive, non-overlapping company total.">Listed amounts · <span className="text-ink font-semibold">{money(total * 1e6)}</span></div>}
      </div>
      {listedShares && <p className="text-xs text-dim mt-2">Percentages are shares of the listed segments, not of company revenue.</p>}
      {held > 0 && <p className="text-xs text-warn mt-2">Excluded {held} market breakdown period{held === 1 ? "" : "s"} pending data review.</p>}
      {sources.length === 0 && <p className="text-sm text-dim mt-2">No usable revenue breakdown is available in this snapshot.</p>}

      {/* stacked total bar */}
      <div className="flex h-2.5 rounded-full overflow-hidden bg-panel2 my-3">
        {sources.map((s, i) => (
          <div key={s.id} title={s.name}
            style={{ width: `${(listedShares ? s.share_of_disclosed_pct : s.percent) ?? 0}%`, background: SEG_COLORS[i % SEG_COLORS.length] }} />
        ))}
      </div>

      <div className="divide-y divide-edge/40">
        {sources.map((s, i) => (
          <SegmentRow
            key={s.id} source={s} share={listedShares ? s.share_of_disclosed_pct : s.percent} color={SEG_COLORS[i % SEG_COLORS.length]}
            matches={matches}
            series={segments.find((g) => g.name.toLowerCase() === s.name.toLowerCase()) ?? null}
            secCik={secCik ?? null}
            isOpen={open === i} onToggle={() => setOpen(open === i ? null : i)} onPickCompany={onPickCompany}
          />
        ))}
      </div>
    </section>
  );
}

function SegmentRow({
  source, share, color, matches, series, secCik, isOpen, onToggle, onPickCompany,
}: {
  source: RevenueSource; share: number | null; color: string; matches: Comparable[];
  series: SegmentSeries | null; secCik: number | null;
  isOpen: boolean; onToggle: () => void; onPickCompany: (t: string) => void;
}) {
  const segTok = useMemo(() => new Set([...tokens(source.name), ...tokens(source.products)]), [source]);
  // Allocations and company-level forecasts are not segment observations.
  const verifiedPoints = useMemo(() => series?.breakdown_type === "market_platform" && series.unit === "usd_millions"
    ? series.quarterly.filter(q => ["disclosed", "reported", "derived"].includes(q.method ?? "") &&
        q.source_accession && Number.isFinite(q.revenue) && q.revenue >= 0) : [], [series]);
  const real = verifiedPoints.length ? series : null;
  const segCurrency = real?.currency && real.currency !== "USD" ? real.currency : null;
  const segHistory = useMemo(
    () => verifiedPoints.map(q => ({ period_end: q.period_end, revenue: q.revenue * 1e6 })),
    [verifiedPoints]
  );
  const derivedN = verifiedPoints.filter(q => q.method === "derived").length;
  const latestAccession = real
    ? [...verifiedPoints].reverse().find(q => q.source_accession)?.source_accession ?? null
    : null;
  const edgarUrl =
    latestAccession && secCik
      ? `https://www.sec.gov/Archives/edgar/data/${secCik}/${latestAccession.replace(/-/g, "")}/`
      : null;

  const segMatches = useMemo(() => {
    const best = new Map<string, Comparable>();
    for (const m of matches) {
      if (m.tier === "reject") continue;
      const k = `${m.peer_ticker}|${m.peer_product}`;
      const cur = best.get(k);
      if (!cur || m.score > cur.score) best.set(k, m);
    }
    const uniq = [...best.values()];
    const rel = uniq.filter((m) => overlap(tokens(m.anchor_product), segTok));
    return rel.sort((a, b) => b.score - a.score).slice(0, 8);
  }, [matches, segTok]);

  return (
    <div className={isOpen ? "bg-panel2/40 -mx-2 px-2 rounded-xl" : ""}>
      <button onClick={onToggle} className="w-full py-3 text-left group">
        <div className="flex items-center justify-between text-sm mb-1.5">
          <span className="flex items-center gap-2 font-medium min-w-0">
            <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ background: color }} />
            <span className="truncate">{source.name}</span>
          </span>
          <span className="text-dim shrink-0 tabular-nums">
            {source.revenue_usd_millions != null && <span className="text-ink">{money(source.revenue_usd_millions * 1e6)}</span>}
            <span className="text-faint"> · {share != null ? share.toFixed(1) + "%" : "—"}</span>
          </span>
        </div>
        <div className="h-2 rounded-full bg-panel2 overflow-hidden">
          <div className="h-full rounded-full transition-all" style={{ width: `${Math.min(100, share ?? 0)}%`, background: color }} />
        </div>
        {!isOpen && (
          <span className="text-xs text-accent2/80 group-hover:text-accent2 transition mt-1.5 inline-block">find peers →</span>
        )}
      </button>

      {isOpen && (
        <div className="pb-4 pt-1 animate-floatup">
          {/* Historical observations only; missing segment periods stay missing. */}
          <div className="rounded-xl bg-[#070912]/50 border border-edge/60 p-3 mb-4">
            <div className="text-[11px] uppercase tracking-wider text-faint mb-1 flex items-center gap-2">
              Quarterly revenue history
              {real ? (
                <span className="chip !py-0 !text-[10px] !border-good/50 !text-good normal-case tracking-normal"
                  title={derivedN > 0
                    ? `Verbatim from SEC filings; ${derivedN} fiscal-Q4 point${derivedN > 1 ? "s" : ""} derived as annual − 9-month (both from filings)`
                    : "Verbatim from SEC 10-Q/10-K segment disclosures"}>
                  SEC quarterly{derivedN > 0 ? ` · ${derivedN} derived Q4` : ""}
                </span>
              ) : null}
              {segCurrency && (
                <span className="chip !py-0 !text-[10px] !border-accent2/50 !text-accent2 normal-case tracking-normal"
                  title={`Segment revenue filed in ${segCurrency}; each quarter converted to USD at that quarter's average ${segCurrency}/USD rate.`}>
                  {segCurrency}→USD
                </span>
              )}
              {edgarUrl && (
                <a href={edgarUrl} target="_blank" rel="noreferrer"
                  className="ml-auto normal-case tracking-normal text-accent2 hover:underline">
                  source filing ↗
                </a>
              )}
            </div>
            <RevenueChart
              history={segHistory}
              forecastPct={null}
              matchedTo={source.name}
              note={real
                ? `${source.name}: source-backed quarterly revenue${derivedN > 0 ? ` (${derivedN} Q4 point${derivedN > 1 ? "s" : ""} derived as annual − 9M)` : ""}. Missing periods are not filled; no segment forecast is applied.`
                : "No verified segment quarterly history is available in this snapshot. Company revenue and forecasts are not substituted."}
            />
          </div>

          {/* comparable companies for this segment */}
          <div className="text-[11px] uppercase tracking-wider text-faint mb-2 flex items-center gap-2">
            Segment comparable candidates
            <span className="normal-case text-faint/70">· keyword association, not verified product equivalence</span>
          </div>
          {segMatches.length === 0 ? (
            <div className="text-sm text-faint">No product-level matches mapped for this segment.</div>
          ) : (
            <div className="space-y-2.5">
              {segMatches.map((m, i) => <CompareCard key={i} m={m} onPick={onPickCompany} />)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function CompareCard({ m, onPick }: { m: Comparable; onPick: (t: string) => void }) {
  const tl = tierLabel(m.tier);
  const initials = (m.peer_name || m.peer_ticker).split(/\s+/).slice(0, 2).map((x) => x[0]).join("").toUpperCase();
  return (
    <button onClick={() => onPick(m.peer_ticker)} className="w-full text-left card !rounded-xl bg-panel/40 px-4 py-3 hover:border-accent/50 transition">
      <div className="flex items-center gap-3">
        <span className="h-9 w-9 rounded-lg bg-panel2 border border-edge grid place-items-center text-[11px] font-semibold text-dim shrink-0">{initials}</span>
        <div className="min-w-0 flex-1">
          <div className="font-semibold truncate">{m.peer_name || m.peer_ticker}</div>
          <div className="text-xs text-dim truncate">
            <span className="font-mono text-accent2">{m.peer_ticker}</span>
            {m.peer_subsector_label && <> · {m.peer_subsector_label}</>}
            {m.peer_market_cap != null && <> · {money(m.peer_market_cap)}</>}
          </div>
        </div>
        <span className={`chip !py-0 text-[10px] shrink-0 ${tl.core ? "!border-good/50 !text-good" : "!border-warn/50 !text-warn"}`}>{tl.txt}</span>
      </div>
      <div className="mt-2.5">
        <div className="flex justify-between text-[11px] text-faint mb-1">
          <span>Match score</span>
          <span style={{ color: tl.core ? "#3ddc97" : "#ffb454" }} className="font-semibold">{m.score.toFixed(2)}</span>
        </div>
        <div className="h-1.5 rounded-full bg-panel2 overflow-hidden">
          <div className="h-full rounded-full" style={{ width: `${Math.min(100, m.score * 100)}%`, background: tl.core ? "#3ddc97" : "#ffb454" }} />
        </div>
      </div>
      <div className="mt-2 text-xs text-dim">
        {m.description || (<><span className="text-faint">matchup:</span> {m.anchor_product} <span className="text-faint">↔</span> {m.peer_product}</>)}
      </div>
    </button>
  );
}
