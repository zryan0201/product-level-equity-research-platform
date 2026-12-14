import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.UI_BASE || "http://127.0.0.1:5173";
const api = process.env.API_BASE || "http://127.0.0.1:8000";
const output = path.resolve(process.env.VERIFY_OUT || "verification/local-demo");

await mkdir(output, { recursive: true });
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome" });
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
const pageErrors = [];
page.on("pageerror", (error) => pageErrors.push(error.message));
page.setDefaultTimeout(15000);

async function screenshot(file) {
  await page.screenshot({ path: path.join(output, file), animations: "disabled" });
}

try {
  await page.goto(base);
  await page.getByRole("heading", { name: /Start with what companies build/ }).waitFor();
  await page.getByText(/with quarterly revenue · No live prices/).waitFor();
  await page.getByText(/\d+ companies · \d+ links/).waitFor();
  await page.locator(".force-graph-container canvas").first().waitFor();
  await screenshot("01-home.png");

  const entry = page.getByRole("combobox", { name: "Company name, ticker, or product" });
  await page.setViewportSize({ width: 1440, height: 690 });
  await entry.click();
  const search = page.getByRole("combobox", { name: "Company name, ticker, or product" });
  await search.fill("WaveLogic");
  const result = page.getByRole("option").filter({ hasText: "WaveLogic 6" }).first();
  await result.waitFor();
  await screenshot("02-search.png");
  await search.press("Enter");
  await page.waitForURL("**/company/CIEN");
  await page.getByText(/No unique research profile/).waitFor();
  await page.getByRole("link",{name:"Research Blue Planet",exact:true}).click();
  await page.locator(".research-offering-head h2").filter({hasText:"Blue Planet"}).waitFor();
  await page.getByLabel("Search companies and products").click();
  await page.getByRole("dialog").getByRole("combobox").fill("Azure");
  await page.getByRole("option").filter({hasText:"Microsoft Azure"}).first().waitFor();
  await page.keyboard.press("Enter");
  await page.waitForURL(url=>url.searchParams.get("offering")==="MSFT:azure_platform");
  await page.locator(".research-offering-head h2").filter({hasText:"Microsoft Azure"}).waitFor();
  await page.goto(`${base}/research/PLTR?offering=does_not_exist`);
  await page.getByRole("alert").filter({hasText:"No other product"}).waitFor();
  assert.equal(await page.locator(".research-comparison-head").count(),0);

  // Verify that a failed request is never presented as an evaluated search with no matches.
  await page.goto(base);
  await page.route(`${api}/search?**`, route => route.fulfill({ status: 503, body: "{}" }));
  await entry.click();
  await search.fill("PLTR");
  await page.getByRole("alert").filter({ hasText: "Search is temporarily unavailable" }).waitFor();
  assert.equal(await page.getByText(/No matches for/).count(), 0);
  await page.unroute(`${api}/search?**`);
  await page.getByRole("button", { name: "Retry search" }).click();
  await page.getByRole("option").filter({ hasText: "Palantir" }).first().waitFor();
  await search.press("Escape");
  assert.equal(await page.getByRole("dialog").count(), 0);
  assert.equal(await search.inputValue(), "");
  const trigger = page.getByLabel("Search companies and products");
  await trigger.click();
  await page.getByRole("dialog").waitFor();
  await page.keyboard.press("Escape");
  await page.waitForFunction(()=>document.activeElement?.getAttribute("aria-label")==="Search companies and products");

  await page.getByRole("link", { name: /Palantir AIP/ }).click();
  await page.getByText("Partial functional overlap", { exact: true }).waitFor();
  const comparison = page.locator(".research-band").filter({
    has: page.getByRole("heading", { name: "Offering-to-offering comparison" }),
  });
  const evidence = comparison.locator(":scope > .research-source-record").last();
  await evidence.locator("summary").click();
  assert(await evidence.locator("a").isVisible());
  await page.setViewportSize({ width: 1440, height: 1080 });
  await comparison.evaluate(el => window.scrollTo(0, el.getBoundingClientRect().top + scrollY - 80));
  await screenshot("03-comparison.png");

  await page.goto(base);
  await page.getByRole("link", { name: /Microsoft Azure/ }).click();
  await page.getByRole("heading", { name: "What the numbers actually cover" }).waitFor();
  await page.getByText(/strict lower bound/i).first().waitFor();
  await page.locator(".research-revenue-row .research-source-record summary").first().click();
  await page.setViewportSize({ width: 1440, height: 1300 });
  await page.evaluate(() => window.scrollTo(0, 135));
  await screenshot("04-revenue.png");

  await page.setViewportSize({ width: 390, height: 1190 });
  await page.goto(`${base}/research/PLTR?view=compare`);
  await page.getByText("Partial functional overlap", { exact: true }).waitFor();
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await screenshot("05-mobile-web.png");

  const card = page.getByRole("region", { name: "Quarterly SEC update" });
  await card.getByText("USD 2,313,411,000", { exact: true }).waitFor();
  assert.match(await card.getByRole("link").getAttribute("href"), /^https:\/\/www\.sec\.gov\/Archives\//);
  await page.getByText("Local evidence assistant", { exact: true }).click();
  const assistant = page.locator(".research-assistant");
  const assistantRequests = [];
  const recordRequest = request => assistantRequests.push(request.url());
  page.on("request", recordRequest);
  await assistant.getByRole("button", { name: "Quarterly SEC filing" }).click();
  await assistant.getByText(/USD 2,313,411,000 in consolidated company revenue/).waitFor();
  assert.equal(assistantRequests.length, 0, "Local assistant must not call external or backend services");
  page.off("request", recordRequest);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.evaluate(() => window.scrollTo(0, 0));
  await screenshot("06-quarterly-assistant.png");
  await assistant.getByRole("button", {name:"View filing details"}).click();
  assert(await card.getByRole("link").evaluate(el=>el===document.activeElement));
  await assistant.getByRole("button", { name: "Product revenue", exact: true }).click();
  await assistant.getByRole("heading", { name: "Product revenue not separately verified" }).waitFor();
  await assistant.getByRole("button", { name: "Open research view" }).click();
  await page.getByRole("heading", { name: "What the numbers actually cover" }).waitFor();
  const localQuestion = assistant.getByRole("textbox", { name: "Ask the local evidence assistant" });
  await localQuestion.fill("Should I buy PLTR?");
  await localQuestion.press("Enter");
  await assistant.getByText(/does not make trade recommendations/).waitFor();

  // Opening a result must keep the specific peer, including a non-competitor.
  await page.goto(`${base}/research/ACN`);
  await assistant.locator("summary").click();
  await localQuestion.fill("NVIDIA");
  await localQuestion.press("Enter");
  await assistant.getByRole("article").filter({hasText:"NVIDIA AI Enterprise"})
    .getByRole("button",{name:"Open research view"}).click();
  await page.waitForURL(url=>url.searchParams.get("peer")==="ecosystem:0");
  await page.reload();
  await page.getByText("Ecosystem relationship, not a competitor claim",{exact:true}).waitFor();

  await page.goto(`${base}/research/AAPL`);
  await card.getByText("USD 114,477,000,000", { exact: true }).waitFor();
  await card.getByText(/Reviewed exhibit/).waitFor();
  await page.goto(`${base}/research/AGMH`);
  await card.getByText(/Missing is not zero/).waitFor();
  assert.equal(await card.getByRole("link").count(), 0);

  for (const width of [320,390,768,1024]) {
    await page.setViewportSize({width,height:844});
    await page.goto(base);
    await page.getByText(/with quarterly revenue/).waitFor();
    await page.evaluate(()=>document.fonts.ready);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`Home overflow at ${width}`);
    if (width===390) await screenshot("07-mobile-home.png");
  }
  await search.fill("Blue Planet");
  await search.press("Enter");
  await page.waitForURL(url=>url.pathname==="/research/CIEN" && !!url.searchParams.get("offering"));
  await page.locator(".research-offering-head h2").filter({hasText:"Blue Planet"}).waitFor();
  await page.goBack();
  await search.fill("Apple");
  await search.press("Enter");
  await search.fill("Blackwell");
  await page.getByRole("option").filter({hasText:"NVIDIA Blackwell"}).first().waitFor();
  assert.equal(new URL(page.url()).pathname,"/");
  assert.deepEqual(pageErrors, []);
  console.log(`Search, comparison, scoped revenue, quarterly filings, local assistant and mobile checks passed. Screenshots: ${output}`);
} finally {
  await browser.close();
}
