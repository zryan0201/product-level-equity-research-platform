import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import type { GraphResponse, GraphNode } from "../api/types";
import { subColor, hexAlpha } from "../lib/format";

interface Props {
  data: GraphResponse;
  centerTicker?: string;
  height?: number;
  onPick: (ticker: string) => void;
}

function radius(mktcap: number | null): number {
  // power scale keeps real size contrast: $4.7T ≈ 27px vs $50B ≈ 10px vs $1B ≈ 5px
  const b = (mktcap ?? 0) / 1e9;
  const r = 3 + 2.2 * Math.pow(b, 0.28);
  return Math.max(3, Math.min(28, r));
}

export default function GalaxyGraph({ data, centerTicker, height = 560, onPick }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const fgRef = useRef<any>(null);
  const [interactive, setInteractive] = useState(false);
  const [w, setW] = useState(800);
  const [hover, setHover] = useState<string | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  const graphData = useMemo(
    () => ({
      nodes: data.nodes.map((n) => ({ ...n, id: n.ticker })),
      links: data.edges.map((e) => ({ ...e })),
    }),
    [data]
  );

  // always label the biggest companies, whatever the zoom level
  const bigTickers = useMemo(() => {
    return new Set(
      [...data.nodes]
        .sort((a, b) => (b.market_cap_usd ?? 0) - (a.market_cap_usd ?? 0))
        .slice(0, 12)
        .map((n) => n.ticker)
    );
  }, [data]);

  // adjacency for hover highlight
  const adj = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of data.edges) {
      if (!m.has(e.source)) m.set(e.source, new Set());
      if (!m.has(e.target)) m.set(e.target, new Set());
      m.get(e.source)!.add(e.target);
      m.get(e.target)!.add(e.source);
    }
    return m;
  }, [data]);

  // gentler repulsion so edge-less nodes don't get flung far out
  useEffect(() => {
    const fg = fgRef.current;
    if (!fg) return;
    fg.d3Force("charge")?.strength(-38).distanceMax(220);
    fg.d3Force("link")?.distance(46);
  }, [graphData]);

  return (
    <div ref={wrapRef} style={{ height }} className="relative w-full">
      <ForceGraph2D
        ref={fgRef}
        width={w}
        enableZoomInteraction={interactive}
        enablePanInteraction={interactive}
        enableNodeDrag={interactive}
        height={height}
        graphData={graphData}
        backgroundColor="rgba(0,0,0,0)"
        warmupTicks={120}
        cooldownTicks={0}
        onEngineStop={() => fgRef.current?.zoomToFit?.(400, 48)}
        d3VelocityDecay={0.35}
        nodeLabel={() => ""}
        onNodeClick={(n: any) => onPick(n.ticker)}
        onNodeHover={(n: any) => setHover(n?.ticker ?? null)}
        linkColor={(l: any) => {
          const active =
            hover && (l.source.id === hover || l.target.id === hover || l.source === hover || l.target === hover);
          if (l.human_validated) return hexAlpha("#38e8ff", active ? 0.9 : 0.4);
          return hexAlpha("#639ee7", active ? 0.7 : 0.14 + l.strength * 0.12);
        }}
        linkWidth={(l: any) => {
          const active =
            hover && (l.source.id === hover || l.target.id === hover || l.source === hover || l.target === hover);
          return (l.human_validated ? 1.4 : 0.7) + l.strength * 1.6 + (active ? 1.4 : 0);
        }}
        nodeCanvasObject={(node: any, ctx: CanvasRenderingContext2D, scale: number) => {
          const n = node as GraphNode & { x: number; y: number };
          const color = subColor(n.primary_subsector_code);
          const r = radius(n.market_cap_usd);
          const isCenter = centerTicker && n.ticker === centerTicker;
          const isHover = hover === n.ticker;
          const dim = hover && !isHover && !(adj.get(hover)?.has(n.ticker));

          // growth halo
          const g = n.revenue_yoy_pct ?? 0;
          const glow = Math.max(0, Math.min(24, g / 3.5));
          ctx.save();
          ctx.globalAlpha = dim ? 0.25 : 1;
          if (glow > 0 || isCenter || isHover) {
            ctx.shadowColor = color;
            ctx.shadowBlur = (isCenter || isHover ? 18 : 0) + glow;
          }
          ctx.beginPath();
          ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
          ctx.fillStyle = color;
          ctx.fill();
          ctx.shadowBlur = 0;
          // core highlight
          ctx.beginPath();
          ctx.arc(n.x - r * 0.3, n.y - r * 0.3, r * 0.4, 0, Math.PI * 2);
          ctx.fillStyle = hexAlpha("#ffffff", 0.35);
          ctx.fill();
          if (isCenter || isHover) {
            ctx.beginPath();
            ctx.arc(n.x, n.y, r + 3, 0, Math.PI * 2);
            ctx.strokeStyle = hexAlpha("#ffffff", 0.7);
            ctx.lineWidth = 1.2 / scale;
            ctx.stroke();
          }
          // labels: always for the 12 largest caps, plus big/zoomed/hovered nodes
          const labeled = bigTickers.has(n.ticker) || r > 11 || scale > 2.2 || isHover || isCenter;
          if (!dim && labeled) {
            const fs = Math.max(9, 11 / scale);
            ctx.font = `${bigTickers.has(n.ticker) ? "600 " : ""}${fs}px Inter, sans-serif`;
            ctx.fillStyle = hexAlpha("#e8ecff", isHover || isCenter || bigTickers.has(n.ticker) ? 1 : 0.8);
            ctx.textAlign = "center";
            ctx.fillText(n.ticker, n.x, n.y + r + fs + 1);
          }
          ctx.restore();
        }}
        nodePointerAreaPaint={(node: any, color: string, ctx: CanvasRenderingContext2D) => {
          const n = node as GraphNode & { x: number; y: number };
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(n.x, n.y, radius(n.market_cap_usd) + 3, 0, Math.PI * 2);
          ctx.fill();
        }}
      />
      <button type="button" aria-pressed={interactive} className="absolute top-3 right-3 rounded-lg border border-edge bg-panel px-3 py-2 text-xs text-dim hover:text-ink"
        onClick={() => {
          if (interactive) fgRef.current?.zoomToFit?.(250, 48);
          setInteractive(!interactive);
        }}>{interactive ? "Reset & exit" : "Pan & zoom"}</button>
      {hover && <HoverCard node={data.nodes.find((n) => n.ticker === hover)!} />}
    </div>
  );
}

function HoverCard({ node }: { node: GraphNode }) {
  if (!node) return null;
  return (
    <div className="pointer-events-none absolute left-3 top-3 card px-3 py-2 text-xs max-w-[240px]">
      <div className="font-semibold text-sm flex items-center gap-2">
        <span className="h-2 w-2 rounded-full" style={{ background: subColor(node.primary_subsector_code) }} />
        {node.ticker}
      </div>
      <div className="text-dim truncate">{node.name}</div>
      <div className="mt-1 text-faint">{node.subsector_label}</div>
      <div className="mt-1">
        growth{" "}
        <span style={{ color: (node.revenue_yoy_pct ?? 0) >= 0 ? "#3ddc97" : "#ff5d7a" }}>
          {node.revenue_yoy_pct == null ? "n/a" : `${node.revenue_yoy_pct > 0 ? "+" : ""}${node.revenue_yoy_pct}%`}
        </span>
      </div>
      <div className="mt-1 text-faint">click to open →</div>
    </div>
  );
}
