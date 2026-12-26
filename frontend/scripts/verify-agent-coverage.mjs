import assert from "node:assert/strict";
import {readSnapshot} from "./backend-fixtures.mjs";
import {buildOfferings,buildAnchors} from "../src/lib/research.ts";
import {investigate} from "../src/lib/researchAgent.ts";

const base=new URL(process.env.API_BASE || "http://127.0.0.1:8000");
assert(["localhost","127.0.0.1"].includes(base.hostname),"Use a local snapshot, not a hosted API");
const companies=readSnapshot("company_information").companies;
const tickers=Object.keys(companies);
const cache=new Map();
const get=path=>async(ticker,signal)=>{
  const url=new URL("/companies/"+encodeURIComponent(ticker)+"/"+path,base).href;
  if(!cache.has(url)) {
    const response=await fetch(url,{signal:signal ?? AbortSignal.timeout(10000)});
    assert(response.ok,url);
    const data=await response.json();
    assert.equal(data.ticker,ticker);
    cache.set(url,data);
  }
  return cache.get(url);
};
const tools={
  offerings:get("offerings"),companyInformation:get("information"),quarterlyUpdate:get("quarterly-update"),
  filingHighlights:get("filing-highlights"),comparisonLibrary:get("comparison-library"),
};
const revenue=get("product-revenue");
const counts={companyBriefs:0,issuersWithOfferings:0,offerings:0,maxToolReads:0,productToolReads:0,
  withoutNamedLink:0,reportingBreakdowns:0,namedScopes:0,lowerBounds:0,peerFollowUps:0,peerCatalogMatches:0};
for(const ticker of tickers) {
  const profile=await tools.offerings(ticker);
  const info=await tools.companyInformation(ticker);
  const financials=await revenue(ticker);
  const offerings=buildOfferings(profile,info);
  const company=await investigate({ticker,catalog:offerings,anchors:buildAnchors(undefined,profile,info,financials),
    unavailable:[]},"brief",tools,new AbortController().signal,()=>{});
  assert.equal(company.offeringId,null,ticker);
  if (cache.get(new URL("/companies/"+ticker+"/quarterly-update",base).href)?.status==="verified") {
    assert(company.findings.some(f=>f.label==="Company only"),ticker);
  }
  assert(company.requests<=7 && company.trace.every(step=>step.state==="done"),ticker);
  assert(!company.findings.some(f=>f.peerId || ["Named scope","Lower bound only"].includes(f.label)),ticker);
  counts.companyBriefs++;
  if(offerings.length) counts.issuersWithOfferings++;
  for(const offering of offerings) {
    const anchors=buildAnchors(offering,profile,info,financials);
    const result=await investigate({ticker,offering,anchors,unavailable:[]},"brief",tools,
      new AbortController().signal,()=>{});
    const id=ticker+"/"+offering.id;
    assert.equal(result.offeringId,offering.id);
    assert(result.requests<=7 && result.trace.every(step=>step.state==="done"),id);
    counts.offerings++;
    counts.productToolReads+=result.requests;
    if (!offering.peers.length) assert(!result.trace.some(s=>s.tool==="Comparison library"),id);
    counts.maxToolReads=Math.max(counts.maxToolReads,result.requests);
    for(const f of result.findings) {
      assert(f.kind==="gap" || f.sources.length,id);
      if(f.label==="No named revenue") {
        counts.withoutNamedLink++;
        if(f.sources.length) counts.reportingBreakdowns++;
      }
      if(f.label==="Named scope" || f.label==="Lower bound only") {
        assert(anchors.some(a=>a.relation==="named_reference"),id);
        if(f.label==="Named scope") counts.namedScopes++;
        else counts.lowerBounds++;
      }
      if(f.peerId) {
        counts.peerFollowUps++;
        const peer=offering.peers.find(p=>p.id===f.peerId);
        assert(peer?.ticker && peer.status!=="ecosystem" && f.kind==="inference",id);
        if(f.target) {
          counts.peerCatalogMatches++;
          assert.equal(f.target.ticker,peer.ticker,id);
        }
      }
    }
  }
}
assert.equal(counts.companyBriefs,tickers.length);
assert(counts.offerings>0);
console.log("Snapshot execution coverage, not an accuracy benchmark:",counts);
