import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { SearchResult } from "../api/types";
import { subColor } from "../lib/format";

interface Props {
  open: boolean;
  onClose: () => void;
  onPick: (ticker: string) => void;
}

export default function CommandPalette({ open, onClose, onPick }: Props) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [sel, setSel] = useState(0);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 30);
    } else {
      setQ("");
      setResults([]);
      setSel(0);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    if (q.trim().length < 1) {
      setResults([]);
      return;
    }
    let cancelled = false;
    setLoading(true);
    const t = setTimeout(async () => {
      try {
        const r = await api.search(q.trim(), { limit: 12 });
        if (!cancelled) {
          setResults(r.results);
          setSel(0);
        }
      } catch {
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 160);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [q, open]);

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "Escape") onClose();
    else if (e.key === "ArrowDown") {
      e.preventDefault();
      setSel((s) => Math.min(s + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSel((s) => Math.max(s - 1, 0));
    } else if (e.key === "Enter" && results[sel]) {
      onPick(results[sel].ticker);
    }
  }

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-void/70 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl card overflow-hidden animate-floatup shadow-glow"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 border-b border-edge">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#8a93b8" strokeWidth="2">
            <circle cx="11" cy="11" r="7" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKey}
            placeholder="Search a company, ticker, or product…"
            className="flex-1 bg-transparent py-4 text-[15px] outline-none placeholder:text-faint"
          />
          {loading && <Spinner />}
          <span className="kbd">esc</span>
        </div>

        <div className="max-h-[52vh] overflow-y-auto py-2">
          {results.length === 0 && q.trim().length > 0 && !loading && (
            <div className="px-4 py-6 text-center text-sm text-dim">No matches for “{q}”.</div>
          )}
          {results.length === 0 && q.trim().length === 0 && (
            <div className="px-4 py-6 text-center text-sm text-faint">
              Try <Hint set={setQ} v="NVDA" />, <Hint set={setQ} v="cybersecurity" />,{" "}
              <Hint set={setQ} v="WaveLogic" />
            </div>
          )}
          {results.map((r, i) => (
            <button
              key={`${r.kind}-${r.ticker}-${r.name}-${i}`}
              onMouseEnter={() => setSel(i)}
              onClick={() => onPick(r.ticker)}
              className={`w-full flex items-center gap-3 px-4 py-2.5 text-left transition ${
                i === sel ? "bg-panel2" : "hover:bg-panel2/50"
              }`}
            >
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ background: subColor(r.primary_subsector_code) }}
              />
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                  <span className="truncate font-medium">{r.name}</span>
                  {r.kind === "product" && (
                    <span className="chip !py-0 text-[10px]">{prettyClass(r.name_class)}</span>
                  )}
                </span>
                <span className="block truncate text-xs text-dim">
                  {r.kind === "company" ? "Company" : r.company_name} · {r.subsector_label}
                </span>
              </span>
              <span className="font-mono text-xs text-accent2">{r.ticker}</span>
            </button>
          ))}
        </div>

        <div className="flex items-center justify-between px-4 py-2 border-t border-edge text-[11px] text-faint">
          <span>
            <span className="kbd">↑</span> <span className="kbd">↓</span> navigate ·{" "}
            <span className="kbd">↵</span> open
          </span>
          <span>company or product → company page</span>
        </div>
      </div>
    </div>
  );
}

function prettyClass(c: string): string {
  return (
    { specific_product: "model/SKU", named_product_line: "brand", product_category: "category" }[
      c
    ] || c
  );
}

function Hint({ v, set }: { v: string; set: (s: string) => void }) {
  return (
    <button onClick={() => set(v)} className="chip !py-0 mx-0.5 hover:text-ink">
      {v}
    </button>
  );
}

function Spinner() {
  return (
    <span className="h-4 w-4 rounded-full border-2 border-edge border-t-accent2 animate-spin" />
  );
}
