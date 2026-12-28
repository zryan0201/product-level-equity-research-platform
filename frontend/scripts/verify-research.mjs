import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {protectedSnapshotPaths} from "./backend-fixtures.mjs";

const require=createRequire(import.meta.url);
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base=process.env.UI_BASE || "http://127.0.0.1:5175";
const api=process.env.API_BASE || "http://127.0.0.1:8011";
const out=path.resolve(process.env.VERIFY_OUT || "verification/research"); fs.mkdirSync(out,{recursive:true});
const protectedFiles=protectedSnapshotPaths();
const hashes=()=>Object.fromEntries(protectedFiles.map(f=>[f,createHash("sha256").update(fs.readFileSync(f)).digest("hex")]));
const before=hashes();
const browser=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL || "chrome"});
const context=await browser.newContext({viewport:{width:1440,height:1050},acceptDownloads:true});
const page=await context.newPage();
page.setDefaultTimeout(15000);
const errors=[], checks=[]; page.on("pageerror",e=>errors.push(e.message));
const heading=()=>page.locator(".research-offering-head h2");
async function open(ticker,query="") {await page.goto(`${base}/research/${ticker}${query}`);await heading().waitFor();}
async function tab(name) {
  await page.getByRole("tab",{name,exact:true}).click();
  await page.getByRole("tab",{name,exact:true,selected:true}).waitFor();
}
async function overflow(label) {const w=await page.evaluate(()=>({viewport:innerWidth,page:document.documentElement.scrollWidth,offenders:[...document.querySelectorAll("body *")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(e=>({tag:e.tagName,class:e.className,right:e.getBoundingClientRect().right}))}));assert(w.page<=w.viewport+1,`${label}: ${JSON.stringify(w)}`);}
async function shot(name) {await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(out,`${name}.png`),fullPage:true});}
async function check(name,fn) {await fn();checks.push({name,status:"pass"});console.log("PASS",name);}
try {
  await check("Palantir comparison retains precise component, differences and uncertainty",async()=>{
    await open("PLTR");assert.equal(await heading().textContent(),"AIP");
    assert(await page.getByRole("heading",{name:"AIP Chatbot Studio",exact:true}).isVisible());
    assert(await page.getByText("Partial functional overlap",{exact:true}).isVisible());
    assert((await page.locator(".research-comparison-details").textContent()).includes("Not validated"));
    await page.locator(".research-band > .research-source-record").last().locator("summary").click();
    assert(await page.locator(".research-source-record[open] a").count()>0);
    await overflow("desktop comparison");await shot("desktop-comparison");
  });
  await check("Offering selection, URL replay and private-company comparison",async()=>{
    await page.getByLabel("Filter research offerings").fill("Foundry");
    await page.getByRole("navigation",{name:"Research offerings"}).getByRole("button",{name:/Foundry/}).click();
    await page.waitForURL(url=>url.searchParams.get("offering")==="PLTR:foundry");
    await page.locator(".research-comparison-head").getByRole("heading",{name:"Lakeflow",exact:true}).waitFor();
    assert(await page.getByText("No public ticker assigned in this profile").isVisible());
    assert(page.url().includes("PLTR%3Afoundry"));await page.reload();await heading().waitFor();
    assert.equal(await heading().textContent(),"Foundry");
  });
  await check("Named revenue missingness is not a company revenue allocation",async()=>{
    await tab("Revenue boundaries");
    await page.getByRole("button",{name:"Named references",exact:true}).click();
    assert(await page.getByRole("heading",{name:"No named-scope disclosure available here"}).isVisible());
    await page.getByRole("button",{name:"Broader context",exact:true}).click();
    assert(await page.locator(".research-revenue-row").count()>0);
    assert((await page.locator("#research-panel").textContent()).includes("not an allocation to Foundry"));
  });
  await check("Scenario requires acknowledgement, calculates correctly and exports provenance",async()=>{
    await tab("Your scenario");
    assert.equal(await page.locator(".research-scenario-result").count(),0);
    const options=await page.getByLabel("Sensitivity baseline").locator("option").evaluateAll(els=>els.map(e=>({value:e.value,label:e.textContent})));
    const selected=options.find(o=>o.label.includes("Commercial")&&o.label.includes("FY"));assert(selected);
    await page.getByLabel("Sensitivity baseline").selectOption(selected.value);
    await page.getByLabel("Future scenario window").selectOption({index:1});
    await page.getByLabel("Activity change percent").focus();for(let i=0;i<10;i++)await page.keyboard.press("ArrowRight");
    await page.getByLabel("Realized price change percent").focus();for(let i=0;i<5;i++)await page.keyboard.press("ArrowRight");
    assert.equal(await page.locator(".research-scenario-result").count(),0);
    await page.getByRole("checkbox").check();
    assert((await page.locator(".research-scenario-result").textContent()).includes("15.50%"));
    await page.getByLabel("Scenario name",{exact:true}).fill("Research walkthrough");
    const [download]=await Promise.all([page.waitForEvent("download"),page.getByRole("button",{name:"Export scenario",exact:true}).click()]);
    const filename=path.join(out,download.suggestedFilename());await download.saveAs(filename);
    const brief=JSON.parse(fs.readFileSync(filename));
    const scenario=brief.scenarios[0];
    assert.equal(scenario.result.activityPercent,10);assert.equal(scenario.result.realizedPricePercent,5);
    assert.equal(brief.policy.isModelForecast,false);assert(scenario.anchor.observation.source_url);
    assert.equal(scenario.result.result,scenario.result.baseline*1.1*1.05);
    assert(scenario.target.end>new Date().toISOString().slice(0,10));
    await shot("desktop-sensitivity");
    await page.getByLabel("Reset assumptions").click();assert.equal(await page.locator(".research-scenario-result").count(),0);
    assert.equal(await page.getByLabel("Activity change percent").inputValue(),"0");
  });
  await check("Azure strict lower bound blocks scenario point calculation",async()=>{
    await open("MSFT","?view=scenario");
    const options=await page.getByLabel("Sensitivity baseline").locator("option").evaluateAll(els=>els.map(e=>({value:e.value,label:e.textContent})));
    const bound=options.find(o=>o.label.includes("Microsoft Azure")&&o.label.includes(">"));assert(bound);
    await page.getByLabel("Sensitivity baseline").selectOption(bound.value);
    await page.getByRole("tabpanel").getByRole("status").filter({hasText:"lower bound"}).waitFor();
    assert.equal(await page.locator(".research-assumptions").count(),0);
    await shot("desktop-lower-bound");
  });
  await check("Blackwell family revenue stays separate from the GB200 comparison",async()=>{
    await open("NVDA");assert((await page.locator(".research-comparison-head").textContent()).includes("GB200"));
    await tab("Revenue boundaries");assert((await page.locator(".research-revenue-row").first().textContent()).includes("NVIDIA Blackwell"));
    assert(!(await page.locator(".research-revenue-row").first().textContent()).includes("GB200"));
    await tab("Evidence & gaps");assert((await page.locator(".research-readiness").textContent()).includes("Not fitted or validated"));
  });
  await check("ACN partner technology is not mislabeled as competition",async()=>{
    await open("ACN");
    const options=await page.getByLabel("Comparison offering").locator("option").evaluateAll(els=>els.map(e=>({value:e.value,label:e.textContent})));
    const partner=options.find(o=>o.label.includes("ecosystem"));assert(partner);
    await page.getByLabel("Comparison offering").selectOption(partner.value);
    assert(await page.getByText("Ecosystem relationship, not a competitor claim",{exact:true}).isVisible());
  });
  await check("General company, machine candidates and evidence-empty company render safely",async()=>{
    await open("AAPL");assert(await page.getByText(/Machine-checked partial catalog/).isVisible());
    const coverage=await(await context.request.get(`${api}/company-information/coverage`)).json();
    const candidate=coverage.companies.find(c=>c.candidate_comparisons && !c.selected_editorial_profile_available);assert(candidate);
    await open(candidate.ticker);
    const info=await(await context.request.get(`${api}/companies/${candidate.ticker}/information`)).json();
    const id=info.comparable_candidates[0].anchor_offering_id;
    await open(candidate.ticker,`?offering=${encodeURIComponent(id)}`);
    assert(await page.getByText("Identity-backed candidate only",{exact:true}).isVisible());
    const empty=coverage.companies.find(c=>!c.named_offerings&&!c.selected_editorial_profile_available);assert(empty);
    await open(empty.ticker);assert.equal(await heading().textContent(),"Offering evidence not established");
    await tab("Revenue boundaries");assert((await page.locator("#research-panel").textContent()).includes("No linked disclosure"));
  });
  await check("Partial API outage is explicit and preserves available evidence",async()=>{
    await page.route("**/companies/PLTR/information",route=>route.fulfill({status:503,contentType:"application/json",body:'{"detail":"test outage"}'}));
    await open("PLTR");await page.getByRole("status").filter({hasText:"Temporarily unavailable: company evidence"}).waitFor();
    assert.equal(await heading().textContent(),"AIP");await page.unroute("**/companies/PLTR/information");
  });
  await check("Unknown ticker and retry remain usable",async()=>{
    await page.goto(`${base}/research/NOT_A_REAL_TICKER`);await page.getByRole("alert").waitFor();
    assert((await page.getByRole("alert").textContent()).includes("not in the current company universe"));
    await page.getByLabel("Search companies and products").click();
    await page.getByLabel("Company name, ticker, or product").fill("PLTR");
    await page.getByRole("option").filter({hasText:"PLTR"}).first().click();
    await heading().waitFor();
  });
  await check("Company-name search and all-company directory research links work",async()=>{
    await page.getByLabel("Search companies and products").click();
    await page.getByRole("combobox",{name:"Company name, ticker, or product"}).fill("palantir");
    await page.getByRole("option").filter({hasText:"PLTR"}).first().waitFor();
    await page.getByRole("combobox",{name:"Company name, ticker, or product"}).press("Enter");
    await page.locator('[data-research-ticker="PLTR"]').waitFor();
    await page.goto(`${base}/company-information`);
    await page.getByLabel("Search company evidence coverage").fill("Apple");
    await page.getByRole("link",{name:"Research AAPL",exact:true}).click();
    await page.locator('[data-research-ticker="AAPL"]').waitFor();
    await tab("Revenue boundaries");await page.getByRole("button",{name:"Broader context",exact:true}).click();
    await page.getByLabel("Revenue reporting dimension").selectOption("geography");
    assert(await page.locator(".research-revenue-row").count()>0);
    assert((await page.locator("#research-panel").textContent()).includes("not an allocation"));
    await shot("desktop-general-company");
    await tab("Your scenario");
    await page.locator(".scenario-baseline-filters>summary").click();
    await page.getByLabel("Sensitivity reporting dimension").selectOption("geography");
    const options=await page.getByLabel("Sensitivity baseline").locator("option").evaluateAll(els=>els.map(e=>e.value).filter(Boolean));
    assert(options.length);await page.getByLabel("Sensitivity baseline").selectOption(options[0]);
    await page.getByLabel("Future scenario window").selectOption({index:1});
    await page.getByRole("checkbox").check();assert.equal(await page.locator(".research-scenario-result").count(),1);
    await page.getByLabel("Sensitivity reporting dimension").selectOption("company");
    assert.equal(await page.locator(".research-scenario-result").count(),0);
    for(const width of [820,390,320]) {
      await page.setViewportSize({width,height:900});await tab("Revenue boundaries");
      await page.getByRole("button",{name:"Broader context",exact:true}).click();
      await page.getByLabel("Revenue reporting dimension").selectOption("geography");
      await overflow(`general-company geography ${width}`);
      if(width===390)await shot("mobile-general-company");
      await page.getByLabel("Search companies and products").click();
      await page.getByRole("combobox",{name:"Company name, ticker, or product"}).fill("Microsoft");
      await page.getByRole("option").filter({hasText:"MSFT"}).first().waitFor();await overflow(`company lookup ${width}`);
      await page.getByRole("combobox",{name:"Company name, ticker, or product"}).press("Escape");
    }
  });
  await check("Desktop, tablet and narrow mobile do not overflow",async()=>{
    for(const width of [1440,820,390,320]) {
      await page.setViewportSize({width,height:900});await open("PLTR");await overflow(`comparison ${width}`);
      await tab("Revenue boundaries");await page.getByRole("button",{name:"Broader context",exact:true}).click();await overflow(`revenue ${width}`);
      await tab("Your scenario");await overflow(`sensitivity ${width}`);
      await tab("Evidence & gaps");await overflow(`evidence ${width}`);
      await tab("Product comparison");if(width===390)await shot("mobile-comparison");
    }
  });
  await check("Company overview, coverage and search remain reachable",async()=>{
    await page.setViewportSize({width:1440,height:1050});await page.getByRole("link",{name:"Company overview",exact:true}).click();
    await page.getByRole("link",{name:/Open product research/}).waitFor();assert(page.url().endsWith("/company/PLTR"));
    await page.goto(`${base}/company-information`);await page.getByRole("heading",{name:"Company information coverage"}).waitFor();
    await page.goto(`${base}/`);await page.getByRole("heading",{name:"Guided research"}).waitFor();
  });
  assert.deepEqual(hashes(),before,"Source releases or legacy database were modified");
  assert.deepEqual(errors,[],"Browser exceptions");
  checks.push({name:"Immutable source releases and database unchanged",status:"pass"});
} catch(error) {
  checks.push({name:"verification",status:"fail",error:String(error)});await shot("failure");throw error;
} finally {
  fs.writeFileSync(path.join(out,"verification.json"),JSON.stringify({tested_at:new Date().toISOString(),base,api,checks,errors,protected_input_sha256:before},null,2));
  await browser.close();
}
