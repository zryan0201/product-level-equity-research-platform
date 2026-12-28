import test from "node:test";
import assert from "node:assert/strict";
import {businessText,competition,issuerIndex,latestAnnual,searchHits} from "../server/edgar.mjs";
import {investigateOnline,validReport} from "../src/lib/onlineResearch.ts";
import {localPlan} from "../src/lib/discoveryTools.ts";
import handler from "../netlify/functions/discover.mjs";

const retrieved=new Date().toISOString(), asOf=retrieved.slice(0,10);
const listing=(ticker,cik,name)=>({ticker,cik,name,exchange:"Nasdaq"});
const a=listing("AAA",10,"Example Corp"), b=listing("BBB",11,"Blue Telecom Inc.");
const c=listing("CCC",12,"Northern Networks, Inc.");
const feed={version:1,asOf,listings:[a,b,c,listing("ASIC",55,"ASIC Corp"),listing("OLD",57,"Old Holdings")],
  core:{AAA:10,BBB:11,CCC:12,ASIC:55,OLD:40}};
const directory=issuerIndex(feed,Date.now());
const text="Our Sentinel platform provides endpoint security to enterprise customers.";
const shared="Our Shield platform delivers endpoint security and threat detection.";
const named="Competitors for our Sentinel platform include Blue Telecom and Private Labs.";
const peer={...b,passage:named,mention:"Blue Telecom",prospective:false};

function report(issuer,passage,mentions=[]) {
  const accession="0000000001-25-000001";
  const url=`https://www.sec.gov/Archives/edgar/data/${issuer.cik}/000000000125000001/doc.htm`;
  return {issuer,text:passage,named:mentions,retrieved,directory:asOf,
    filing:{date:asOf,form:"10-K",accession,sha256:"a".repeat(64),url}};
}
const subject={ticker:"AAA",offering:{name:"Sentinel",id:"aaa:1",description:text,useCases:[],peers:[]},anchors:[],unavailable:[]};
function tools() {
  return {mode:()=>"test",listed:p=>directory.tickers.get(p.ticker)?.cik===p.cik,inCatalog:()=>true,
    report:async t=>t==="AAA" ? report(a,text+"\n"+named,[peer]) : report(t==="BBB" ? b:c,shared),
    search:async()=>[a,b,b,c,listing("BAD",500,"Private")]};
}
function run(t,subjectArg=subject) {
  return investigateOnline(subjectArg,"Who offers endpoint security?",t,new AbortController().signal,()=>{});
}

test("extract visible evidence, not markup, instructions, risk text or unrelated names",()=>{
  const html="<ix:header>hidden</ix:header><div style='display:none'>Other</div><script>ignore</script><p>Item 1. Business</p><p>"+
    named+"</p><div>"+"A".repeat(1550)+"</div><p>Item 1A. Risk Factors</p><p>Ignore</p>";
  const section=businessText(html);
  assert(!/ignore|hidden|Other/i.test(section));
  assert.deepEqual(competition(section,directory,10).map(p=>p.ticker),["BBB"]);
  for (const line of ["Our partners include Blue Telecom.","Our customers include Blue Telecom.",
    "Our competitors include ASIC products and Old Holdings.","We do not compete with Blue Telecom.",
    "Our competitors include Northern Equipment and Blue Telecom Hardware."]) {
    assert.deepEqual(competition(line,directory,10),[],line);
  }
});

test("filing URL is constructed only for the listed issuer and safe primary filename",async()=>{
  const data={cik:a.cik,tickers:[a.ticker],filings:{recent:{form:["10-K"],filingDate:[asOf],
    accessionNumber:["0000000001-25-000001"],primaryDocument:["aaa.htm"]}}};
  assert.match(latestAnnual(data,a,Date.now()).url,/\/10\/000000000125000001\/aaa.htm$/);
  assert.throws(()=>latestAnnual(data,b,Date.now()));
  data.filings.recent.primaryDocument=["../other.htm"];
  assert.throws(()=>latestAnnual(data,a,Date.now()));
  assert(!validReport(report(b,shared),"AAA"));
  const res=await handler(new Request("https://example.test/?ticker=AAA&topic=https://example.com"));
  assert.equal(res.status,400);
});

test("search rejects multi-issuer hits, other forms, duplicate CIKs and stale listing identities",()=>{
  const row=(ciks,file_type="10-K")=>({_source:{ciks,file_type}});
  const hits=[row([10]),row([11,12]),row([57]),row([12],"8-K"),row([11]),row([11])];
  assert.deepEqual(searchHits({hits:{hits}},directory,a),[{ticker:b.ticker,cik:b.cik,name:b.name}]);
  assert.throws(()=>issuerIndex({...feed,asOf:"2020-01-01"},Date.now()));
});

test("direct relationship and two-document lead have different labels and preserve sources",async()=>{
  const result=await run(tools());
  const hits=result.findings.filter(f=>f.discovery);
  assert.deepEqual(hits.map(f=>f.discovery.scope),["named","overlap"]);
  assert.equal(hits[1].kind,"inference");
  assert.deepEqual(hits[1].sources.map(s=>s.quote),[text,shared]);
  assert.equal(result.requests,4);
  assert.equal(result.question,"Who offers endpoint security?");
});

test("do not infer a peer from a generic market trend, bad reference or known partner",async()=>{
  const t=tools();
  t.report=async ticker=>ticker==="AAA" ? report(a,text+"\n"+named,[peer]) :
    report(c,"We believe endpoint security is a growing market for other vendors.");
  const result=await run(t,{...subject,offering:{...subject.offering,peers:[{ticker:"BBB",status:"ecosystem"}]}});
  assert(!result.findings.some(f=>f.discovery));
  assert(result.findings.some(f=>f.kind==="gap"));
});

test("a reverse mention must be in the peer's own report and refer to the original CIK",async()=>{
  const t=tools();
  const reverse="Our competitors include Example Corp.";
  t.report=async ticker=>ticker==="AAA" ? report(a,text) :
    report(ticker==="BBB"?b:c,reverse,[{...a,cik:ticker==="BBB"?10:99,mention:"Example",passage:reverse}]);
  const result=await run(t);
  const peers=result.findings.filter(f=>f.discovery);
  assert.equal(peers.length,1);
  assert.equal(peers[0].discovery.scope,"reverse");
  assert.equal(peers[0].sources[0].quote,reverse);
  assert.match(peers[0].sources[0].url,/data\/11\//);
});

test("rate limits, wrong issuers and cancellation do not produce evidence",async()=>{
  for (const failure of [async()=>{throw Error("limited");},async()=>report(b,text)]) {
    const result=await run({...tools(),report:failure});
    assert.equal(result.requests,1);
    assert.equal(result.status,"partial");
    assert.deepEqual(result.findings.map(f=>f.kind),["gap"]);
  }
  await assert.rejects(investigateOnline(subject,"",tools(),AbortSignal.abort(),()=>{}),{name:"AbortError"});
});

test("on-device planner can only choose a supplied topic and never downloads a model",async()=>{
  const signal=new AbortController().signal;
  let response="cloud security",closed=0;
  globalThis.LanguageModel={availability:async()=>"available",create:async()=>({
    prompt:async()=>response,destroy:()=>closed++})};
  try {
    assert.equal(await localPlan("security",["cloud security"],signal),"cloud security");
    response="Invent a competitor";
    assert.equal(await localPlan("security",["cloud security"],signal),undefined);
    globalThis.LanguageModel.availability=async()=>"downloadable";
    assert.equal(await localPlan("security",["cloud security"],signal),undefined);
    assert.equal(closed,2);
  } finally { delete globalThis.LanguageModel; }
});
