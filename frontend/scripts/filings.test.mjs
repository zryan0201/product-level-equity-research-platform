import test from "node:test";
import assert from "node:assert/strict";
import {businessText,issuerIndex,competition} from "../server/edgar.mjs";
import {mergeListings} from "../src/lib/market.ts";
import {filingExcerpts} from "../src/lib/filingSignals.ts";
import {compareFilings} from "../src/lib/filingComparison.ts";
import {scoreReport,presets} from "../src/lib/similarity.ts";
import {briefFields} from "../src/lib/briefExport.ts";

const query={peer:"BBB",left:"",right:""};
const text="We provide online brokerage and trading services to individual investors.";
const issuer=(ticker,cik,name)=>({ticker,cik,name,exchange:"Nasdaq"});
const left=issuer("AAA",10,"Anchor Industries");
const right=issuer("BBB",20,"Listed Example Corp");
const directory={version:1,asOf:new Date().toISOString(),core:{AAA:10},listings:[left,right]};
function report(issuer,text){
  const accession="0000123456-26-000123";
  return {issuer,text,retrieved:directory.asOf,named:[],filing:{form:"10-K",accession,
    sha256:"f".repeat(64),date:"2026-01-01",
    url:"https://www.sec.gov/Archives/edgar/data/"+issuer.cik+"/000012345626000123/main.htm"}};
}
const tools={listed:i=>i.cik>0,mode:()=>"fixture",report:async t=>report(t==="AAA"?left:right,text)};
const run=(q=query,overrides={},signal=new AbortController().signal)=>
  compareFilings({ticker:left.ticker},q,{...tools,...overrides},signal,()=>{});

test("same screen across listings: exact titles resolve to the right supported product but never cross CIKs",()=>{
  const amzn=issuer("AMZN",1018724,"Amazon");
  const m={...directory,listings:[...directory.listings,amzn]};
  const [hit]=mergeListings(m,"Amazon S3",[]);
  assert.equal(hit.webProductId,"s3");
  assert.equal(hit.listing.cik,amzn.cik);
  assert.equal(mergeListings(m,"AAA",[],true)[0].listing.cik,10);
  const recycled={...m,core:{...m.core,AMZN:null}};
  assert.deepEqual(mergeListings(recycled,"Amazon S3",[{ticker:"AMZN",name:"Old profile"}]),[]);
  assert.equal(mergeListings(m,"S3",[]).length,0);
});

test("filing comparison preserves both identities, weight choices and distinct export semantics",async()=>{
  const result=await run();
  assert.equal(result.requests,2);
  assert.equal(result.findings[0].similarity.percent,100);
  assert.deepEqual(result.findings[0].similarity.rows[0].sourceIndexes,[0,1]);
  const updated=scoreReport(result,{weights:presets.Deployment,shortlist:["BBB"]});
  const doc=briefFields(updated);
  assert.equal(doc.agent_review.criteria.method,"filing-overlap-v1");
  assert.equal(doc.selected_filing_comparisons[0].ticker,"BBB");
  assert(!doc.selected_comparables);
  assert(!updated.findings[0].product);
});

test("an exact phrase cannot silently broaden; reject negation, partial words and advertising by competitors",async()=>{
  assert.equal((await run({...query,left:"Product 4.1"})).status,"partial");
  assert.equal(filingExcerpts("We offer Product 4x1 through online brokerage services for investors.","Product 4.1").length,0);
  assert.equal(filingExcerpts(text,"broker").length,0);
  assert.equal(filingExcerpts("Our competitors provide online brokerage and trading services to investors.","").length,0);
  assert.equal(filingExcerpts("We do not offer online brokerage and trading services to investors.","").length,0);
  assert.equal(filingExcerpts(text,"BROKERAGE").length,1);
});

test("matching channels and customers do not establish shared activities",async()=>{
  const other="We provide online insurance services for individual investors.";
  const r=await run(query,{report:async t=>t==="AAA"?report(left,text):report(right,other)});
  assert.equal(r.findings[0].similarity.percent,null);
  assert.equal(r.findings[0].similarity.coverage,100);
});

test("same issuer, missing filings, forged identities, invalid tickers and cancelled comparisons fail closed",async()=>{
  for(const override of [
    {listed:()=>false},{report:async()=>report(left,text)},
    {report:async t=>report({...left,ticker:t},text)},
    {report:async()=>{throw Error("unavailable");}},
  ]) {
    const r=await run(query,override);
    assert.equal(r.status,"partial");
    assert(!r.criteria);
  }
  await assert.rejects(run({...query,peer:"AAA"}),/scope/);
  await assert.rejects(run({...query,peer:"../BBB"}),/scope/);
  await assert.rejects(run(query,{},AbortSignal.abort()),{name:"AbortError"});
});

test("skip table-of-contents and risk text across dashed section headings",()=>{
  const html="<p>Item 1. Business</p><p>Item 1A. Risk Factors</p><p>Item 1&mdash;Business</p><p>"+text+
    "</p><p>Item 1A&mdash;Risk Factors</p><p>We operate security systems for risk monitoring.</p>";
  const body=businessText(html);
  assert(body.includes(text));
  assert(!body.includes("security"));
});

test("directory-only issuers need a unique multiword name in a competitive passage",()=>{
  const line="Our competitors include Listed Example and Solo.";
  const index=entries=>issuerIndex({...directory,listings:[...directory.listings,...entries]},Date.now());
  assert.deepEqual(competition(line,index([issuer("CCC",30,"Solo Inc")]),10).map(p=>p.ticker),["BBB"]);
  assert.deepEqual(competition(line,index([issuer("DDD",40,"Listed Example Inc")]),10),[]);
});
