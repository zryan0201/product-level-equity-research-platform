import assert from "node:assert/strict";
import test from "node:test";
import {readSnapshot} from "./backend-fixtures.mjs";
import {buildOfferings,buildAnchors} from "../src/lib/research.ts";
import {investigate} from "../src/lib/researchAgent.ts";
const profiles = readSnapshot("offering_profiles").companies;
const profile = ticker => ({...profiles[ticker],ticker,status:"available"});
function subject(ticker="PLTR"){
  const p=profile(ticker);
  const offering=buildOfferings(p,null)[0];
  return {ticker,offering,anchors:buildAnchors(offering,p,null,null),unavailable:[]};
}

const run = (input,goal,tools,controller=new AbortController(),trace=()=>{}) =>
  investigate(input,goal,tools,controller.signal,trace);
const finding = (r,label) => r.findings.find(f=>f.label===label);
const highlights = (...rows) => async ticker => ({ticker,status:"available",highlights:rows});
const quarter = ticker => ({ticker,status:"verified",scope:"consolidated_company_revenue",
  window_start:"2025-01-01",window_end:"2025-03-31",as_of:"2025-05-01",
  fact:{currency:"USD",value:100,source_url:"https://www.sec.gov/test",accession:"test",
    form:"10-Q",start:"2025-01-01",end:"2025-03-31",filed:"2025-04-30"}});
const library = (input,override={}) => async ticker => ({ticker,status:"available",
  groups:input.offering.peers.map(peer=>({
    level:"offering",origin:"editorial",peer_ticker:peer.ticker,peer_product:peer.name,
    anchor:peer.anchor,offering_ids:[input.offering.id],peer_in_universe:true,
    audit_only:false,mixed_judgments:false,statuses:["editorial_inference"],
    records:[{status:"editorial_inference",sources:peer.sources}],...override,
  }))});

test("brief follows AIP into the other issuer's reviewed component, not its company total", async()=>{
  const s=subject();
  const steps=[];
  const r=await run({...s,update:quarter("PLTR")},"brief",{
    comparisonLibrary:library(s),offerings:async ticker=>profile(ticker),
  },undefined,t=>steps.push(t));
  assert.equal(r.requests,2);
  assert(!r.trace.some(t=>t.state==="failed"));
  assert(steps.some(t=>t.at(-1).state==="working"));
  assert.deepEqual(steps.at(-1),r.trace);
  assert(finding(r,"Company only"));
  const breakdown=finding(r,"No named revenue");
  assert.match(breakdown.text,/Commercial and Government/);
  assert.equal(breakdown.kind,"gap");
  assert(breakdown.sources.length>0);
  assert(!breakdown.text.includes("USD"));
  const peer=r.findings.find(f=>f.target);
  assert.deepEqual(peer.target,{ticker:"MSFT",offeringId:"MSFT:foundry"});
  assert.equal(peer.kind,"inference");
  assert.match(peer.text,/Substitution is not established/);
  assert(r.findings.every(f=>f.kind==="gap" || f.sources.length));
});

test("a revenue audit preserves Azure's strict lower bound and skips the peer tools", async()=>{
  const r=await run(subject("MSFT"),"revenue",{filingHighlights:highlights()});
  assert.equal(r.requests,1);
  assert.match(finding(r,"Lower bound only").text,/> USD 75,000,000,000/);
  assert(!finding(r,"Named scope"));
  assert(r.followUps.some(s=>s.includes("exact disclosure")));
});

test("quarantine conflicting same-scope figures, not unrelated observations",async()=>{
  const s=subject("NVDA");
  const a=s.anchors.find(a=>a.relation==="named_reference");
  const o=a.observation;
  const row={scope_id:a.scopeId,method:o.method,currency:o.currency,amount:o.revenue_amount+1,
    value_qualifier:o.value_qualifier,geography:o.geography,customer_scope:o.customer_scope,
    sales_scope:o.sales_scope,evidence:[{...o}],
    period_key:[o.period_start,o.period_end,o.period_type,o.currency].join("|")};
  const audit=record=>run({...s,update:quarter("NVDA")},"revenue",{filingHighlights:highlights(record)});
  const conflict=await audit(row);
  assert(finding(conflict,"Conflicting disclosures"));
  assert(!finding(conflict,"Named scope"));
  assert(finding(conflict,"Company only"));
  assert(finding(await audit({...row,scope_id:"other"}),"Named scope"));
  assert(finding(await audit({...row,period_key:"other"}),"Named scope"));
  for(const change of [{geography:"other"},{customer_scope:"other"},{sales_scope:"other"},
    {evidence:[{...o,xbrl_member:"another member"}]},{evidence:[{...o,period_end:"2024-01-28"}]},
    {evidence:[]},{value_qualifier:"estimated"}]) {
    const report=await audit({...row,...change});
    assert.match(finding(report,"Named scope").text,/No matching row/);
  }
  const aligned=await audit({...row,amount:o.revenue_amount});
  assert.match(finding(aligned,"Named scope").text,/not independent verification/);
  a.observation={...o,source_filed_date:null};
  assert(finding(await audit(row),"Figure withheld"));
  a.observation={...o,source_filed_date:o.period_start};
  assert(finding(await audit(row),"Figure withheld"));
  a.observation={...o,period_end:"2025-02-30"};
  assert(finding(await audit(row),"Figure withheld"));
  a.observation={...o,lower_bound:o.revenue_amount};
  assert(finding(await audit(row),"Figure withheld"));
  a.observation={...o,value_qualifier:"model_estimate"};
  assert(finding(await audit(row),"Figure withheld"));
});

test("a filing name lead is not an allocation; reuse the same read for historical fallback",async()=>{
  const s=subject();
  const base={scope_id:"test",method:"direct_reported_named_scope_xbrl",
    label:"Example platform and services",scope_note:"Includes services.",amount:321,
    period_key:"2024-01-01|2024-12-31|FY|USD",currency:"USD",value_qualifier:"reported_exact",
    evidence:[{source_quote:"Example quote",source_url:"https://www.sec.gov/test",
      period_start:"2024-01-01",period_end:"2024-12-31",period_type:"FY",source_filed_date:"2025-02-01"}]};
  const r=await run({...s,offering:{...s.offering,name:"Example platform"},update:{ticker:s.ticker,status:"unavailable"}},
    "revenue",{filingHighlights:highlights(base,{...base,scope_kind:"company",label:"Revenue",
      method:"direct_reported_company",scope_id:"total",amount:500})});
  assert.equal(r.requests,1);
  assert.equal(finding(r,"Filing lead only").kind,"inference");
  assert(!r.findings.some(f=>f.text.includes("321")));
  assert.match(finding(r,"Historical company context").text,/USD 500/);
});

test("peer screen refuses unlisted, ambiguous, audit-only and partner links",async()=>{
  for(const override of [{peer_in_universe:false},{audit_only:true},{mixed_judgments:true},{records:undefined},
    {records:[{status:"editorial_inference",sources:[{url:"https://example.org"}]}]},
    {anchor:"another product"},{offering_ids:["PLTR:aip","PLTR:foundry"]},{statuses:["rejected"]}]) {
    const s=subject();
    const r=await run(s,"peers",{comparisonLibrary:library(s,override)});
    assert(finding(r,"No eligible public peer"));
    assert.equal(r.requests,1);
  }
  const s=subject("ACN");
  const r=await run(s,"peers",{comparisonLibrary:library(s),offerings:async ticker=>profile(ticker)});
  assert.deepEqual(r.trace.filter(t=>t.tool==="Peer catalog").map(t=>t.ticker),["IBM"]);
});

test("the seven-read budget includes peer catalog fallbacks and keeps unconfirmed identities as leads",async()=>{
  const s=subject();
  const peer=s.offering.peers[0];
  s.offering={...s.offering,name:"Example",peers:["AAA","BBB","CCC"].map(ticker=>({...peer,ticker}))};
  const r=await run(s,"brief",{filingHighlights:highlights(),quarterlyUpdate:async ticker=>quarter(ticker),
    comparisonLibrary:library(s),offerings:async ticker=>({ticker,status:"not_curated"}),
    companyInformation:async ticker=>({ticker,status:"unavailable"})});
  assert.equal(r.requests,7);
  assert(!r.trace.some(t=>t.state==="failed" || t.ticker==="CCC"));
  assert(!r.findings.some(f=>f.target));
  assert(r.followUps.some(s=>s.includes("remaining leads")));
});

test("issuer mismatch and service failure are not negative findings",async()=>{
  const r=await run(subject(),"brief",{quarterlyUpdate:async()=>quarter("WRONG"),
    filingHighlights:highlights(),comparisonLibrary:async()=>{throw Error("offline");}});
  assert.equal(r.status,"partial");
  assert(finding(r,"Screen unavailable"));
  assert(!finding(r,"No eligible public peer"));
  assert(!finding(r,"Company only"));
  assert.equal(r.trace.filter(t=>t.state==="failed").length,2);
});

test("a cancelled read cannot publish a late result or trigger more calls",async()=>{
  const controller=new AbortController();
  let signal;
  const pending=run(subject(),"peers",{comparisonLibrary:async(ticker,s)=>{
    signal=s;
    return {ticker,status:"available",groups:[]};
  }},controller);
  controller.abort();
  assert(signal.aborted);
  await assert.rejects(pending,{name:"AbortError"});
});

test("a company brief lists examples but never grants a product scope or a peer",async()=>{
  const s=subject("PLTR");
  const catalog=buildOfferings(profile(s.ticker),null);
  const company={...s,offering:undefined,catalog,update:quarter(s.ticker)};
  const r=await run(company,"brief",{});
  assert.equal(r.offeringId,null);
  assert.equal(r.requests,0);
  assert(finding(r,"Company only"));
  assert.match(finding(r,"Product examples").text,/AIP/);
  assert(!r.findings.some(f=>f.peerId));
  assert(!finding(r,"No named revenue"));
  const missing=await run({...company,catalog:[]},"brief",{});
  assert(finding(missing,"Product required"));
  assert(!finding(missing,"Product examples"));
});

test("a verified flag cannot override YTD periods, invalid dates or the release cutoff",async()=>{
  const update=quarter("PLTR");
  for (const invalid of [
    {...update,window_start:"2025-04-01"}, {...update,as_of:"2025-04-15"},
    {...update,fact:{...update.fact,start:"2024-10-01"}},
    {...update,fact:{...update.fact,filed:"2025-02-30"}},
    {...update,fact:{...update.fact,filed:"2025-03-01"}},
  ]) {
    const r=await run({...subject(),update:invalid},"revenue",{filingHighlights:highlights()});
    assert(finding(r,"Quarter withheld"));
    assert(!finding(r,"Company only"));
  }
});

test("two latest scopes cannot be resolved by whichever row happens to come first",async()=>{
  const s=subject("NVDA");
  const a=s.anchors.find(a=>a.relation==="named_reference");
  const other={...a,observation:{...a.observation,geography:"other"}};
  for(const anchors of [[a,other],[other,a]]) {
    const r=await run({...s,anchors,update:quarter("NVDA")},"revenue",{});
    assert(finding(r,"Multiple reporting scopes"));
    assert(!finding(r,"Named scope"));
  }
});

test("one document with different fragments is not two pieces of peer evidence",async()=>{
  const s=subject();
  const peer=s.offering.peers[0];
  peer.sources=["#first","#second"].map(fragment=>({...peer.sources[0],url:"https://example.org/doc"+fragment}));
  const r=await run(s,"peers",{comparisonLibrary:library(s)});
  assert(finding(r,"No eligible public peer"));
  assert.equal(r.requests,1);
});

test("no candidate skips a library read, but a partial library triggers a retry instead of an absence claim",async()=>{
  const s=subject();
  const empty=await run({...s,offering:{...s.offering,peers:[]}},"peers",{});
  assert.equal(empty.requests,0);
  assert(finding(empty,"No eligible public peer"));
  const data=await library(s)(s.ticker);
  const r=await run(s,"peers",{comparisonLibrary:async()=>({...data,status:"partial"})});
  assert(finding(r,"Screen incomplete"));
  assert(!finding(r,"No eligible public peer"));
  assert(!r.findings.some(f=>f.peerId));
});

test("stop releases the run even if a tool ignores AbortSignal",async()=>{
  const controller=new AbortController();
  const pending=run(subject(),"peers",{comparisonLibrary:()=>new Promise(()=>{})},controller);
  controller.abort();
  await assert.rejects(pending,{name:"AbortError"});
});
