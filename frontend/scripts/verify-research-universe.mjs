import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {createRequire} from "node:module";
import ts from "typescript";
import {databasePath, protectedSnapshotPaths} from "./backend-fixtures.mjs";

const require=createRequire(import.meta.url);
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base=process.env.UI_BASE || "http://127.0.0.1:5173";
const api=process.env.API_BASE || "http://127.0.0.1:8000";
const out=path.resolve(process.env.VERIFY_OUT || "verification/research-universe");fs.mkdirSync(out,{recursive:true});
const compiled=ts.transpileModule(fs.readFileSync("src/lib/research.ts","utf8"),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2020}}).outputText;
const {buildOfferings,buildAnchors,scenarioBlockReason,matchResearchCompanies}=await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`);
const protectedFiles=protectedSnapshotPaths();
const hashes=()=>Object.fromEntries(protectedFiles.map(f=>[f,createHash("sha256").update(fs.readFileSync(f)).digest("hex")]));
const before=hashes();
const canonical=JSON.parse(execFileSync("sqlite3",["-readonly","-json",databasePath,"SELECT ticker FROM companies ORDER BY ticker"],{encoding:"utf8"})).map(r=>r.ticker).sort();
const coverageResponse=await fetch(`${api}/company-information/coverage`);assert(coverageResponse.ok);
const coverage=await coverageResponse.json();
assert.deepEqual(coverage.companies.map(c=>c.ticker).sort(),canonical,"Directory must match the canonical database, not just the evidence subset");
for(const c of coverage.companies) assert.equal(matchResearchCompanies(coverage.companies,c.ticker)[0].ticker,c.ticker);
const browser=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL || "chrome"});
const rows=[],failures=[];let next=0;
const views=[
  ["compare","Company & product comparable library"],
  ["revenue","What the numbers actually cover"],
  ["scenario","Your revenue scenario"],
  ["evidence","Evidence readiness"],
];
async function worker() {
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  const page=await context.newPage();page.setDefaultTimeout(15000);
  let errors=[];page.on("pageerror",e=>errors.push(e.message));
  try {
    while(next<canonical.length) {
      const ticker=canonical[next++];errors=[];
      const started=Date.now();const record={ticker,api_checks:0,views_checked:0,status:"fail"};
      try {
        const root=`/companies/${encodeURIComponent(ticker)}`;
        const paths=[root,`${root}/offerings`,`${root}/information`,`${root}/product-revenue`];
        const responses=paths.map(p=>page.waitForResponse(r=>r.url()===`${api}${p}`));
        const libraryResponse=page.waitForResponse(r=>r.url()===`${api}${root}/comparison-library`);
        await page.goto(`${base}/research/${encodeURIComponent(ticker)}`,{waitUntil:"domcontentloaded"});
        const bodies=[];
        for(const response of await Promise.all(responses)) {assert(response.ok(),`${response.url()}: ${response.status()}`);bodies.push(await response.json());record.api_checks++;}
        const [company,profile,info,revenue]=bodies;
        for(const payload of [profile,info,revenue]) assert.equal(payload.ticker,ticker);
        const heading=page.locator(".research-heading");await heading.waitFor();
        assert.equal(await heading.getAttribute("data-research-ticker"),ticker);
        assert.equal(await heading.locator("h1").textContent(),company.company.name);
        const offerings=buildOfferings(profile,info);
        const anchors=buildAnchors(offerings[0],profile,info,revenue);
        assert.equal(await page.getByRole("navigation",{name:"Research offerings"}).getByRole("button").count(),offerings.length);
        const allAnchors=offerings.length ? offerings.flatMap(o=>buildAnchors(o,profile,info,revenue)) : anchors;
        const named=new Set(allAnchors.filter(a=>a.relation==="named_reference").map(a=>a.id));
        const eligible=new Set(allAnchors.filter(a=>!scenarioBlockReason(a)).map(a=>a.id));
        for(const [view,title] of views) {
          await page.locator(`#research-tab-${view}`).evaluate(b=>b.click());
          if (view==="compare" && offerings.length) {
            await page.getByRole("button",{name:"Complete comparable library",exact:true}).click();
          }
          await page.getByRole("tabpanel").getByRole("heading",{name:title,exact:true}).waitFor();
          if(view==="compare") {
            const filingLink=page.getByRole("tabpanel").getByRole("link",{name:"Compare filings",exact:true});
            const url=new URL(await filingLink.getAttribute("href"),base);
            assert.equal(url.pathname,"/research/"+encodeURIComponent(ticker));
            assert.equal(url.searchParams.get("agent"),"filings");
            const response=await libraryResponse;assert(response.ok());const library=await response.json();
            assert.equal(library.ticker,ticker);record.api_checks++;
            Object.assign(record,{legacy_company_records:library.summary.legacy_company_records,
              legacy_product_records:library.summary.legacy_product_records,comparison_groups:library.summary.relationship_groups,
              audit_only_groups:library.summary.audit_only_groups});
            await page.getByLabel("Search comparable library").waitFor();
          }
          assert.equal(await page.locator(`#research-tab-${view}`).getAttribute("aria-selected"),"true");
          assert.equal(await page.locator(".research-scenario-result").count(),0,"No automatic scenario result");
          if(view==="revenue" && anchors.length) assert(await page.locator(".research-revenue-row").count()>0);
          const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);assert(!overflow,`${view}: horizontal overflow`);
          record.views_checked++;
        }
        assert.deepEqual(errors,[],"Browser errors");
        Object.assign(record,{company_name:company.company.name,subsector:company.company.subsector_label,
          named_offerings:offerings.length,editorial_profile:profile.status==="available",
          inferred_comparisons:offerings.reduce((n,o)=>n+o.peers.filter(p=>p.status==="inferred").length,0),
          candidate_comparisons:offerings.reduce((n,o)=>n+o.peers.filter(p=>p.status==="candidate").length,0),
          named_revenue_observations:named.size,reporting_context_observations:anchors.filter(a=>a.relation==="reporting_context").length,
          reporting_dimensions:[...new Set(anchors.filter(a=>a.relation==="reporting_context").map(a=>a.granularity))].sort().join(";"),
          eligible_sensitivity_baselines:eligible.size,status:"pass"});
      } catch(error) {
        record.error=String(error);failures.push({ticker,error:String(error),browser_errors:errors});
        await page.screenshot({path:path.join(out,`failure-${ticker.replace(/[^a-z0-9]/gi,"_")}.png`)}).catch(()=>{});
      }
      record.elapsed_ms=Date.now()-started;rows.push(record);
      if(rows.length%50===0 || rows.length===canonical.length) console.log(`${rows.length}/${canonical.length} companies verified; ${failures.length} failures`);
    }
  } finally {await context.close();}
}
try {await Promise.all([worker(),worker(),worker()]);} finally {await browser.close();}
const unchanged=JSON.stringify(hashes())===JSON.stringify(before);
const count=(predicate)=>rows.filter(predicate).length;
const summary={tested_at:new Date().toISOString(),base,api,canonical_companies:canonical.length,companies_tested:rows.length,
  companies_passed:count(r=>r.status==="pass"),api_checks:rows.reduce((n,r)=>n+r.api_checks,0),view_checks:rows.reduce((n,r)=>n+r.views_checked,0),
  with_named_offerings:count(r=>r.named_offerings>0),with_editorial_profiles:count(r=>r.editorial_profile),
  with_reporting_context:count(r=>r.reporting_context_observations>0),with_named_revenue_references:count(r=>r.named_revenue_observations>0),
  with_eligible_sensitivity_baselines:count(r=>r.eligible_sensitivity_baselines>0),with_inferred_comparisons:count(r=>r.inferred_comparisons>0),
  with_candidate_comparisons:count(r=>r.candidate_comparisons>0),protected_inputs_unchanged:unchanged,
  with_legacy_company_peers:count(r=>r.legacy_company_records>0),with_legacy_product_matches:count(r=>r.legacy_product_records>0),
  legacy_company_records:rows.reduce((n,r)=>n+(r.legacy_company_records||0),0),
  legacy_product_records:rows.reduce((n,r)=>n+(r.legacy_product_records||0),0),
  comparison_groups:rows.reduce((n,r)=>n+(r.comparison_groups||0),0),
  limitations:["Passing means route, API and view functionality, not exhaustive or equally deep evidence.","All four views rendered for every canonical company; detailed interactions are in verify-research.mjs.","Comparison candidates are not validated substitutes; sensitivity is not a fitted forecast."]};
rows.sort((a,b)=>a.ticker.localeCompare(b.ticker));
fs.writeFileSync(path.join(out,"verification.json"),JSON.stringify({summary,failures,companies:rows,protected_input_sha256:before},null,2));
const columns=[...new Set(rows.flatMap(r=>Object.keys(r)))];const csv=v=>`"${String(v??"").replaceAll('"','""')}"`;
fs.writeFileSync(path.join(out,"company_research_coverage.csv"),[columns.join(","),...rows.map(r=>columns.map(c=>csv(r[c])).join(","))].join("\n")+"\n");
console.log(JSON.stringify(summary,null,2));
assert(unchanged,"Source snapshots or legacy database changed");assert.equal(failures.length,0,JSON.stringify(failures));assert.equal(rows.length,canonical.length);
