import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Database, GitCompareArrows, Layers3, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { GraphResponse, Subsector } from "../api/types";
import type { QuarterlyCoverage } from "../api/quarterly-filings";
import LoadingHint from "../components/LoadingHint";
import ResearchLayers from "../components/ResearchLayers";
import { ProductSearch } from "../components/CommandPalette";
import { MarketStatus } from "../components/MarketFeed";
import { pct, pctColor } from "../lib/format";
import "./home.css";

const GalaxyGraph = lazy(() => import("../components/GalaxyGraph"));

type Mode = { kind: "top"; n: number } | { kind: "sub"; code: string };

const examples = [
  { ticker:"PLTR", id:"aip", name:"Palantir AIP", topic:"Compare with peers", view:"compare", Icon:GitCompareArrows },
  { ticker:"MSFT", id:"azure_platform", name:"Microsoft Azure", topic:"Understand revenue", view:"revenue", Icon:Layers3 },
  { ticker:"NVDA", id:"blackwell_platform", name:"NVIDIA Blackwell", topic:"Trace source evidence", view:"evidence", Icon:ShieldCheck },
] as const;

export default function HomePage() {
  const navigate = useNavigate();
  const [subsectors, setSubsectors] = useState<Subsector[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "top", n: 50 });
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [leaders, setLeaders] = useState<Awaited<ReturnType<typeof api.leaders>>["leaders"] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const mapHeading = useRef<HTMLDivElement>(null);
  const [exploring, setExploring] = useState(false);
  const [release, setRelease] = useState<QuarterlyCoverage>();

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    api.quarterlyCoverage(controller.signal).then((r) => {
      if (active) setRelease(r);
    }).catch(() => {});
    return () => { active = false; controller.abort(); };
  }, []);

  useEffect(() => {
    if (!("IntersectionObserver" in window)) {setExploring(true); return;}
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setExploring(true);
        observer.disconnect();
      }
    }, {rootMargin:"150px"});
    observer.observe(mapHeading.current!);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!exploring) return;
    let active = true;
    api.subsectors().then((r) => {
      if (active) setSubsectors(r.subsectors.filter((s) => s.code !== "OUT_OF_SCOPE" && s.company_count >= 5));
    }).catch(() => {});
    api.leaders({ metric: "yoy_pct", limit: 12 }).then((r) => {
      if (active) setLeaders(r.leaders);
    }).catch(() => { if (active) setLeaders([]); });
    return () => { active = false; };
  }, [attempt, exploring]);

  useEffect(() => {
    if (!exploring) return;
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
  }, [mode, attempt, exploring]);

  return (
    <div className="home-shell">
      <section className="research-entry" aria-labelledby="research-entry-title">
        <div className="research-entry-main animate-floatup">
          <p className="home-kicker"><span/> Product-level equity research</p>
          <h1 id="research-entry-title">Start with what<br/> companies <em>build.</em></h1>
          <p className="research-entry-copy">Compare products, unpack revenue, and trace each claim back to its source.</p>
          <ProductSearch/>
          <Link className="compare-start" to="/research/PLTR?view=compare&offering=PLTR%3Aaip#comparison">
            <GitCompareArrows size={18}/><strong>Compare products</strong>
            <span>PLTR · AIP vs. Microsoft Foundry</span><ArrowUpRight size={16}/>
          </Link>
          <Link className="discovery-start" to="/research/CIEN?agent=online">
            <span>Discover online</span> Who competes with Blue Planet? <ArrowUpRight size={14}/>
          </Link>
          <MarketStatus/>
          <p className="research-entry-status"><Database size={14}/>{release
            ? <span><strong>{release.quarter.replace("Q", " Q")} baseline</strong> · {release.counts.verified ?? 0}/{release.companies} with quarterly revenue · No live prices</span>
            : "Technology snapshot · No live prices"}</p>
        </div>
        <ResearchLayers/>
      </section>
      <section aria-labelledby="cases-title">
        <h2 className="home-label" id="cases-title">Guided research</h2>
        <div className="research-entry-cases">
          {examples.map(({ticker,id,name,topic,view,Icon}) =>
            <Link key={ticker} to={`/research/${ticker}?view=${view}&offering=${ticker}%3A${id}`} className="research-entry-case">
              <span className="case-icon"><Icon size={21}/></span>
              <span><strong>{name}</strong><small>{topic}</small></span>
              <ArrowUpRight size={17} aria-hidden="true"/>
            </Link>)}
        </div>
      </section>
      <div className="map-heading" ref={mapHeading}>
        <h2 id="galaxy-title">Technology Galaxy</h2>
        <select aria-label="Company map universe" value={mode.kind==="top" ? "" : mode.code}
          onChange={e=>setMode(e.target.value ? {kind:"sub", code:e.target.value} : {kind:"top", n:50})}>
          <option value="">Top 50 by market cap</option>
          {subsectors.map(s=><option key={s.code} value={s.code}>{s.label} ({s.company_count})</option>)}
        </select>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-5">
        <div className="card p-3 min-w-0">
          <div className="relative rounded-xl overflow-hidden bg-void/60 border border-edge/60">
            {loading && <Centered><LoadingHint label="Preparing company map…" /></Centered>}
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
              <Legend swatch="#639ee7" label="model candidate" />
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
