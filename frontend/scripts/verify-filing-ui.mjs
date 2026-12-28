import assert from "node:assert/strict";
import {chromium} from "playwright";
import fs from "node:fs";
import path from "node:path";
import {tmpdir} from "node:os";

const base=process.env.UI_BASE||"http://127.0.0.1:5198";
const output=process.env.VERIFY_OUT||tmpdir();
fs.mkdirSync(output,{recursive:true});
const browser=await chromium.launch({channel:"chrome"});
try {
  const page=await browser.newPage({viewport:{width:1280,height:1010}});
  page.setDefaultTimeout(47000);
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(base);
  await page.getByText(/exchange listings/).first().waitFor();
  const search=page.getByRole("combobox",{name:"Company name, ticker, or product"});
  await search.fill("HOOD");
  await page.getByRole("option").filter({hasText:"HOOD"}).first().waitFor();
  await search.press("Shift+Enter");
  await page.waitForURL("**/listing/HOOD?agent=online");
  const d=page.locator("dialog.agent-drawer");
  const btn=name=>d.getByRole("button",{name,exact:true});
  await btn("Search filings").waitFor();
  assert.equal(await btn("Revenue audit").count(),0);
  await btn("Compare filings").click();
  for (const [a,b,route] of [["HOOD","IBKR","listing"],["WMT","COST","listing"],["PLTR","MSFT","research"]]) {
    if(a!=="HOOD") await page.goto(base+"/"+route+"/"+a+"?scope=company&agent=filings");
    await d.getByLabel("Compare "+a+" with").fill(b);
    await btn("Compare disclosures").click();
    await d.locator(".fit-card").waitFor();
    const score=await d.locator(".fit-result strong").innerText();
    assert.match(score,/^\d+%$/);
    await btn("Shortlist "+b).click();
    await btn("Add to brief").click();
    const download=page.waitForEvent("download");
    await btn("Export brief").click();
    const doc=JSON.parse(fs.readFileSync(await (await download).path()));
    const r=doc.agent_review;
    assert.equal(r.ticker,a);
    assert.equal(r.goal,"filings");
    assert.equal(r.criteria.method,"filing-overlap-v1");
    assert.deepEqual(doc.selected_filing_comparisons.map(f=>f.ticker),[b]);
    assert(!doc.selected_comparables);
    const f=r.findings[0];
    assert(!f.product);
    assert.equal(new Set(f.sources.map(s=>s.issuerCik)).size,2);
    assert(f.sources.every(s=>s.quote && s.sha256 && s.url.startsWith("https://www.sec.gov/Archives/edgar/data/"+s.issuerCik+"/")));
    console.log(a,b,score,f.sources.length,"passages");
    if(a==="HOOD"){
      await d.locator(".fit-card").scrollIntoViewIfNeeded();
      await d.screenshot({path:path.join(output,"filing-overlap.png")});
      await page.setViewportSize({width:390,height:844});
      assert(await d.locator(".agent-scroll").evaluate(e=>e.scrollWidth<=e.clientWidth+1));
      await btn("Customers").click();
      assert.equal(await btn("Export brief").count(),0);
      await d.getByLabel("HOOD product or business line").fill("Unreported example 99433");
      await btn("Compare disclosures").click();
      await d.getByText("Comparison withheld",{exact:true}).waitFor();
      assert.equal(await d.locator(".fit-card").count(),0);
      await page.setViewportSize({width:1280,height:1010});
    }
  }
  await page.goto(base);
  await page.getByText(/exchange listings/).first().waitFor();
  await search.fill("Amazon S3");
  await page.getByRole("option").filter({hasText:"Amazon S3"}).first().click();
  await page.waitForURL("**/listing/AMZN?agent=products&product=s3");
  await btn("Search web").waitFor();
  assert.equal(await d.getByLabel("Product to verify").inputValue(),"s3");
  assert.deepEqual(errors,[]);
  console.log("PASS listing search, agent, cross-sector comparisons, exact-scope refusal, mobile and export");
} finally {await browser.close()}
