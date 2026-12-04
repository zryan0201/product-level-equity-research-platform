import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import ts from "typescript";
import { readSnapshot as load } from "./backend-fixtures.mjs";
const compile=src=>`data:text/javascript;base64,${Buffer.from(ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText).toString("base64")}`;
const researchURL=compile(fs.readFileSync("src/lib/research.ts","utf8"));
const research=await import(researchURL);
const m=await import(compile(fs.readFileSync("src/lib/scenarios.ts","utf8").replace('from "./research"',`from "${researchURL}"`)));
const profiles=load("offering_profiles").companies, info=load("company_information").companies, revenue=load("product_revenue").companies;
const anchors=research.buildAnchors(undefined,{...profiles.PLTR,status:"available"},info.PLTR,revenue.PLTR);
const anchor=anchors.find(a=>a.name==="Commercial" && a.observation.period_type==="FY" && a.observation.period_end==="2025-12-31");assert(anchor);
const asOf="2026-10-05", target=m.futurePeriods(anchor,asOf)[0];
function scenario(overrides={}) {return {id:"test-1",ticker:"PLTR",name:"My view",note:"My assumptions",createdAt:"2026-10-05T12:00:00.000Z",updatedAt:"2026-10-05T12:00:00.000Z",anchor,offering:{id:"PLTR:aip",name:"AIP"},target,activity:10,price:5,...overrides};}
const altered=changes=>({...anchor,observation:{...anchor.observation,...changes}});
const encoded=rows=>JSON.stringify({schemaVersion:1,ticker:"PLTR",scenarios:rows});

test("future windows keep annual and quarterly scopes separate with explicit assumed dates",()=>{
  assert.deepEqual(target,{start:"2026-01-01",end:"2026-12-31"});
  const q=altered({period_type:"Q",period_start:"2026-07-01",period_end:"2026-09-30",source_filed_date:"2026-10-01"});
  assert.deepEqual(m.futurePeriods(q,asOf)[0],{start:"2026-10-01",end:"2026-12-31"});
  const leap=altered({period_type:"FY",period_start:"2023-03-01",period_end:"2024-02-29",source_filed_date:"2024-03-10"});
  assert.deepEqual(m.futurePeriods(leap,"2024-10-01")[0],{start:"2024-03-01",end:"2025-02-28"});
});
test("partial periods, impossible dates and future filings fail closed",()=>{
  for(const changes of [{period_type:"Q",period_start:"2025-01-01",period_end:"2025-06-30"},
    {period_start:"2025-02-30"},{period_end:"2027-12-31"},{source_filed_date:"2027-01-01"},
    {period_type:"FY",period_start:"2025-07-01"}]) {
    const a=altered(changes);assert(m.futureBaselineReason(a,asOf));assert.deepEqual(m.futurePeriods(a,asOf),[]);
  }
});
test("explicit target and acknowledgement required; no compounding or annualization",()=>{
  assert.equal(m.calculateProjection(anchor,null,10,5,true,asOf),null);
  assert.equal(m.calculateProjection(anchor,target,10,5,false,asOf),null);
  assert.equal(m.calculateProjection(anchor,{start:"2025-01-01",end:"2025-12-31"},10,5,true,asOf),null);
  const result=m.calculateProjection(anchor,target,10,5,true,asOf);
  assert.equal(result.result,anchor.observation.revenue_amount*1.1*1.05);
  assert.equal(result.classification,"user_assumption_revenue_scenario");assert.equal(result.isModelForecast,false);
  assert.equal(m.calculateProjection(anchor,m.futurePeriods(anchor,asOf)[3],10,5,true,asOf).result,result.result);
  assert.equal(m.calculateProjection(anchor,target,Infinity,0,true,asOf),null);
});
test("no lower-bound conversion, allocation, missing evidence or invented revenue",()=>{
  for(const changes of [{lower_bound:1,revenue_amount:null},{method:"segment_allocated"},{source_url:"javascript:alert(1)"},{source_quote:""},{revenue_amount:0}])
    assert.equal(m.calculateProjection(altered(changes),target,10,5,true,asOf),null);
  const result=m.scenarioExport("PLTR",[scenario()],anchors);
  assert.equal(result.policy.productAllocation,false);assert.equal(result.policy.competitorAttribution,false);
  assert.equal(result.scenarios[0].anchor.relation,"reporting_context");
});
test("comparison identity includes company, exact baseline, currency and future window",()=>{
  const s=scenario(),key=m.comparisonKey(s);
  assert.equal(m.comparisonKey({...s,activity:30,name:"Upside"}),key);
  for(const patch of [{ticker:"NVDA"},{target:m.futurePeriods(anchor,asOf)[1]},
    {anchor:altered({currency:"EUR"})},{anchor:altered({revenue_amount:anchor.observation.revenue_amount+1})},
    {anchor:{...anchor,scopeId:"different"}}])assert.notEqual(m.comparisonKey({...s,...patch}),key);
});
test("saved results require unchanged current evidence, and preserve past views as historical",()=>{
  const s=scenario();assert(m.savedProjection(s,anchors));
  assert.equal(m.savedProjection(s,[]),null);
  assert.equal(m.savedProjection(s,[altered({revenue_amount:123})]),null);
  assert.equal(m.scenarioExport("PLTR",[s],[]).scenarios[0].result,null);
  assert.equal(m.savedProjection(s,anchors).asOf,"2026-10-05");
});
test("storage validation rejects corrupt, foreign, duplicate and unsupported books",()=>{
  assert.deepEqual(m.parseScenarioBook(null,"PLTR"),[]);
  assert.deepEqual(m.parseScenarioBook(encoded([scenario()]),"PLTR"),[scenario()]);
  for(const raw of ["broken",encoded([scenario(),scenario()]),JSON.stringify({schemaVersion:2,ticker:"PLTR",scenarios:[]}),
    encoded([scenario({ticker:"NVDA"})]),encoded([scenario({activity:100})]),encoded([scenario({name:""})]),
    encoded([scenario({target:{start:"2025-01-01",end:"2025-12-31"}})]),encoded([scenario({anchor:{}})])])
    assert.throws(()=>m.parseScenarioBook(raw,"PLTR"));
});
test("storage reads fresh data, enforces limits and never overwrites on validation failure",()=>{
  let value=null;const storage={getItem:()=>value,setItem:(k,v)=>value=v};
  m.updateScenarioBook(storage,"PLTR",{save:scenario()});
  m.updateScenarioBook(storage,"PLTR",{save:scenario({id:"second",name:"Upside"})});
  assert.equal(m.parseScenarioBook(value,"PLTR").length,2);
  m.updateScenarioBook(storage,"PLTR",{save:scenario({name:"Edited"})});
  assert.equal(m.parseScenarioBook(value,"PLTR").length,2);
  m.updateScenarioBook(storage,"PLTR",{remove:"second"});assert.equal(m.parseScenarioBook(value,"PLTR").length,1);
  const before=value;assert.throws(()=>m.updateScenarioBook(storage,"PLTR",{save:scenario({activity:90})}));assert.equal(value,before);
  for(let i=1;i<12;i++)m.updateScenarioBook(storage,"PLTR",{save:scenario({id:`id-${i}`})});
  assert.throws(()=>m.updateScenarioBook(storage,"PLTR",{save:scenario({id:"extra"})}));
  assert.equal(m.parseScenarioBook(value,"PLTR").length,12);
  assert.throws(()=>m.updateScenarioBook({getItem:()=>null,setItem:()=>{throw new Error("Quota exceeded");}},"PLTR",{save:scenario()}));
});
test("all-company anchors produce only valid future periods or explicit gaps",()=>{
  let eligible=0;
  for(const [ticker,information] of Object.entries(info)) {
    const p=profiles[ticker]?{...profiles[ticker],status:"available"}:null;
    const list=research.buildOfferings(p,information);
    const aa=research.buildAnchors(list[0],p,information,revenue[ticker]);
    for(const a of aa) {
      const periods=m.futurePeriods(a,asOf);
      if(periods.length){eligible++;assert.equal(periods.length,4);assert(!m.futureBaselineReason(a,asOf));
        for(const t of periods){assert(t.end>asOf && t.start>a.observation.period_end);assert(m.calculateProjection(a,t,0,0,true,asOf));}}
    }
  }
  assert(eligible>500);
});
