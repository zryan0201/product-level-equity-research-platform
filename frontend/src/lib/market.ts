import products from "./productSources.json" with {type:"json"};
import type { SearchResult } from "../api/types";
import type { QuarterlyUpdate } from "../api/quarterly-filings";
import { validRelease } from "./disclosureChecks.ts";

export type Listing = { ticker:string; cik:number; name:string; exchange:string; firstSeen?:string };
export type Filing = { date:string; form:string; accession:string };
export type Market = {
  version:1; asOf:string; through:string; listings:Listing[];
  core:Record<string,number|null>; filings:Record<string,Filing[]>;
  updates:Record<string,QuarterlyUpdate & {cik:number}>;
};

const iso = (d:string) => /^\d{4}-\d\d-\d\d$/.test(d) && Number.isFinite(Date.parse(d)) &&
  new Date(d).toISOString().slice(0,10) === d;

export function filingUrl(cik:number, accession:string) {
  return `https://www.sec.gov/Archives/edgar/data/${cik}/${accession.replace(/-/g,"")}/${accession}-index.htm`;
}

export function validMarket(m:Market) {
  return m?.version === 1 && iso(m.asOf) && iso(m.through) && m.through<=m.asOf &&
    m.core && m.updates && m.filings && Array.isArray(m.listings) && m.listings.length>0 &&
    m.listings.every(l=>/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(l.ticker) &&
      typeof l.name==="string" && typeof l.exchange==="string" && Number.isSafeInteger(l.cik) && l.cik>0 &&
      (!l.firstSeen || iso(l.firstSeen))) &&
    Object.values(m.filings).every(rows=>Array.isArray(rows) && rows.every(f=>
      typeof f.form==="string" && iso(f.date) && f.date<=m.through && /^\d{10}-\d\d-\d{6}$/.test(f.accession)));
}

export function rollingQuarter(m:Market | undefined,ticker:string) {
  const u=m?.updates[ticker];
  if (!m || !u || u.status!=="verified" || u.cik!==m.core[ticker] ||
      !m.listings.some(l=>l.ticker===ticker && l.cik===u.cik) || !validRelease(u,ticker) ||
      u.as_of>m.asOf || !/^\d{10}-\d\d-\d{6}$/.test(u.fact.accession) ||
      u.fact.source_url!==filingUrl(u.cik,u.fact.accession)) return;
  return u;
}

export type SearchHit = SearchResult & { listing?:Listing; webProductId?:string };

export function mergeListings(m:Market | undefined, query:string, catalog:SearchResult[],directoryOnly=false):SearchHit[] {
  if (!m) return catalog;
  const key = query.trim().toUpperCase();
  if (!key) return catalog;
  const supplemental = directoryOnly ? m.listings : m.listings.filter(l=>m.core[l.ticker]!==l.cik);
  const matches = supplemental.filter(l=>l.ticker===key ||
    (key.length>=2 && (l.ticker.startsWith(key) || l.name.toUpperCase().includes(key))));
  const rank = (l:Listing)=>l.ticker===key ? 0 : l.name.toUpperCase().startsWith(key) ? 1 :
    l.ticker.startsWith(key) ? 2 : 3;
  const extra = matches.sort((a,b)=>rank(a)-rank(b)).slice(0,6).map(listing=>({
    listing, kind:"company" as const, name:listing.name, ticker:listing.ticker, name_class:"company",
    company_name:listing.name, primary_subsector_code:null, subsector_label:listing.exchange,
    quality_score:null, rank:rank(listing),
  }));
  const reassigned = new Set(supplemental.filter(l=>Object.prototype.hasOwnProperty.call(m.core,l.ticker)).map(l=>l.ticker));
  const original = catalog.filter(r=>!reassigned.has(r.ticker));
  // The product inventory also contains issuers outside the frozen catalog.
  // Require an exact name and the current ticker/CIK before opening a product.
  const exact:SearchHit[]=[];
  for (const p of products) {
    if(p.name.toUpperCase()!==key || original.some(r=>r.offering_id && r.ticker===p.ticker &&
      r.name.toUpperCase()===key)) continue;
    const listing=m.listings.find(l=>l.ticker===p.ticker && l.cik===p.cik);
    if(!listing || (Object.prototype.hasOwnProperty.call(m.core,p.ticker) && m.core[p.ticker]!==p.cik)) continue;
    exact.push({ticker:p.ticker,kind:"product",name:p.name,webProductId:p.id,
      listing:directoryOnly || m.core[p.ticker]!==p.cik ? listing : undefined,
      company_name:listing.name,name_class:"specific_product",quality_score:null,
      rank:0,primary_subsector_code:null,subsector_label:p.topic});
  }
  return [...extra.filter(r=>r.rank===0),...exact,...original.filter(r=>!exact.some(e=>
    r.kind==="product" && e.ticker===r.ticker && r.name.toUpperCase()===key)),...extra.filter(r=>r.rank>0)];
}
