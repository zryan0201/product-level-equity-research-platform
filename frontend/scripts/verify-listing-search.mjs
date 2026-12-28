import assert from "node:assert/strict";
import sources from "../src/lib/productSources.json" with {type:"json"};
import {validMarket,mergeListings} from "../src/lib/market.ts";
import {issuerIndex} from "../server/edgar.mjs";
import {validTicker} from "../src/lib/filingComparison.ts";

const url=process.env.VITE_SEC_FEED_URL||"https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json";
const response=await fetch(url,{signal:AbortSignal.timeout(25000)});
assert(response.ok);
const m=await response.json();
assert(validMarket(m));
const index=issuerIndex(m,Date.now());
const counts={asOf:m.asOf,listings:m.listings.length,core:0,listingOnly:0,identityExcluded:0,
  eligibleForLookup:0,productSources:0,productIssuers:new Set(sources.map(p=>p.ticker)).size};
for(const listing of m.listings){
  const {ticker,cik}=listing;
  assert(validTicker(ticker),ticker);
  const core=m.core[ticker]===cik;
  const results=mergeListings(m,ticker,core?[{ticker,kind:"company",name:listing.name}]:[]);
  assert.equal(results[0]?.ticker,ticker,ticker);
  if(core){counts.core++;assert(!results[0].listing);}
  else{counts.listingOnly++;assert.equal(results[0].listing?.cik,cik,ticker);}
  if(index.tickers.get(ticker)?.cik===cik) counts.eligibleForLookup++;
  else counts.identityExcluded++;
}
for (const p of sources) {
  if(index.tickers.get(p.ticker)?.cik!==p.cik) continue;
  const result=mergeListings(m,p.name,[]).find(r=>r.webProductId===p.id);
  assert.equal(result?.ticker,p.ticker,p.name);
  assert.equal(!!result.listing,m.core[p.ticker]!==p.cik,p.name);
  counts.productSources++;
}
console.log("Exact-symbol routing only. No filings were requested.",counts);
