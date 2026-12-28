/** Measure incremental leads against the same offering in the snapshot. No writes. */
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {readSnapshot} from "./backend-fixtures.mjs";
import {buildOfferings,buildAnchors} from "../src/lib/research.ts";
import {investigate} from "../src/lib/researchAgent.ts";
import {investigateOnline} from "../src/lib/onlineResearch.ts";
import {discover} from "../server/edgar.mjs";
import {discoveryTools} from "../src/lib/discoveryTools.ts";

const dir=process.argv[2];
const base=process.env.API_BASE || "http://127.0.0.1:8000";
assert.equal(new URL(base).hostname,"127.0.0.1");
const market=JSON.parse(readFileSync(join(dir,"market.json")));
const editorial=readSnapshot("offering_profiles").companies;
const catalog=readSnapshot("company_information").companies;
const api=path=>async(t,signal)=>{
  const res=await fetch(`${base}/companies/${t}/${path}`,{signal});
  assert.equal(res.status,200);
  return res.json();
};
const tools={offerings:api("offerings"),companyInformation:api("information"),
  quarterlyUpdate:api("quarterly-update"),filingHighlights:api("filing-highlights"),comparisonLibrary:api("comparison-library")};

const realFetch=globalThis.fetch;
globalThis.fetch=async(url,opts)=>{
  const path=String(url);
  if (path.startsWith("/.netlify/functions/")) return Response.json({reason:"configuration"},{status:503});
  if (path.startsWith("https://raw.githubusercontent.com/") && path.includes("/discovery/")) {
    const file=path.split("/").at(-1);
    assert.match(file,/^(index|[A-Z0-9.-]+)\.json$/);
    return new Response(readFileSync(join(dir,"discovery",file)));
  }
  const verify=process.argv.includes("--verify-sec") && ["https://www.sec.gov","https://data.sec.gov",
    "https://raw.githubusercontent.com"].includes(new URL(path).origin);
  assert(verify || new URL(path).origin===new URL(base).origin);
  return realFetch(url,opts);
};

let improved=0;
for (const [ticker,name,question] of [
  ["CIEN","Blue Planet","Who competes with Blue Planet?"],
  ["NVDA","NVIDIA Blackwell","Which issuers compete in accelerated computing?"],
  ["ANET","CloudVision","Which companies does Arista name?"],
  ["CRWD","Falcon","Who else offers endpoint security?"],
  ["PLTR","AIP","Who else discusses large language models?"],
  ["MSFT","Microsoft Azure","Which issuers describe cloud computing?"],
]) {
  const profile=await tools.offerings(ticker);
  const info=await tools.companyInformation(ticker);
  const revenue=await api("product-revenue")(ticker);
  const offering=buildOfferings(profile,info).find(o=>o.name===name);
  assert(offering && (editorial[ticker]||catalog[ticker]),ticker);
  const subject={ticker,offering,anchors:buildAnchors(offering,profile,info,revenue),unavailable:[]};
  const signal=AbortSignal.timeout(20000);
  const before=await investigate(subject,"peers",tools,signal,()=>{});
  assert(before.trace.every(s=>s.state==="done"));
  const old=new Set(offering.peers.map(p=>p.ticker));
  const after=await investigateOnline(subject,question,discoveryTools(market),signal,()=>{});
  const peers=after.findings.filter(f=>f.discovery);
  const added=peers.filter(f=>!old.has(f.discovery.ticker));
  const named=added.filter(f=>f.discovery.scope==="named");
  if (named.length) improved++;
  for (const {discovery:p,sources} of peers) {
    assert(market.listings.some(row=>row.ticker===p.ticker && row.cik===p.cik));
    assert.notEqual(p.ticker,ticker);
    if (p.scope==="overlap") assert.equal(sources.length,2);
    for (const s of sources) {
      const d=JSON.parse(readFileSync(join(dir,"discovery",s.title.split(" ")[0]+".json")));
      assert.equal(d.filing.url,s.url);
      if (process.argv.includes("--verify-sec")) {
        const fresh=await discover(d.issuer.ticker,"",AbortSignal.timeout(20000));
        assert.equal(fresh.filing.url,s.url);
        assert(fresh.text.replace(/\s+/g," ").includes(s.quote.replace(/\s+/g," ")),s.url);
      }
      assert(s.quote && d.text.replace(/\s+/g," ").includes(s.quote.replace(/\s+/g," ")));
    }
  }
  console.log(ticker,JSON.stringify({before:before.findings.filter(f=>f.peerId).length,
    namedOutsideProfile:named.map(f=>f.discovery.ticker),
    reverse:added.filter(f=>f.discovery.scope==="reverse").map(f=>f.discovery.ticker),
    topicOnly:added.filter(f=>f.discovery.scope==="overlap").map(f=>f.discovery.ticker),
    source:after.findings[0]?.sources[0]?.url,checks:after.trace.filter(s=>s.state==="failed").length}));
  if (ticker==="CIEN") assert(named.some(f=>f.sources[0].quote.includes("Blue Planet")));
  if (ticker==="CRWD") assert(added.some(f=>f.discovery.scope==="overlap"));
}
assert(improved>=3,"Withhold release: fewer than three issuers gained sourced named competitors.");
