import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Database, GitCompareArrows, Layers3, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { QuarterlyCoverage } from "../api/quarterly-filings";
import ResearchLayers from "../components/ResearchLayers";
import { ProductSearch } from "../components/CommandPalette";
import { MarketStatus } from "../components/MarketFeed";
import { pct, pctColor } from "../lib/format";
import "./home.css";

const examples = [
  { ticker:"PLTR", id:"aip", name:"Palantir AIP", topic:"Compare with peers", view:"compare", Icon:GitCompareArrows },
  { ticker:"MSFT", id:"azure_platform", name:"Microsoft Azure", topic:"Understand revenue", view:"revenue", Icon:Layers3 },
  { ticker:"NVDA", id:"blackwell_platform", name:"NVIDIA Blackwell", topic:"Trace source evidence", view:"evidence", Icon:ShieldCheck },
] as const;

export default function HomePage() {
  const navigate = useNavigate();
  const [leaders, setLeaders] = useState<Awaited<ReturnType<typeof api.leaders>>["leaders"] | null>(null);
  const [showLeaders, setShowLeaders] = useState(false);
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
    if (!showLeaders || leaders) return;
    let active = true;
    api.leaders({ metric: "yoy_pct", limit: 12 }).then((r) => {
      if (active) setLeaders(r.leaders);
    }).catch(() => { if (active) setLeaders([]); });
    return () => { active = false; };
  }, [showLeaders, leaders]);

  return (
    <div className="home-shell">
      <section className="research-entry" aria-labelledby="research-entry-title">
        <div className="research-entry-main animate-floatup">
          <p className="home-kicker"><span/> Product-level equity research</p>
          <h1 id="research-entry-title">Start with what<br/> companies <em>build.</em></h1>
          <p className="research-entry-copy">Compare products, unpack revenue, and trace each claim back to its source.</p>
          <ProductSearch/>
          <Link className="compare-start" to="/research/CIEN?scope=company&view=compare&comparison=similarity&product=wavelogic#comparison">
            <GitCompareArrows size={18}/><strong>Compare products</strong>
            <span>CIEN · WaveLogic 6 Extreme · Set your criteria</span><ArrowUpRight size={16}/>
          </Link>
          <Link className="discovery-start" to="/research/CIEN?agent=online">
            <span>Discover online</span> Who competes with Blue Planet? <ArrowUpRight size={14}/>
          </Link>
          <Link className="discovery-start" to="/research/MSFT?scope=company&agent=products&product=blobs">
            <span>Web products</span> Compare Azure Blob Storage <ArrowUpRight size={14}/>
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
      <details className="mt-8 border-t border-edge pt-4" onToggle={event=>setShowLeaders(event.currentTarget.open)}>
        <summary className="cursor-pointer text-sm text-dim mb-3">Growth leaders · Revenue YoY</summary>
          <p className="text-xs text-faint mb-3">
            Historical snapshot. Near-zero-base micro-caps excluded.
          </p>
          <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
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
      </details>
    </div>
  );
}
