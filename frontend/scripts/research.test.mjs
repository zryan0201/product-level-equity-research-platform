import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";
import { readSnapshot as load } from "./backend-fixtures.mjs";

const source=readFileSync(new URL("../src/lib/research.ts",import.meta.url),"utf8");
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
const {buildOfferings,buildAnchors,scenarioBlockReason,calculateSensitivity,safeSourceUrl,researchBrief,observedValue,matchResearchCompanies}=await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);
const profiles=load("offering_profiles").companies;
const information=load("company_information").companies;
const revenues=load("product_revenue").companies;
const localSource=readFileSync(new URL("../src/lib/localResearch.ts",import.meta.url),"utf8");
const localJs=ts.transpileModule(localSource,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
const {isTradeRequest,rankLocalEvidence}=await import(`data:text/javascript;base64,${Buffer.from(localJs).toString("base64")}`);

test("local evidence retrieval separates company filings, product revenue and investment advice",()=>{
  const entries=[
    {id:"filing",topic:"filing",title:"Q3 SEC company revenue",text:"Consolidated company revenue, not product revenue"},
    {id:"revenue",topic:"revenue",title:"Product revenue not separately verified",text:"No named revenue figure"},
    {id:"offering",topic:"offering",title:"AIP",text:"Official description"},
    {id:"compare",topic:"comparison",title:"Alternative offering",text:"Analyst inference"},
  ];
  assert.deepEqual(rankLocalEvidence("Product revenue",entries).map(x=>x.id),["revenue"]);
  assert.equal(rankLocalEvidence("最近公司财报",entries)[0].id,"filing");
  assert.deepEqual(rankLocalEvidence("产品对比",entries).map(x=>x.id),["compare"]);
  assert.deepEqual(rankLocalEvidence("Quarterly SEC filing", [
    {id:"offering",topic:"offering",title:"Product",text:"See SEC filing"},
  ]),[]);
  assert.equal(rankLocalEvidence("AIP",entries)[0].id,"offering");
  assert.deepEqual(rankLocalEvidence("jupiter zxkwfj",entries),[]);
  assert(isTradeRequest("这个股票可以买入吗"));
  assert.deepEqual(rankLocalEvidence("Should I buy based on this revenue?",entries),[]);
});
function offering(ticker) {return buildOfferings({...profiles[ticker],status:"available"},information[ticker])[0];}
function anchors(ticker,o=offering(ticker)) {return buildAnchors(o,{...profiles[ticker],status:"available"},information[ticker],revenues[ticker]);}

test("entire company universe adapts without inventing product identities",()=>{
  assert(Object.keys(information).length>=750);
  assert.deepEqual(Object.keys(information).sort(),Object.keys(revenues).sort());
  for(const [ticker,raw] of Object.entries(information)) {
    const scopes=new Map(revenues[ticker].named_scopes.map(s=>[s.scope_id,s]));
    const info={...raw,offerings:raw.offerings.map(o=>({...o,reported_revenue_references:o.revenue_scope_ids.flatMap(id=>scopes.has(id) ? [scopes.get(id)] : [])}))};
    const p=profiles[ticker] ? {...profiles[ticker],status:"available"} : null;
    const list=buildOfferings(p,info);
    assert.equal(list.length,p ? p.offerings.length : info.offerings.length,ticker);
    assert.equal(new Set(list.map(o=>o.id)).size,list.length,ticker);
    for(const o of list.length ? list : [undefined]) {
      const aa=buildAnchors(o,p,info,revenues[ticker]);
      assert(aa.every(a=>["named_reference","reporting_context"].includes(a.relation)));
      if(!o?.references.length) assert(!aa.some(a=>a.relation==="named_reference"),ticker);
    }
  }
});
test("company lookup covers the whole universe, including names, punctuation and ticker priority",()=>{
  const companies=Object.values(information);
  for(const company of companies) assert.equal(matchResearchCompanies(companies,` ${company.ticker.toLowerCase()} `)[0].ticker,company.ticker);
  assert.equal(matchResearchCompanies(companies,"palantir")[0].ticker,"PLTR");
  assert.deepEqual(matchResearchCompanies(companies,""),[]);
  assert.deepEqual(matchResearchCompanies(companies,"not a real company abcxyz"),[]);
  const sample=[{ticker:"BRK.B",company_name:"Berkshire"},{ticker:"B",company_name:"Example"}];
  assert.equal(matchResearchCompanies(sample,"b")[0].ticker,"B");
  assert.equal(matchResearchCompanies(sample,"BRK.B")[0].ticker,"BRK.B");
});
test("general-company segment and geographic observations are context, not inferred product revenue",()=>{
  const info=information.AAPL;
  const aa=buildAnchors(undefined,null,info,revenues.AAPL);
  assert.deepEqual(new Set(aa.map(a=>a.granularity)),new Set(info.revenue_observations.map(r=>r.dimension)));
  assert(aa.some(a=>a.granularity==="geography"));
  assert(aa.some(a=>a.granularity==="product_service_category"));
  assert(aa.every(a=>a.relation==="reporting_context" && !a.observation.inherit_numeric_to_children));
  for(const r of info.revenue_observations) assert(aa.some(a=>a.scopeId===r.scope_id && a.observation.period_start===r.period_start && a.observation.period_end===r.period_end && a.observation.revenue_amount===r.revenue_amount));
});
test("general evidence retains lower bounds, unsupported methods and XBRL provenance",()=>{
  const raw=information.AAPL.revenue_observations[0];
  const info={...information.AAPL,revenue_observations:[{...raw,lower_bound:10,revenue_amount:null,value_qualifier:"strict_lower_bound",xbrl_context:"original-context"}]};
  const [a]=buildAnchors(undefined,null,info,null);
  assert.match(scenarioBlockReason(a),/lower bound/);
  assert.equal(a.observation.xbrl_context,"original-context");
  const [b]=buildAnchors(undefined,null,{...info,revenue_observations:[{...raw,method:"segment_allocated"}]},null);
  assert.match(scenarioBlockReason(b),/not eligible/);
});
test("named references do not prevent fallback reporting context when information is unavailable",()=>{
  const ref=revenues.NVDA.named_scopes[0]; assert(ref);
  const aa=buildAnchors({references:[ref]},null,null,revenues.AAPL);
  assert(aa.some(a=>a.relation==="named_reference"));
  assert(aa.some(a=>a.relation==="reporting_context"));
});
test("Palantir AIP preserves component-level comparison and uncertainty",()=>{
  const o=offering("PLTR"); const p=o.peers[0];
  assert.equal(p.anchor,"AIP Chatbot Studio"); assert.equal(p.status,"inferred");
  assert.equal(p.substitution,"Not validated"); assert.equal(o.references.length,0);
  assert(anchors("PLTR").some(a=>a.name==="Commercial"));
  assert(anchors("PLTR").some(a=>a.granularity==="geography"));
  assert(anchors("PLTR").every(a=>a.relation==="reporting_context"));
});
test("partner relationships stay separate from competition",()=>{
  const o=offering("ACN");
  assert(o.peers.some(p=>p.status==="ecosystem"));
  assert(o.peers.filter(p=>p.status==="ecosystem").every(p=>p.substitution==="Not asserted"));
});
test("machine candidate never becomes a reviewed substitute",()=>{
  const info=Object.values(information).find(p=>p.comparable_candidates.length && !profiles[p.ticker]);
  assert(info);
  const o=buildOfferings(null,info).find(o=>o.peers.length);
  assert(o.peers.every(p=>p.status==="candidate" && p.substitution==="Not validated"));
});
test("Azure lower bound cannot become a point or scenario baseline",()=>{
  const aa=anchors("MSFT"); const a=aa.find(a=>a.observation.lower_bound!=null);
  assert(a); assert(observedValue(a.observation).startsWith("> "));
  assert.match(scenarioBlockReason(a),/lower bound/);
  assert.equal(calculateSensitivity(a,10,10,true),null);
});
test("Blackwell reported family revenue is not inherited by models",()=>{
  const aa=anchors("NVDA"); const named=aa.filter(a=>a.relation==="named_reference");
  assert(named.length); assert(named.every(a=>a.name==="NVIDIA Blackwell"));
  assert(named.every(a=>!a.observation.inherit_numeric_to_children));
  assert(!named.some(a=>a.name.includes("GB200")));
});
test("scenario requires explicit acknowledgement and remains a same-scope calculation",()=>{
  const a=anchors("PLTR").find(a=>!scenarioBlockReason(a));
  assert(a); assert.equal(calculateSensitivity(a,10,5,false),null);
  const result=calculateSensitivity(a,10,5,true);
  assert.equal(result.result,a.observation.revenue_amount*1.1*1.05);
  assert.equal(result.scope,a.name); assert.equal(result.periodEnd,a.observation.period_end);
  assert.equal(result.classification,"user_assumption_sensitivity_not_forecast");
  const identity=calculateSensitivity(a,0,0,true);
  assert.equal(identity.result,identity.baseline); assert.equal(identity.change,0);
});
test("negative, zero, nonfinite and nonreported amounts fail closed",()=>{
  const a=anchors("PLTR").find(a=>!scenarioBlockReason(a));
  for(const amount of [null,-1,0,NaN,Infinity]) assert(scenarioBlockReason({...a,observation:{...a.observation,revenue_amount:amount}}));
  assert(scenarioBlockReason({...a,observation:{...a.observation,method:"segment_allocated"}}));
  assert(scenarioBlockReason({...a,observation:{...a.observation,value_qualifier:"model_estimate"}}));
  for(const value of [-51,51,NaN,Infinity]) assert.equal(calculateSensitivity(a,value,0,true),null);
  for(const value of [-31,31,NaN,Infinity]) assert.equal(calculateSensitivity(a,0,value,true),null);
});
test("scenario needs valid provenance and reporting boundaries",()=>{
  const a=anchors("PLTR").find(a=>!scenarioBlockReason(a));
  for(const patch of [{source_url:"javascript:alert(1)"},{source_quote:""},{period_type:"YTD"},{currency:""},{period_start:a.observation.period_end}]) {
    assert(scenarioBlockReason({...a,observation:{...a.observation,...patch}}));
  }
});
test("source URLs cannot execute scripts or include credentials",()=>{
  assert.equal(safeSourceUrl("javascript:alert(1)"),undefined);
  assert.equal(safeSourceUrl("https://user:password@example.com"),undefined);
  assert.equal(safeSourceUrl("https://www.sec.gov/Archives/a.htm"),"https://www.sec.gov/Archives/a.htm");
});
test("research export retains baseline evidence and never calls a scenario a forecast",()=>{
  const o=offering("PLTR"), aa=anchors("PLTR",o), a=aa.find(a=>!scenarioBlockReason(a));
  const brief=researchBrief("PLTR",o,aa,calculateSensitivity(a,-10,5,true),a);
  assert.equal(brief.scenario_baseline.observation.source_sha256,a.observation.source_sha256);
  assert.equal(brief.policy.scenario_is_forecast,false);
  assert.equal(brief.policy.product_allocation_performed,false);
  assert.equal(brief.policy.missing_revenue_is_zero,false);
});
test("adaptation leaves all input snapshots unchanged",()=>{
  const before=JSON.stringify(profiles);
  for(const t of Object.keys(profiles)) anchors(t);
  assert.equal(JSON.stringify(profiles),before);
  assert.deepEqual(buildOfferings(null,null),[]);
  assert.deepEqual(buildAnchors(undefined,null,null,null),[]);
});
