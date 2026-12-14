import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createRequire} from "node:module";
const require=createRequire(import.meta.url);
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base=process.env.UI_BASE || "http://127.0.0.1:5175";
const api=process.env.API_BASE || "http://127.0.0.1:8011";
const out=path.resolve(process.env.VERIFY_OUT || "verification/comparison-library");fs.mkdirSync(out,{recursive:true});
const browser=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL || "chrome"});
const context=await browser.newContext({viewport:{width:1440,height:1000},acceptDownloads:true});
const page=await context.newPage();page.setDefaultTimeout(20000);
const errors=[],checks=[];page.on("pageerror",e=>errors.push(e.message));
async function check(name,fn){await fn();checks.push({name,status:"pass"});console.log("PASS",name);}
async function open(ticker,query="?view=compare&comparison=library") {
  await page.goto(`${base}/research/${ticker}${query}`);
  await page.locator(`[data-library-ticker="${ticker}"] .comparison-totals`).waitFor();
}
async function overflow(){assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Horizontal page overflow");}
try {
  await check("PLTR original analysis and all four research features retained",async()=>{
    const calls=[];
    const track=request=>{if(request.url().endsWith("/comparison-library"))calls.push(request.url());};
    page.on("request",track);
    await page.goto(`${base}/research/PLTR`);
    await page.getByRole("heading",{name:"AIP Chatbot Studio",exact:true}).waitFor();
    assert.equal(calls.length,0);
    page.off("request",track);
    assert(await page.getByRole("heading",{name:"AIP Chatbot Studio",exact:true}).isVisible());
    assert.equal(await page.getByRole("tab").count(),4);
    assert.equal(await page.getByLabel("Search comparable library").count(),0);
    await page.screenshot({path:path.join(out,"pltr-analysis.png"),fullPage:true});
    await page.getByRole("button",{name:"Complete comparable library",exact:true}).click();
    await page.locator(".comparison-totals").waitFor();
    assert(page.url().includes("comparison=library"));
    await page.reload();await page.getByLabel("Search comparable library").waitFor();
    assert.equal(await page.locator(".comparison-group").count(),3);
  });
  await check("Quarantined PLTR history is inspectable without being accepted",async()=>{
    await page.getByLabel(/Include quarantined/).check();
    await page.getByLabel("Comparable relationship scope",{exact:true}).selectOption("company");
    assert.equal(await page.locator(".comparison-group").count(),8);
    await page.getByLabel("Search comparable library").fill("BBAI");
    assert.equal(await page.locator(".comparison-group").count(),1);
    await page.locator(".comparison-group>summary").click();
    assert((await page.locator(".comparison-record").textContent()).includes("not individually disproven"));
    assert((await page.locator(".comparison-record").textContent()).includes("0.6417 (not a probability)"));
    assert((await page.locator(".comparison-record").textContent()).includes("No original source URL"));
    assert.equal((await(await context.request.get(`${api}/companies/PLTR/peers`)).json()).count,0);
  });
  await check("Complete export includes hidden records, policies and modern sources",async()=>{
    const [download]=await Promise.all([page.waitForEvent("download"),page.getByRole("button",{name:"Export all records"}).click()]);
    const file=path.join(out,download.suggestedFilename());await download.saveAs(file);
    const data=JSON.parse(fs.readFileSync(file));
    assert.equal(data.summary.legacy_company_records,8);assert.equal(data.summary.legacy_product_records,21);
    assert.equal(data.summary.all_records,32);assert(data.policy.legacy_quarantined);
    assert(data.groups.some(g=>g.peer_company==="Databricks" && g.records[0].sources.length>0));
  });
  await check("Filtering by exact offering retains component-level editorial edges only where linked",async()=>{
    await page.getByLabel("Reset comparison filters").click();
    await page.getByLabel("Comparable catalog scope").selectOption("selected");
    assert.equal(await page.locator(".comparison-group").count(),1);
    assert((await page.locator(".comparison-group").textContent()).includes("Microsoft Foundry Agent Service"));
    await page.getByRole("navigation",{name:"Research offerings"}).getByRole("button",{name:/Foundry/}).click();
    assert.equal(await page.locator(".comparison-group").count(),1);
    await page.locator(".comparison-group>summary").click();
    assert((await page.locator(".comparison-group").textContent()).includes("Lakeflow"));
    assert(await page.locator(".comparison-record a").count()>0);
    assert.equal(await page.locator('.comparison-group a[href*="/research/"]').count(),0);
  });
  await check("NVDA legacy duplicates, company vs product scopes, full pagination",async()=>{
    await open("NVDA");
    const data=await(await context.request.get(`${api}/companies/NVDA/comparison-library`)).json();
    assert.equal(data.summary.legacy_company_records,5);assert.equal(data.summary.legacy_product_records,54);
    await page.getByLabel(/Include quarantined/).check();
    const ids=new Set();
    do {
      for(const id of await page.locator("[data-comparison-group]").evaluateAll(els=>els.map(e=>e.getAttribute("data-comparison-group")))) ids.add(id);
      if(await page.getByLabel("Next comparison page").isDisabled())break;
      await page.getByLabel("Next comparison page").click();
    } while(true);
    assert.equal(ids.size,data.groups.length);
    await page.getByLabel("Comparable relationship scope",{exact:true}).selectOption("company");
    assert((await page.locator(".comparison-result-count").textContent()).includes("5 underlying records"));
    await page.getByLabel("Comparable relationship scope",{exact:true}).selectOption("entity");
    assert((await page.locator(".comparison-group").first().textContent()).includes("Product / entity match"));
    const repeated=data.groups.find(g=>g.level==="entity" && g.record_count>1);assert(repeated);
    await page.getByLabel("Search comparable library").fill(repeated.peer_ticker);
    await page.getByLabel("Comparable anchor product").selectOption(repeated.anchor);
    const group=page.locator(`[data-comparison-group="${repeated.id}"]`);await group.locator("summary").first().click();
    assert.equal(await group.locator(".comparison-record").count(),repeated.record_count);
  });
  await check("Partner evidence stays distinct and out-of-universe navigation is absent",async()=>{
    await open("ACN");await page.getByLabel("Comparable evidence status").selectOption("ecosystem");
    assert.equal(await page.locator(".comparison-group").count(),1);
    await page.locator(".comparison-group>summary").click();
    assert((await page.locator(".comparison-record").textContent()).includes("not a competitor"));
  });
  await check("Partial-source failure is explicit and retry recovers",async()=>{
    await page.route("**/companies/PLTR/comparison-library",route=>route.fulfill({status:503,body:'{"detail":"test unavailable"}',contentType:"application/json"}));
    await page.goto(`${base}/research/PLTR?view=compare&comparison=library`);
    await page.getByRole("alert").waitFor();assert((await page.getByRole("alert").textContent()).includes("does not mean no peers"));
    await page.unroute("**/companies/PLTR/comparison-library");await page.getByLabel("Retry comparison library").click();
    await page.getByLabel("Search comparable library").waitFor();
  });
  await check("Responsive library keeps descriptions, evidence and controls within the viewport",async()=>{
    for(const width of [1440,820,390,320]) {
      await page.setViewportSize({width,height:1000});await open("PLTR");
      await page.getByLabel(/Include quarantined/).check();
      await page.getByLabel("Comparable relationship scope",{exact:true}).selectOption("company");
      await page.locator(".comparison-group>summary").first().click();
      await page.locator(".comparison-record details>summary").first().click();
      await overflow();await page.screenshot({path:path.join(out,`library-${width}.png`),fullPage:true});
    }
  });
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(out,"verification.json"),JSON.stringify({base,api,checks,browser_errors:errors,passed:true},null,2));
} finally {await browser.close();}
