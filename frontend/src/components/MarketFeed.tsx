import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowUpRight, FileText } from "lucide-react";
import { filingUrl, validMarket, type Listing, type Market } from "../lib/market";

const url = import.meta.env.VITE_SEC_FEED_URL ?? (import.meta.env.PROD
  ? "https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json" : "");
const Feed = createContext<{market?:Market; failed?:boolean}>({});
export const useMarket = () => useContext(Feed);

export function MarketProvider({children}:{children:ReactNode}) {
  const [state,setState] = useState<{market?:Market; failed?:boolean}>({});
  useEffect(()=>{
    if (!url) return;
    let active = true;
    let request:AbortController | undefined;
    let last = 0;
    async function refresh() {
      if (request || Date.now()-last < 3600000 || document.hidden) return;
      last = Date.now();
      request = new AbortController();
      const timeout = window.setTimeout(()=>request?.abort(),20000);
      try {
        const response = await fetch(url,{signal:request.signal,credentials:"omit",referrerPolicy:"no-referrer"});
        if (!response.ok) throw Error();
        const market:Market = await response.json();
        if (!validMarket(market)) throw Error();
        if (active) setState(previous=>previous.market && (previous.market.asOf>market.asOf ||
          previous.market.through>market.through) ? {market:previous.market} : {market});
      } catch {
        if (active) setState(previous=>({...previous,failed:true}));
      } finally {
        clearTimeout(timeout);
        request=undefined;
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 3600000);
    document.addEventListener("visibilitychange",refresh);
    return ()=>{ active=false; request?.abort(); clearInterval(timer); document.removeEventListener("visibilitychange",refresh); };
  },[]);
  return <Feed.Provider value={state}>{children}</Feed.Provider>;
}

export function MarketStatus() {
  const {market,failed} = useMarket();
  if (!url) return null;
  const delayed = failed || (market && Date.now()-Date.parse(market.asOf)>72*60*60*1000);
  return <p className="research-entry-status" role="status"><FileText size={14} aria-hidden="true"/>
    <span>{market ? <><strong>SEC filings through {market.through}</strong> · {market.listings.length.toLocaleString("en-US")} exchange listings · Checked {market.asOf}
      {delayed && " · Refresh delayed"}</> : failed ? "SEC directory unavailable. Showing the research snapshot." : "Checking SEC directory..."}</span>
  </p>;
}

function Documents({market,listing}:{market:Market;listing:Listing}) {
  const rows = market.filings[listing.cik] ?? [];
  return <div className="mt-3 text-sm">
    {rows.map(f=><a key={f.accession} className="flex flex-wrap items-center gap-3 border-t border-edge py-3 hover:text-accent"
      href={filingUrl(listing.cik,f.accession)} target="_blank" rel="noreferrer">
      <strong>{f.form}</strong><time dateTime={f.date} className="text-dim">{f.date}</time>
      <span className="ml-auto flex items-center gap-1 text-accent2">Open filing <ArrowUpRight size={14}/></span>
    </a>)}
    {!rows.length && <p className="text-dim">No selected forms in the recent index. Check the full filing history.</p>}
    <a className="mt-2 inline-flex items-center gap-1 text-accent2" href={`https://www.sec.gov/edgar/browse/?CIK=${listing.cik}`}
      target="_blank" rel="noreferrer">All filings on EDGAR <ArrowUpRight size={14}/></a>
  </div>;
}

export function RecentFilings({ticker}:{ticker:string}) {
  const {market}=useMarket();
  const listing=market?.listings.find(l=>l.ticker===ticker && l.cik===market.core[ticker]);
  if (!market || !listing) return null;
  const latest=market.filings[listing.cik]?.[0];
  return <details className="my-3 rounded-xl border border-edge px-4 py-3 text-sm">
    <summary className="cursor-pointer font-semibold">Recent SEC filings
      <span className="ml-2 text-dim font-normal">{latest ? `${latest.form} · ${latest.date}` : "View EDGAR history"}</span>
    </summary>
    <Documents market={market} listing={listing}/>
  </details>;
}

export function ListingPage() {
  const ticker=useParams().ticker?.toUpperCase();
  const {market,failed}=useMarket();
  const listing=market?.listings.find(l=>l.ticker===ticker);
  return <section className="mx-auto max-w-3xl px-5 py-10 space-y-5">
    <Link className="text-sm text-accent2" to="/">Back to search</Link>
    {!market || !listing ? <p role="status">{!market && !failed && url ? "Checking the SEC directory..." :
      "This listing is unavailable in the current directory. Search for another ticker."}</p> : <>
      <p className="font-mono text-sm text-accent2">{ticker} · {listing.exchange} · CIK {listing.cik}</p>
      <h1 className="text-3xl font-bold tracking-tight break-words">{listing.name}</h1>
      <p className="text-dim">SEC filing coverage only. A product comparison requires a separate, evidence-backed product profile.</p>
      <div className="card p-5">
        <h2 className="text-lg font-semibold">Recent SEC filings</h2>
        <p className="text-sm text-dim">Index through <time className="whitespace-nowrap">{market.through}</time> · <span className="whitespace-nowrap">Checked {market.asOf}</span>
          {listing.firstSeen && ` · First seen in directory ${listing.firstSeen}`}</p>
        <Documents market={market} listing={listing}/>
      </div>
    </>}
  </section>;
}
