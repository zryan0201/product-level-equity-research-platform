import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Search } from "lucide-react";
import { api } from "../api/client";
import type { GraphResponse, Subsector } from "../api/types";
import type { QuarterlyCoverage } from "../api/quarterly-filings";
import LoadingHint from "../components/LoadingHint";
import { pct, pctColor, subColor } from "../lib/format";
import "./home.css";

const GalaxyGraph = lazy(() => import("../components/GalaxyGraph"));

type Mode = { kind: "top"; n: number } | { kind: "sub"; code: string };

const examples = [
  { ticker: "PLTR", name: "Palantir", topic: "Compare AIP with a peer offering", view: "compare" },
  { ticker: "MSFT", name: "Microsoft", topic: "See what Azure revenue covers", view: "revenue" },
  { ticker: "NVDA", name: "NVIDIA", topic: "Trace Blackwell claims to evidence", view: "evidence" },
] as const;

export default function HomePage({ onSearch }: { onSearch: React.MouseEventHandler<HTMLButtonElement> }) {
  const navigate = useNavigate();
  const [subsectors, setSubsectors] = useState<Subsector[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "top", n: 50 });
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [leaders, setLeaders] = useState<Awaited<ReturnType<typeof api.leaders>>["leaders"] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [release, setRelease] = useState<QuarterlyCoverage>();

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    api.quarterlyCoverage(controller.signal).then((r) => {
      if (active) setRelease(r);
    }).catch(() => {});
    api.subsectors().then((r) => {
      if (active) setSubsectors(r.subsectors.filter((s) => s.code !== "OUT_OF_SCOPE" && s.company_count >= 5));
    }).catch(() => {});
    api.leaders({ metric: "yoy_pct", limit: 12 }).then((r) => {
      if (active) setLeaders(r.leaders);
    }).catch(() => { if (active) setLeaders([]); });
    return () => { active = false; controller.abort(); };
  }, [attempt]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setErr(null);
    const req =
      mode.kind === "top"
        ? api.graph({ top: mode.n, max_edges: 500, min_strength: 0.4 })
        : api.graph({ subsector: mode.code, max_edges: 600, min_strength: 0.45 });
    req
      .then((g) => !cancelled && setGraph(g))
      .catch((e) => {
        if (cancelled) return;
        setGraph(null);
        setErr(e instanceof Error ? e.message : "Unknown error");
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [mode, attempt]);

  return (
    <div className="mx-auto max-w-[1400px] px-5 py-7">
      <section className="research-entry animate-floatup" aria-labelledby="research-entry-title">
        <div className="research-entry-main">
          <p className="research-entry-label"><span /> Product-level equity research</p>
          <h1 id="research-entry-title">Start with what<br className="hidden sm:inline"/> companies <em>build.</em></h1>
          <p className="research-entry-copy">Find the product, see what competes with it, and check what the filings actually support.</p>
          <button type="button" className="research-entry-search" onClick={onSearch} aria-haspopup="dialog">
            <Search size={21} aria-hidden="true"/>
            <span>Search a company, ticker, or product</span>
            <kbd className="kbd hidden sm:inline">⌘ / Ctrl K</kbd>
          </button>
          <p className="research-entry-status">{release
            ? <><strong>{release.quarter.replace("Q", " Q")} SEC update</strong> · {(release.counts.verified ?? 0).toLocaleString("en-US")}/{release.companies.toLocaleString("en-US")} issuers verified · No live prices</>
            : "Technology snapshot · No live prices"}</p>
        </div>
        <div className="research-entry-cases">
          <h2>Start with a case</h2>
          {examples.map(({ ticker, name, topic, view }) => (
            <Link key={ticker} to={`/research/${ticker}?view=${view}`} className="research-entry-case">
              <span className="research-entry-ticker">{ticker}</span>
              <span><strong>{name}</strong><small>{topic}</small></span>
              <ArrowUpRight size={17} aria-hidden="true"/>
            </Link>
          ))}
        </div>
      </section>

      <section className="mb-4" aria-labelledby="galaxy-title">
        <h2 id="galaxy-title" className="text-xl font-semibold tracking-tight">Technology Galaxy</h2>
        <p className="mt-1 text-sm text-dim">Explore companies by subsector, product similarities, and historical peer signals.</p>
      </section>
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-5">
        <div className="card p-3 relative">
          <div className="flex items-center gap-2 flex-wrap px-1 pb-3">
            <button
              onClick={() => setMode({ kind: "top", n: 50 })}
              className={`chip transition ${
                mode.kind === "top" ? "!text-ink !border-accent2/70 !bg-accent2/15" : "hover:!text-ink"
              }`}
            >
              ★ Top 50 by market cap
            </button>
            <span className="w-px h-4 bg-edge mx-1" />
            {subsectors.map((s) => (
              <button
                key={s.code}
                onClick={() => setMode({ kind: "sub", code: s.code })}
                className={`chip transition ${
                  mode.kind === "sub" && mode.code === s.code
                    ? "!text-ink !border-accent/70 !bg-accent/15"
                    : "hover:!text-ink"
                }`}
              >
                <span className="h-2 w-2 rounded-full" style={{ background: subColor(s.code) }} />
                {s.label}
                <span className="text-faint">{s.company_count}</span>
              </button>
            ))}
          </div>

          <div className="relative rounded-xl overflow-hidden bg-[#070912]/60 border border-edge/60">
            {loading && <Centered><LoadingHint label="Charting the galaxy…" /></Centered>}
            {err && !loading && <Centered><div role="alert" className="space-y-3 p-6 text-center">
              <p>The company map is temporarily unavailable.</p>
              <button type="button" className="chip hover:text-ink" onClick={() => setAttempt((v) => v + 1)}>Retry map</button>
            </div></Centered>}
            {!loading && !err && graph && (
              <Suspense fallback={<Centered><LoadingHint label="Opening the galaxy…" /></Centered>}>
                <GalaxyGraph data={graph} onPick={(t) => navigate(`/company/${t}`)} height={580} />
              </Suspense>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 px-1 pt-3 text-xs text-faint">
            <span>{graph ? `${graph.node_count} companies · ${graph.edge_count} links` : ""}</span>
            <span className="flex items-center gap-3">
              <Legend swatch="#38e8ff" label="historical review" />
              <Legend swatch="#7c5cff" label="model candidate" />
              <span>halo = growth</span>
            </span>
          </div>
        </div>

        <aside className="card p-4 h-fit">
          <div className="flex items-center justify-between mb-1">
            <h2 className="font-semibold">Growth leaders</h2>
            <span className="chip !py-0">Revenue YoY</span>
          </div>
          <p className="text-xs text-faint mb-3">
            Historical snapshot. Near-zero-base micro-caps excluded.
          </p>
          <ol className="space-y-1">
            {leaders?.map((l, i) => (
              <li key={l.ticker + i}>
                <button
                  onClick={() => navigate(`/company/${l.ticker}`)}
                  className="w-full flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-panel2 transition text-left"
                >
                  <span className="w-5 text-right text-xs text-faint">{i + 1}</span>
                  <span className="min-w-0 flex-1">
                    <span className="font-mono text-sm text-accent2">{l.ticker}</span>
                    <span className="block truncate text-xs text-dim">{l.company_name}</span>
                  </span>
                  <span className="text-sm font-medium" style={{ color: pctColor(l.yoy_pct) }}>
                    {pct(l.yoy_pct)}
                  </span>
                </button>
              </li>
            ))}
            {!leaders ? <li className="text-sm text-faint px-2">Loading…</li>
              : !leaders.length && <li className="text-sm text-faint px-2">No growth leaders available.</li>}
          </ol>
          <button
            onClick={onSearch}
            className="mt-4 w-full rounded-xl border border-edge bg-panel/60 py-2 text-sm text-dim hover:text-ink hover:border-accent/50 transition"
          >
            Search any company → <span className="kbd ml-1">⌘K</span>
          </button>
        </aside>
      </div>
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return <div className="flex items-center justify-center h-[580px] text-sm text-dim">{children}</div>;
}
function Legend({ swatch, label }: { swatch: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="inline-block h-1.5 w-4 rounded-full" style={{ background: swatch }} />
      {label}
    </span>
  );
}
