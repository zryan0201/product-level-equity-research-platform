import { useEffect, useMemo, useRef, useState } from "react";
import { money } from "../lib/format";

export interface QPoint {
  period_end: string;
  revenue: number;
}

function qlabel(iso: string): string {
  return iso.slice(0, 7);
}
function addQuarters(iso: string, n: number): string {
  const d = new Date(iso);
  d.setMonth(d.getMonth() + 3 * n);
  return d.toISOString().slice(0, 10);
}

interface Props {
  history: QPoint[];
  forecastPct: number | null; // next-year YoY %, seasonal-naive applied to last 4 q
  matchedTo?: string | null;
  note?: string;
  unit?: string;
  height?: number;
}

export default function RevenueChart({ history, forecastPct, matchedTo, note, unit = "USD", height = 280 }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(680);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const hasHistory = history.some(p => Number.isFinite(p.revenue));

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, [hasHistory]);

  const { hist, fc, all, yMax } = useMemo(() => {
    const hist = [...history]
      .filter((p) => Number.isFinite(p.revenue))
      .sort((a, b) => a.period_end.localeCompare(b.period_end))
      .map((p) => ({ label: qlabel(p.period_end), value: p.revenue, date: p.period_end }));
    const fc: { label: string; value: number; lo: number; hi: number; date: string }[] = [];
    if (forecastPct != null && hist.length >= 4) {
      const g = 1 + forecastPct / 100;
      const last = hist[hist.length - 1];
      for (let i = 0; i < 4; i++) {
        const base = hist[hist.length - 4 + i].value; // seasonal-naive: same q last year
        const v = base * g;
        fc.push({ label: qlabel(addQuarters(last.date, i + 1)), value: v, lo: v * 0.85, hi: v * 1.15, date: addQuarters(last.date, i + 1) });
      }
    }
    const all = [...hist.map((h) => ({ ...h, kind: "hist" as const, lo: h.value, hi: h.value })),
                 ...fc.map((f) => ({ ...f, kind: "fc" as const }))];
    const yMax = Math.max(...all.map((p) => p.hi), 1) * 1.1;
    return { hist, fc, all, yMax };
  }, [history, forecastPct]);

  if (hist.length === 0) {
    return <div className="min-h-[120px] flex items-center justify-center text-sm text-faint">{note || "No verified quarterly revenue series available."}</div>;
  }

  const padL = 52, padR = 16, padT = 16, padB = 26;
  const innerW = Math.max(100, w - padL - padR);
  const innerH = height - padT - padB;
  const n = all.length;
  const times = all.map(p => Date.parse(p.date));
  const span = times[n - 1] - times[0];
  const x = (i: number) => padL + (!span ? innerW / 2 : ((times[i] - times[0]) / span) * innerW);
  const y = (v: number) => padT + innerH - (v / yMax) * innerH;

  const histPath = hist.map((p, i) => `${i === 0 || times[i] - times[i - 1] > 130 * 86400000 ? "M" : "L"}${x(i)},${y(p.value)}`).join(" ");
  const fcStartIdx = hist.length - 1;
  const fcPath = fc.length
    ? `M${x(fcStartIdx)},${y(hist[hist.length - 1].value)} ` +
      fc.map((p, i) => `L${x(fcStartIdx + 1 + i)},${y(p.value)}`).join(" ")
    : "";
  const bandPath = fc.length
    ? `M${x(fcStartIdx)},${y(hist[hist.length - 1].value)} ` +
      fc.map((p, i) => `L${x(fcStartIdx + 1 + i)},${y(p.hi)}`).join(" ") + " " +
      fc.slice().reverse().map((p, i) => `L${x(n - 1 - i)},${y(p.lo)}`).join(" ") +
      ` L${x(fcStartIdx)},${y(hist[hist.length - 1].value)} Z`
    : "";

  const labelEvery = Math.ceil(n / Math.max(2, Math.floor(innerW / 70)));

  function onMove(e: React.MouseEvent) {
    const rect = (e.currentTarget as SVGElement).getBoundingClientRect();
    const mx = e.clientX - rect.left;
    let best = 0, bd = Infinity;
    for (let i = 0; i < n; i++) {
      const d = Math.abs(x(i) - mx);
      if (d < bd) { bd = d; best = i; }
    }
    setHoverIdx(best);
  }

  const hp = hoverIdx != null ? all[hoverIdx] : null;

  return (
    <div ref={wrapRef} className="relative w-full">
      <div className="flex items-center justify-between text-[11px] mb-1">
        <span className="text-faint">{matchedTo ? `matched to ${matchedTo}` : "quarterly revenue"}</span>
        <span className="flex items-center gap-3">
          <Lg c="#ffb454" t="Historical" />{fc.length > 0 && <Lg c="#a78bfa" t="Forecast" />}
        </span>
      </div>
      <svg width={w} height={height} onMouseMove={onMove} onMouseLeave={() => setHoverIdx(null)}>
        {/* y gridlines */}
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={padL} x2={w - padR} y1={y(yMax * f)} y2={y(yMax * f)} stroke="#1e2640" strokeWidth="1" />
            <text x={padL - 8} y={y(yMax * f) + 3} textAnchor="end" fontSize="10" fill="#5a6488">{money(yMax * f, unit)}</text>
          </g>
        ))}
        {/* x labels */}
        {all.map((p, i) => (i % labelEvery === 0 || i === n - 1) ? (
          <text key={i} x={x(i)} y={height - 8} textAnchor="middle" fontSize="10" fill="#5a6488">{p.label}</text>
        ) : null)}
        {/* forecast band */}
        {bandPath && <path d={bandPath} fill="#7c5cff" opacity={0.14} />}
        {/* historical line */}
        <path d={histPath} fill="none" stroke="#ffb454" strokeWidth="2" />
        {hist.map((p, i) => <circle key={p.date} cx={x(i)} cy={y(p.value)} r="2.5" fill="#ffb454" />)}
        {/* forecast dashed */}
        {fcPath && <path d={fcPath} fill="none" stroke="#a78bfa" strokeWidth="2" strokeDasharray="5 4" />}
        {/* forecast points */}
        {fc.map((p, i) => <circle key={i} cx={x(fcStartIdx + 1 + i)} cy={y(p.value)} r="2.5" fill="#a78bfa" />)}
        {/* hover */}
        {hp && (
          <>
            <line x1={x(hoverIdx!)} x2={x(hoverIdx!)} y1={padT} y2={padT + innerH} stroke="#2a3358" strokeWidth="1" />
            <circle cx={x(hoverIdx!)} cy={y(hp.value)} r="4" fill={hp.kind === "fc" ? "#a78bfa" : "#ffb454"} stroke="#05060c" strokeWidth="2" />
          </>
        )}
      </svg>
      {hp && (
        <div
          className="pointer-events-none absolute card px-3 py-2 text-xs"
          style={{ left: Math.min(Math.max(0, x(hoverIdx!) - 50), w - 130), top: 26 }}
        >
          <div className="font-semibold">{hp.label}</div>
          <div style={{ color: hp.kind === "fc" ? "#a78bfa" : "#ffb454" }}>
            {hp.kind === "fc" ? "Forecast" : "Historical"}: {money(hp.value, unit)}
          </div>
        </div>
      )}
      <div className="text-[11px] text-faint mt-1">
        {note || "Historical observations by reporting-period end date; missing quarters remain gaps."}
      </div>
    </div>
  );
}

function Lg({ c, t }: { c: string; t: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-faint">
      <span className="inline-block h-2 w-2 rounded-full" style={{ background: c }} />
      {t}
    </span>
  );
}
