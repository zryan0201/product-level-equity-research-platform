// Read-only browser verification against the local API and development server.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.UI_BASE || "http://127.0.0.1:5174";
const api = process.env.API_BASE || "http://127.0.0.1:8010";
const out = path.resolve(process.env.VERIFY_OUT || "verification/product-revenue");
fs.mkdirSync(out, {recursive:true});
const browser = await chromium.launch({headless:true, ...(process.env.BROWSER_CHANNEL ? {channel:process.env.BROWSER_CHANNEL} : {})});
const context = await browser.newContext({viewport:{width:1440,height:1000}});
const page = await context.newPage();
const errors = [], checks = [];
page.on("pageerror", error => errors.push(error.message));
const evidence = () => page.getByRole("region", {name:"Product revenue evidence"});
async function company(ticker) {
  await page.goto(`${base}/company/${ticker}`);
  await evidence().getByTestId("revenue-summary").waitFor();
}
async function screenshot(name, revenue=false) {
  if (revenue) await evidence().evaluate(e => window.scrollTo(0, window.scrollY + e.getBoundingClientRect().top - 70));
  await page.screenshot({path:path.join(out,name + ".png")});
}
async function noOverflow(label) {
  const size = await page.evaluate(() => ({width:innerWidth, content:document.documentElement.scrollWidth}));
  assert(size.content <= size.width + 1, `${label} page overflow: ${JSON.stringify(size)}`);
}
async function check(name, run) {
  try {await run(); checks.push({name,status:"pass"}); console.log("PASS",name);}
  catch(error) {checks.push({name,status:"fail",error:String(error)}); await screenshot("failure"); throw error;}
}
try {
  const coverage = await (await context.request.get(`${api}/product-revenue/coverage`)).json();
  await check("all-company coverage filters, pagination and navigation", async () => {
    await page.goto(`${base}/revenue-coverage`);
    await page.getByRole("heading",{name:"Revenue evidence coverage"}).waitFor();
    await page.getByRole("button",{name:"Next page"}).waitFor();
    assert((await page.locator(".coverage-metrics").textContent()).includes("768"));
    await noOverflow("desktop coverage");
    await screenshot("desktop-coverage");
    await page.getByRole("button",{name:"Next page"}).click();
    assert((await page.locator(".coverage-pagination").textContent()).includes("2 /"));
    await page.getByLabel("Evidence status").selectOption("named_revenue_available");
    assert.equal(await page.locator("tbody tr").count(), coverage.summary.named_revenue_companies);
    await page.getByLabel("Evidence status").selectOption("derived");
    assert.equal(await page.locator("tbody tr").count(),1);
    assert((await page.locator("tbody tr").textContent()).includes("Unity"));
    await page.getByLabel("Evidence status").selectOption("named_revenue_available");
    await page.getByLabel("Search revenue coverage").fill("BLND");
    await page.locator('tbody a[href="/company/BLND"]').click();
    await evidence().getByTestId("revenue-summary").waitFor();
    assert(page.url().endsWith("/company/BLND"));
  });
  await check("new named revenue, source trace and quarter switching", async () => {
    assert((await evidence().textContent()).includes("Blend"));
    await evidence().getByRole("button",{name:/View evidence for/}).first().click();
    assert((await evidence().getByTestId("revenue-evidence").textContent()).includes("XBRL member"));
    const href = await evidence().getByRole("link",{name:"Official source",exact:true}).getAttribute("href");
    assert(href.startsWith("https://www.sec.gov/Archives/"));
    await screenshot("desktop-blend-evidence",true);
    await evidence().getByRole("button",{name:"Quarterly",exact:true}).click();
    assert(await evidence().locator("tbody tr").count() > 0);
    await evidence().getByRole("tab",{name:"Reported context",exact:true}).click();
    assert((await evidence().textContent()).includes("not individual product revenue"));
  });
  await check("Microsoft Azure lower bound is not a numeric point", async () => {
    await company("MSFT");
    await evidence().getByLabel("Filter product revenue").fill("Azure");
    assert((await evidence().locator("tbody").textContent()).includes("> $75B"));
    assert((await evidence().locator("tbody").textContent()).includes("Official lower bound"));
    await screenshot("desktop-azure-bound",true);
  });
  await check("NVIDIA H20 retains partial geography and customer scope", async () => {
    await company("NVDA");
    await evidence().getByRole("button",{name:"Quarterly",exact:true}).click();
    await evidence().getByLabel("Filter product revenue").fill("H20");
    assert((await evidence().locator("tbody").textContent()).includes("$650M"));
    assert((await evidence().locator("tbody").textContent()).includes("one customer"));
    await evidence().getByRole("button",{name:/View evidence for/}).first().click();
    await screenshot("desktop-h20-scope",true);
    await evidence().getByRole("tab",{name:"Products",exact:true}).click();
    assert(await evidence().locator(".revenue-product-row").count() > 0);
    assert((await evidence().textContent()).includes("No direct revenue link"));
    await screenshot("desktop-products",true);
    assert(!(await page.locator("body").textContent()).includes("allocated estimate"));
    assert(!(await page.locator("body").textContent()).includes("Seasonal-naive projection"));
  });
  await check("unresolved company remains searchable with explicit missingness", async () => {
    const unresolved = coverage.companies.find(c => c.status === "no_verified_revenue_evidence");
    await company(unresolved.ticker);
    assert((await evidence().textContent()).includes("Missing evidence is not zero revenue"));
  });
  await check("official-share derivations remain separate with exact source formulas", async () => {
    await company("U");
    await evidence().getByRole("tab",{name:"Derived revenue",exact:true}).click();
    assert(await evidence().getByRole("button",{name:"Quarterly",exact:true}).getAttribute("aria-pressed") === "true");
    await evidence().getByLabel("Filter product revenue").fill("Unity Vector");
    assert((await evidence().locator("tbody").textContent()).includes("Midpoint $189.28M"));
    assert((await evidence().locator("tbody").textContent()).includes("$187.313M to $191.253M"));
    await evidence().getByRole("button",{name:/View evidence for/}).first().click();
    assert((await evidence().getByTestId("revenue-evidence").textContent()).includes("$338M x 56% = $189.28M"));
    assert((await evidence().getByTestId("revenue-evidence").textContent()).includes("not a confidence interval"));
    await noOverflow("desktop derived");
    await screenshot("desktop-unity-derived",true);
    await evidence().getByLabel("Filter product revenue").fill("Unity Ad Network");
    assert((await evidence().locator("tbody").textContent()).includes("Midpoint $140.63M"));
    assert.equal(await evidence().locator("tbody tr").count(),1);
    await evidence().getByRole("button",{name:"Annual",exact:true}).click();
    assert((await evidence().textContent()).includes("No verified derived annual revenue"));
    await evidence().getByRole("tab",{name:"Named revenue",exact:true}).click();
    assert(!(await evidence().locator("tbody").textContent()).includes("Official-share calculation"));
  });
  await check("supplement failure does not break company page; retry recovers", async () => {
    await page.route("**/companies/NVDA/product-revenue", route => route.fulfill({status:503,contentType:"application/json",body:'{"detail":"test unavailable"}'}));
    await page.goto(`${base}/company/NVDA`);
    await evidence().getByRole("alert").waitFor();
    assert((await page.locator("h1").textContent()).includes("NVIDIA"));
    await page.unroute("**/companies/NVDA/product-revenue");
    await evidence().getByRole("button",{name:"Retry",exact:true}).click();
    await evidence().getByTestId("revenue-summary").waitFor();
  });
  await check("mobile company and coverage layouts contain tables and text", async () => {
    await page.setViewportSize({width:390,height:844});
    await company("NVDA");
    await evidence().getByRole("button",{name:"Quarterly",exact:true}).click();
    await evidence().getByLabel("Filter product revenue").fill("H20");
    await noOverflow("mobile NVIDIA");
    await screenshot("mobile-h20",true);
    await company("U");
    await evidence().getByRole("tab",{name:"Derived revenue",exact:true}).click();
    await evidence().getByLabel("Filter product revenue").fill("Unity Vector");
    await evidence().getByRole("button",{name:/View evidence for/}).first().click();
    await noOverflow("mobile derived");
    await screenshot("mobile-unity-derived",true);
    await page.goto(`${base}/revenue-coverage`);
    await page.getByRole("button",{name:"Next page"}).waitFor();
    await noOverflow("mobile coverage");
    await screenshot("mobile-coverage");
  });
  await check("unknown companies return a clear not-found state", async () => {
    await page.goto(`${base}/company/NOTREAL123`);
    await page.getByText(/Unknown ticker/).waitFor();
  });
  assert.deepEqual(errors,[]);
} finally {
  fs.writeFileSync(path.join(out,"browser-verification.json"), JSON.stringify({checked_at:new Date().toISOString(),checks,page_errors:errors},null,2));
  await browser.close();
}
