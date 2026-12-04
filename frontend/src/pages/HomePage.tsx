import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { GraphResponse, Subsector } from "../api/types";
import GalaxyGraph from "../components/GalaxyGraph";
import LoadingHint from "../components/LoadingHint";
import { pct, pctColor, subColor } from "../lib/format";

type Mode = { kind: "top"; n: number } | { kind: "sub"; code: string };

export default function HomePage({ onSearch }: { onSearch: () => void }) {
  const navigate = useNavigate();
  const [subsectors, setSubsectors] = useState<Subsector[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "top", n: 50 });
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [leaders, setLeaders] = useState<any[]>([]);

  useEffect(() => {
    api.subsectors().then((r) =>
      setSubsectors(r.subsectors.filter((s) => s.code !== "OUT_OF_SCOPE" && s.company_count >= 5))
    );
    api.leaders({ metric: "yoy_pct", limit: 12 }).then((r) => setLeaders(r.leaders)).catch(() => {});
  }, []);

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
        // backend may not have the ?top= mode deployed yet → fall back to a subsector
        if (mode.kind === "top") {
          setMode({ kind: "sub", code: "10102010" });
        } else {
          setErr(String(e.message || e));
        }
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [mode]);

  return (
    <div className="mx-auto max-w-[1400px] px-5 py-7">
      <section className="mb-6 animate-floatup">
        <h1 className="text-3xl sm:text-[40px] font-bold tracking-tight leading-[1.1]">
          The Technology universe,{" "}
          <span className="bg-gradient-to-r from-accent2 to-accent bg-clip-text text-transparent">
            mapped by what companies build
          </span>
        </h1>
        <p className="mt-2 max-w-2xl text-dim">
          Each star is a company — sized by market cap, colored by subsector, glowing by revenue
          growth. Lines are product-level + peer similarity. Click a star to travel in.
        </p>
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
            {err && <Centered>Couldn’t load the graph. {err}</Centered>}
            {!loading && !err && graph && (
              <GalaxyGraph data={graph} onPick={(t) => navigate(`/company/${t}`)} height={580} />
            )}
          </div>

          <div className="flex items-center justify-between px-1 pt-3 text-xs text-faint">
            <span>{graph ? `${graph.node_count} companies · ${graph.edge_count} links` : ""}</span>
            <span className="flex items-center gap-3">
              <Legend swatch="#38e8ff" label="human-validated" />
              <Legend swatch="#7c5cff" label="model link" />
              <span>halo = growth</span>
            </span>
          </div>
        </div>

        <aside className="card p-4 h-fit">
          <div className="flex items-center justify-between mb-1">
            <h2 className="font-semibold">Fastest growing</h2>
            <span className="chip !py-0">TTM YoY</span>
          </div>
          <p className="text-xs text-faint mb-3">
            Near-zero-base micro-caps excluded. Baseline trend, not advice.
          </p>
          <ol className="space-y-1">
            {leaders.map((l, i) => (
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
            {leaders.length === 0 && <li className="text-sm text-faint px-2">Loading…</li>}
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
