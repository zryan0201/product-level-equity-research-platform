import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { api } from "../api/client";
import type { SearchResult } from "../api/types";
import { subColor } from "../lib/format";

interface Props {
  onClose: () => void;
  onPick: (ticker: string) => void;
}

type SearchOutcome = { results: SearchResult[]; failed: boolean };

export default function CommandPalette({ onClose, onPick }: Props) {
  const [q, setQ] = useState("");
  const [outcome, setOutcome] = useState<SearchOutcome | null>(null);
  const [selected, setSelected] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const query = q.trim();
  const results = outcome?.results ?? [];
  const loading = !!query && !outcome;

  useEffect(() => {
    const dialog = dialogRef.current!;
    dialog.showModal();
    inputRef.current?.focus();
    return () => dialog.close();
  }, []);

  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api.search(query, { limit: 12 }, controller.signal)
        .then((r) => {
          if (!controller.signal.aborted) setOutcome({ results: r.results, failed: false });
        })
        .catch(() => {
          if (!controller.signal.aborted) setOutcome({ results: [], failed: true });
        });
    }, 160);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, attempt]);

  function updateQuery(value: string) {
    if (value.trim() !== query) {
      setOutcome(null);
      setSelected(0);
    }
    setQ(value);
  }

  function retry() {
    setOutcome(null);
    setAttempt((value) => value + 1);
    inputRef.current?.focus();
  }

  function onKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" && results[selected]) {
      e.preventDefault();
      onPick(results[selected].ticker);
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && results.length) {
      e.preventDefault();
      const next = (selected + (e.key === "ArrowDown" ? 1 : results.length - 1)) % results.length;
      setSelected(next);
      document.getElementById(`global-search-option-${next}`)?.scrollIntoView({ block: "nearest" });
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="global-search-title"
      className="card fixed inset-x-0 top-[9dvh] m-0 mx-auto w-[calc(100%-2rem)] max-w-2xl overflow-hidden text-ink shadow-glow backdrop:bg-void/80 backdrop:backdrop-blur-sm"
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div>
        <h2 id="global-search-title" className="sr-only">Find companies and products</h2>
        <div className="flex items-center gap-3 border-b border-edge px-4">
          <Search size={20} aria-hidden="true" className="shrink-0 text-accent2" />
          <input
            ref={inputRef}
            aria-label="Company name, ticker, or product"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={results.length > 0}
            aria-controls="global-search-results"
            aria-activedescendant={results[selected] ? `global-search-option-${selected}` : undefined}
            value={q}
            onChange={(e) => updateQuery(e.target.value)}
            onKeyDown={onKey}
            autoComplete="off"
            maxLength={120}
            placeholder="Company name, ticker, or product"
            className="min-w-0 flex-1 bg-transparent py-4 text-base outline-none placeholder:text-faint"
          />
          <button type="button" onClick={onClose} aria-label="Close search" className="rounded-md p-2 text-dim hover:bg-panel2 hover:text-ink">
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="max-h-[58dvh] overflow-y-auto py-2">
          {!query && <div className="px-4 py-6 text-sm text-dim">
            Try <Hint set={updateQuery} value="NVDA" />, <Hint set={updateQuery} value="Palantir" />, or <Hint set={updateQuery} value="WaveLogic" />.
          </div>}
          {loading && <p role="status" className="px-4 py-5 text-sm text-dim">Searching the snapshot…</p>}
          {outcome?.failed && <div role="alert" className="flex flex-wrap items-center justify-between gap-3 px-4 py-5 text-sm text-dim">
            <span>Search is temporarily unavailable. No results were evaluated.</span>
            <button type="button" className="chip hover:text-ink" onClick={retry}>Retry search</button>
          </div>}
          {query && outcome && !outcome.failed && !results.length && (
            <p role="status" className="px-4 py-5 text-sm text-dim">No matches for “{query}” in this snapshot.</p>
          )}
          <ul id="global-search-results" role="listbox" aria-label="Company and product matches" hidden={!results.length}>
            {results.map((r, i) => (
              <li
                key={`${r.kind}-${r.ticker}-${r.name}-${i}`}
                id={`global-search-option-${i}`}
                role="option"
                aria-selected={i === selected}
                onMouseEnter={() => setSelected(i)}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => onPick(r.ticker)}
                className={`flex cursor-pointer items-center gap-3 px-4 py-2.5 text-left ${i === selected ? "bg-panel2" : ""}`}
              >
                <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: subColor(r.primary_subsector_code) }} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{r.name}</span>
                  <span className="block truncate text-xs text-dim">
                    {r.kind === "company" ? "Company" : `${r.company_name} · ${prettyClass(r.name_class)}`} · {r.subsector_label}
                  </span>
                </span>
                <span className="font-mono text-xs text-accent2">{r.ticker}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-edge px-4 py-2 text-[11px] text-faint">
          <span><kbd className="kbd">↑</kbd> <kbd className="kbd">↓</kbd> navigate · <kbd className="kbd">↵</kbd> open</span>
          <span>Opens the company overview</span>
        </div>
      </div>
    </dialog>
  );
}

function prettyClass(value: string) {
  return ({ specific_product: "Model/SKU", named_product_line: "Product line", product_category: "Category" })[value] || "Product";
}

function Hint({ value, set }: { value: string; set: (value: string) => void }) {
  return <button type="button" onClick={() => set(value)} className="chip mx-0.5 !py-0 hover:text-ink">{value}</button>;
}
