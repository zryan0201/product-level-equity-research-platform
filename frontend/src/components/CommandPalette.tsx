import { useEffect, useId, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, Building2, Layers3, Search, Workflow, X } from "lucide-react";
import { agentPath } from "./AgentLink";
import { api } from "../api/client";
import { mergeListings, type SearchHit as SearchResult } from "../lib/market";
import { useMarket } from "./MarketFeed";

type SearchOutcome = { results: SearchResult[]; failed: boolean };

function ambiguous(query:string,hits:SearchResult[]) {
  const text=query.toLowerCase();
  return hits.filter(r=>r.name.toLowerCase()===text ||
    (r.kind==="company" && r.ticker.toLowerCase()===text)).length>1;
}

export default function CommandPalette({ onClose }: { onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current!;
    dialog.showModal();
    dialog.querySelector("input")?.focus();
    return () => dialog.close();
  }, []);
  return <dialog ref={dialogRef} aria-label="Find companies and products"
    className="card fixed inset-x-0 top-[9dvh] m-0 mx-auto w-[calc(100%-2rem)] max-w-2xl overflow-hidden text-ink backdrop:bg-void/80 backdrop:backdrop-blur-sm"
    onCancel={e => { e.preventDefault(); onClose(); }}
    onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
    <ProductSearch onClose={onClose}/>
  </dialog>;
}

export function ProductSearch({onClose}: {onClose?: () => void}) {
  const inline = !onClose;
  const {market} = useMarket();
  const id = useId();
  const navigate = useNavigate();
  const research = useLocation().pathname.startsWith("/research/");
  const [q, setQ] = useState("");
  const [focused, setFocused] = useState(false);
  const [outcome, setOutcome] = useState<SearchOutcome | null>(null);
  const [selected, setSelected] = useState(0);
  const [agentMode, setAgentMode] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const keyboardSelection = useRef(false);
  const pendingSubmit = useRef<{query:string; agent:boolean} | null>(null);
  const query = q.trim();
  const results = outcome?.results ?? [];
  const loading = !!query && !outcome;
  const show = !inline || (focused && !!query);

  function target(r: SearchResult) {
    if (r.webProductId) return "Compare";
    if (r.listing) return agentMode ? "SEC agent" : "Filings";
    if (agentMode) return r.kind === "company" ? "Company" : r.offering_id ? "Product" : "Company only";
    if (r.kind === "company") return research ? "Research" : "Company";
    return r.offering_id ? "Product" : "Catalog";
  }

  function pick(r: SearchResult, agent = agentMode) {
    const ticker = encodeURIComponent(r.ticker);
    onClose?.();
    if (r.webProductId) {
      const product=encodeURIComponent(r.webProductId);
      if(r.listing) navigate(`/listing/${ticker}?agent=products&product=${product}`);
      else navigate(`/research/${ticker}?scope=company&product=${product}`+
        (agent?"&agent=products":"&view=compare&comparison=similarity#comparison"));
    } else if (r.listing) navigate(`/listing/${ticker}${agent?"?agent=online":""}`);
    else if (agent) {
      const product = r.kind === "product";
      navigate(agentPath(r.ticker,product ? r.offering_id : undefined), {
        state:{openAgent:true,catalogMatch:product && !r.offering_id ? r.name : undefined},
      });
    } else if (r.kind === "company") navigate(`/${research ? "research" : "company"}/${ticker}`);
    else if (r.offering_id) navigate(`/research/${ticker}?offering=${encodeURIComponent(r.offering_id)}`);
    else navigate(`/company/${ticker}`, {state: {catalogMatch:r.name}});
    window.scrollTo(0, 0);
  }

  function submit(agent = agentMode) {
    if (agent && !agentMode && !keyboardSelection.current && ambiguous(query,results)) {
      setAgentMode(true);
      return;
    }
    if (results[selected]) pick(results[selected], agent);
    else if (loading) pendingSubmit.current = {query,agent};
    else inputRef.current?.focus();
  }

  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      const local = mergeListings(market,query,[]);
      const exactListing = local[0]?.ticker===query.toUpperCase() && !Object.prototype.hasOwnProperty.call(market?.core ?? {},local[0].ticker);
      const search = exactListing ? Promise.resolve({results:[]}) : api.search(query, { limit: 12 }, controller.signal);
      search.then((response) => {
          if (controller.signal.aborted) return;
          const r = {results:mergeListings(market,query,response.results)};
          const submitted = pendingSubmit.current;
          pendingSubmit.current = null;
          if (submitted?.query === query && r.results.length) {
            if (!submitted.agent || !ambiguous(query,r.results)) {
              pick(r.results[0],submitted.agent);
              return;
            }
            // A quick Shift+Enter can arrive before the result list is visible.
            setAgentMode(true);
          }
          setOutcome({ results:r.results, failed:false });
        })
        .catch(() => {
          if (controller.signal.aborted) return;
          const fallback=mergeListings(market,query,[],true);
          if (pendingSubmit.current?.query===query && fallback.length) pick(fallback[0],pendingSubmit.current.agent);
          pendingSubmit.current = null;
          setOutcome({ results: fallback, failed: true });
        });
    }, 160);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, attempt, market]);

  function updateQuery(value: string) {
    if (!value.trim()) setAgentMode(false);
    if (value.trim() !== query) {
      keyboardSelection.current = false;
      pendingSubmit.current = null;
      setOutcome(null);
      setSelected(0);
    }
    setQ(value);
    inputRef.current?.focus();
  }

  function retry() {
    setOutcome(null);
    setAttempt((value) => value + 1);
    inputRef.current?.focus();
  }

  function onKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.nativeEvent.isComposing) return;
    if (e.key === "Escape" && inline) { updateQuery(""); return; }
    if (e.key === "Enter") {
      e.preventDefault();
      submit(agentMode || e.shiftKey);
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && results.length) {
      e.preventDefault();
      const next = (selected + (e.key === "ArrowDown" ? 1 : results.length - 1)) % results.length;
      keyboardSelection.current = true;
      setSelected(next);
      document.getElementById(`${id}-option-${next}`)?.scrollIntoView({ block: "nearest" });
    }
  }


  return <div className={inline ? "inline-search" : "modal-search"}
    onFocus={() => setFocused(true)} onBlur={e => {
      if (!e.currentTarget.contains(e.relatedTarget)) {
        pendingSubmit.current = null;
        setFocused(false);
        setAgentMode(false);
      }
    }}>
    <div className="search-field">
      <Search size={21} aria-hidden="true"/>
      <input ref={inputRef} aria-label="Company name, ticker, or product" role="combobox"
        aria-autocomplete="list" aria-expanded={show && !!results.length}
        aria-controls={show ? id : undefined}
        aria-activedescendant={show && results[selected] ? `${id}-option-${selected}` : undefined}
        value={q} onChange={e => updateQuery(e.target.value)} onKeyDown={onKey}
        autoComplete="off" enterKeyHint="search" maxLength={120} spellCheck={false}
        placeholder="Company, ticker, or product" />
      {(!inline || q) && <button type="button" aria-label={inline ? "Clear search" : "Close search"}
        onClick={() => {if (onClose) onClose(); else {updateQuery(""); inputRef.current?.focus();}}}><X size={17}/></button>}
      {inline && <button type="button" className="search-go" aria-label="Open selected result"
        disabled={!!outcome && !results.length} onMouseDown={e=>e.preventDefault()} onClick={()=>submit()}>
        <ArrowRight size={21}/>
      </button>}
    </div>
    {show && <div className="search-results break-words">
        {results.some(r=>!r.listing) && <div className="search-mode" role="group" aria-label="Open search matches with">
          <button type="button" aria-pressed={!agentMode} onMouseDown={e=>e.preventDefault()}
            onClick={()=>{setAgentMode(false);inputRef.current?.focus();}}>Open result</button>
          <button type="button" aria-pressed={agentMode} onMouseDown={e=>e.preventDefault()}
            onClick={()=>{setAgentMode(true);inputRef.current?.focus();}}>
            <Workflow size={15} aria-hidden="true"/> Research agent
          </button>
          <span className="hidden sm:block">{agentMode ? "Choose a match" : "Shift + Enter for agent"}</span>
        </div>}
        {agentMode && ambiguous(query,results) && <p className="search-ambiguity" role="status">
          Multiple exact matches. Check the ticker and select the company or product you mean.
        </p>}
        <div className="max-h-[min(47dvh,386px)] overflow-y-auto py-2">
          {!query && <div className="px-4 py-6 text-sm text-dim">
            Try <Hint set={updateQuery} value="NVDA" />, <Hint set={updateQuery} value="Palantir" />, or <Hint set={updateQuery} value="WaveLogic" />.
          </div>}
          {loading && <p role="status" className="px-4 py-5 text-sm text-dim">Searching the snapshot…</p>}
          {outcome?.failed && <div role="alert" className="flex flex-wrap items-center justify-between gap-3 px-4 py-5 text-sm text-dim">
            <span>{results.length ? "Research catalog unavailable. Showing SEC listings only." : "Search is temporarily unavailable. No results were evaluated."}</span>
            <button type="button" className="chip hover:text-ink" onClick={retry}>Retry search</button>
          </div>}
          {query && outcome && !outcome.failed && !results.length && (
            <p role="status" className="px-4 py-5 text-sm text-dim">No matches for “{query}” in this snapshot.</p>
          )}
          <ul id={id} role="listbox" aria-label="Company and product matches" hidden={!results.length}>
            {results.map((r, i) => (
              <li
                key={`${r.kind}-${r.ticker}-${r.name}-${i}`}
                id={`${id}-option-${i}`}
                role="option"
                aria-selected={i === selected}
                onMouseEnter={() => setSelected(i)}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(r)}
                className={`flex cursor-pointer items-center gap-3 px-4 py-2.5 text-left ${i === selected ? "bg-panel2" : ""}`}
              >
                {r.kind === "company" ? <Building2 size={17} className="text-dim"/> : <Layers3 size={17} className="text-accent2"/>}
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{r.name}</span>
                  <span className="block truncate text-xs text-dim">
                    {r.webProductId ? r.company_name : r.listing ? "SEC listing" : r.kind === "company" ? "Company" : `${r.company_name} · ${prettyClass(r.name_class)}`} {r.subsector_label && `· ${r.subsector_label}`}
                  </span>
                </span>
                <span className="text-right font-mono text-xs text-accent2">{r.ticker}<small className="block text-dim">{target(r)}</small></span>
              </li>
            ))}
          </ul>
        </div>


        <div className="hidden sm:flex justify-between gap-2 border-t border-edge px-4 py-3 text-xs text-faint">
          <span>↑ ↓ Navigate &nbsp; Enter Open &nbsp; Esc {inline ? "Clear" : "Close"}</span>
          {results[selected] && <span>{results[selected].webProductId ? "Compare product →" : agentMode ? "Open research agent →" : results[selected].listing ? "Open SEC filings →" : target(results[selected]) === "Catalog" ? "Catalog only · opens company" : `Open ${target(results[selected]).toLowerCase()} →`}</span>}
        </div>
    </div>}
  </div>;
}

function prettyClass(value: string) {
  return ({ specific_product: "Model/SKU", named_product_line: "Product line", product_category: "Category" })[value] || "Product";
}

function Hint({ value, set }: { value: string; set: (value: string) => void }) {
  return <button type="button" onClick={() => set(value)} className="chip mx-0.5 !py-0 hover:text-ink">{value}</button>;
}
