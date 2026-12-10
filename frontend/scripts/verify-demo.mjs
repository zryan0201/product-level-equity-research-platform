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
  await page.getByText(/issuers verified · No live prices/).waitFor();
  await page.getByText(/\d+ companies · \d+ links/).waitFor();
  await page.locator(".force-graph-container canvas").first().waitFor();
  await screenshot("01-home.png");

  const entry = page.getByRole("button", { name: /Search a company, ticker, or product/ });
  await page.setViewportSize({ width: 1440, height: 690 });
  await entry.click();
  const search = page.getByRole("combobox", { name: "Company name, ticker, or product" });
  await search.fill("WaveLogic");
  const result = page.getByRole("option").filter({ hasText: "WaveLogic 6" }).first();
  await result.waitFor();
  await screenshot("02-search.png");
  await search.press("Enter");
  await page.waitForURL("**/company/CIEN");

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
  await page.waitForFunction(() => document.activeElement?.classList.contains("research-entry-search"));

  await page.getByRole("link", { name: /Compare AIP with a peer offering/ }).click();
  await page.getByText("Partial functional overlap", { exact: true }).waitFor();
  const comparison = page.locator(".research-band").filter({
    has: page.getByRole("heading", { name: "Offering-to-offering comparison" }),
  });
  const evidence = comparison.locator(".research-source-record").last();
  await evidence.locator("summary").click();
  assert(await evidence.locator("a").isVisible());
  await page.setViewportSize({ width: 1440, height: 1080 });
  await comparison.evaluate(el => window.scrollTo(0, el.getBoundingClientRect().top + scrollY - 80));
  await screenshot("03-comparison.png");

  await page.goto(base);
  await page.getByRole("link", { name: /See what Azure revenue covers/ }).click();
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
  await assistant.getByRole("button", { name: "Product revenue", exact: true }).click();
  await assistant.getByRole("heading", { name: "Product revenue not separately verified" }).waitFor();
  await assistant.getByRole("button", { name: "Open research view" }).click();
  await page.getByRole("heading", { name: "What the numbers actually cover" }).waitFor();
  const localQuestion = assistant.getByRole("textbox", { name: "Ask the local evidence assistant" });
  await localQuestion.fill("Should I buy PLTR?");
  await localQuestion.press("Enter");
  await assistant.getByText(/does not make trade recommendations/).waitFor();

  await page.goto(`${base}/research/AAPL`);
  await card.getByText("USD 114,477,000,000", { exact: true }).waitFor();
  await card.getByText(/Reviewed exhibit/).waitFor();
  await page.goto(`${base}/research/AGMH`);
  await card.getByText(/Missing is not zero/).waitFor();
  assert.equal(await card.getByRole("link").count(), 0);

  assert.deepEqual(pageErrors, []);
  console.log(`Search, comparison, scoped revenue, quarterly filings, local assistant and mobile checks passed. Screenshots: ${output}`);
} finally {
  await browser.close();
}
