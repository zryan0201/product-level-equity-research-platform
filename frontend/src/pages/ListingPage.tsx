import {useState} from "react";
import {Link,useParams,useSearchParams} from "react-router-dom";
import {Documents,useMarket,feedEnabled} from "../components/MarketFeed";
import ResearchAgent from "../components/ResearchAgent";
import type {Investigation} from "../lib/researchAgent";
import {briefFields,download} from "../lib/briefExport";
import "./research.css";

function ListingTools({ticker,cik}:{ticker:string;cik:number}) {
  const [included,approve]=useState<Investigation|null>(null);
  const [params]=useSearchParams();
  const exportBrief=()=>download({schema_version:1,ticker,cik,scope:"SEC listing",
    exported_at:new Date().toISOString(),...briefFields(included)},ticker+"-listing-brief.json");
  return <div className="flex flex-wrap items-center gap-3">
    <ResearchAgent listingOnly key={params.toString()}
      subject={{ticker,anchors:[],unavailable:[]}} included={included} onInclude={approve}
      onCompare={()=>{}} onExport={exportBrief}/>
    <Link className="research-command" to={`/listing/${ticker}?agent=filings`}>Compare filings</Link>
    {included && <button className="research-command" onClick={exportBrief}>Export brief</button>}
  </div>;
}

export default function ListingPage() {
  const ticker=useParams().ticker?.toUpperCase();
  const {market,failed}=useMarket();
  const listing=market?.listings.find(l=>l.ticker===ticker);
  return <section className="mx-auto max-w-3xl px-5 py-10 space-y-5">
    <Link className="text-sm text-accent2" to="/">Back to search</Link>
    {!market || !listing ? <p role="status">{!market && !failed && feedEnabled ? "Checking the SEC directory..." :
      "This listing is unavailable in the current directory. Search for another ticker."}</p> : <>
      <p className="font-mono text-sm text-accent2">{ticker} · {listing.exchange} · CIK {listing.cik}</p>
      <h1 className="text-3xl font-bold tracking-tight break-words">{listing.name}</h1>
      <p className="text-dim">Search for listed peers or compare two annual filings. Company disclosures alone do not establish a product match.</p>
      {Object.prototype.hasOwnProperty.call(market.core,listing.ticker) && market.core[listing.ticker]!==listing.cik ?
        <p className="research-warning">Issuer identity differs from or is missing in the research snapshot. Automated comparisons are paused. The documents below use the current SEC identifier.</p> :
        <ListingTools key={listing.ticker+":"+listing.cik} ticker={listing.ticker} cik={listing.cik}/>}
      {market.core[listing.ticker]===listing.cik && <Link className="research-source" to={"/research/"+listing.ticker}>Open full research profile</Link>}
      <div className="card p-5">
        <h2 className="text-lg font-semibold">Recent SEC filings</h2>
        <p className="text-sm text-dim">Index through <time className="whitespace-nowrap">{market.through}</time> · <span className="whitespace-nowrap">Checked {market.asOf}</span>
          {listing.firstSeen && ` · First seen in directory ${listing.firstSeen}`}</p>
        <Documents market={market} listing={listing}/>
      </div>
    </>}
  </section>;
}
