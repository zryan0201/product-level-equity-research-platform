import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import type { Comparable } from "../api/types";
import { hexAlpha } from "../lib/format";

const PEER_PALETTE = [
  "#ffb454", "#ff7ad5", "#5b8cff", "#3ddc97", "#c2a3ff", "#ff5d7a", "#7effc2", "#ffd86b",
];
function peerColor(ticker: string): string {
  let h = 0;
  for (let i = 0; i < ticker.length; i++) h = (h * 31 + ticker.charCodeAt(i)) >>> 0;
  return PEER_PALETTE[h % PEER_PALETTE.length];
}

interface Props {
  ticker: string;
  matches: Comparable[];
  height?: number;
  onPickCompany: (t: string) => void;
}

export default function ProductConstellation({ ticker, matches, height = 380, onPickCompany }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const fgRef = useRef<any>(null);
  const [w, setW] = useState(700);
  const [hover, setHover] = useState<string | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  const data = useMemo(() => {
    // dedupe (anchor, peerTicker, peerProduct) keeping the best score
    const best = new Map<string, Comparable>();
    for (const m of matches) {
      const k = `${m.anchor_product}|${m.peer_ticker}|${m.peer_product}`;
      const cur = best.get(k);
      if (!cur || m.score > cur.score) best.set(k, m);
    }
    const top = [...best.values()].sort((a, b) => b.score - a.score).slice(0, 44);

    const nodes = new Map<string, any>();
    const links: any[] = [];
    for (const m of top) {
      const aid = `A·${m.anchor_product}`;
      const pid = `${m.peer_ticker}·${m.peer_product}`;
      if (!nodes.has(aid))
        nodes.set(aid, { id: aid, label: m.anchor_product, kind: "anchor", color: "#38e8ff" });
      if (!nodes.has(pid))
        nodes.set(pid, {
          id: pid,
          label: m.peer_product,
          kind: "peer",
          ticker: m.peer_ticker,
          color: peerColor(m.peer_ticker),
        });
      links.push({ source: aid, target: pid, score: m.score });
    }
    return { nodes: [...nodes.values()], links };
  }, [matches]);

  useEffect(() => {
    const t = setTimeout(() => fgRef.current?.zoomToFit?.(500, 50), 400);
    return () => clearTimeout(t);
  }, [data]);

  if (data.nodes.length === 0) {
    return (
      <div className="h-[200px] flex items-center justify-center text-sm text-faint text-center px-6">
        No product-to-product matches mapped for {ticker} yet — its products didn’t link to named
        products at other companies in the current extraction.
      </div>
    );
  }

  return (
    <div ref={wrapRef} style={{ height }} className="relative w-full">
      <ForceGraph2D
        ref={fgRef}
        width={w}
        height={height}
        graphData={data}
        backgroundColor="rgba(0,0,0,0)"
        cooldownTicks={120}
        nodeLabel={() => ""}
        linkColor={(l: any) => hexAlpha("#7c5cff", 0.25 + (l.score - 0.8) * 2)}
        linkWidth={(l: any) => 0.6 + (l.score - 0.8) * 6}
        onNodeHover={(n: any) => setHover(n?.id ?? null)}
        onNodeClick={(n: any) => n.kind === "peer" && onPickCompany(n.ticker)}
        nodeCanvasObject={(node: any, ctx: CanvasRenderingContext2D, scale: number) => {
          const r = node.kind === "anchor" ? 5 : 4;
          const isHover = hover === node.id;
          ctx.save();
          if (isHover) {
            ctx.shadowColor = node.color;
            ctx.shadowBlur = 14;
          }
          ctx.beginPath();
          ctx.arc(node.x, node.y, r, 0, Math.PI * 2);
          ctx.fillStyle = node.color;
          ctx.fill();
          ctx.shadowBlur = 0;
          const fs = Math.max(8, 10 / scale);
          ctx.font = `${node.kind === "anchor" ? "600 " : ""}${fs}px Inter, sans-serif`;
          ctx.fillStyle = hexAlpha("#e8ecff", isHover ? 1 : 0.82);
          ctx.textAlign = "center";
          const label = node.kind === "peer" ? `${node.label}` : node.label;
          ctx.fillText(truncate(label, 22), node.x, node.y + r + fs + 1);
          if (node.kind === "peer") {
            ctx.fillStyle = hexAlpha(node.color, 0.9);
            ctx.font = `${Math.max(7, 8 / scale)}px ui-monospace, monospace`;
            ctx.fillText(node.ticker, node.x, node.y - r - 3);
          }
          ctx.restore();
        }}
        nodePointerAreaPaint={(node: any, color: string, ctx: CanvasRenderingContext2D) => {
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(node.x, node.y, 7, 0, Math.PI * 2);
          ctx.fill();
        }}
      />
      <div className="pointer-events-none absolute left-3 top-3 text-[11px] text-faint">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2 w-2 rounded-full" style={{ background: "#38e8ff" }} />
          {ticker} products
        </span>
        <span className="ml-3">other dots = competitor products · click to open that company</span>
      </div>
    </div>
  );
}

function truncate(s: string, n: number): string {
  return s.length > n ? s.slice(0, n - 1) + "…" : s;
}
