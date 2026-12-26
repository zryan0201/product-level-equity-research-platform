import assert from "node:assert/strict";
import {mkdir,readFile} from "node:fs/promises";
import {chromium} from "playwright";

const base=process.env.UI_BASE || "http://127.0.0.1:5173";
const out=process.env.VERIFY_OUT || "verification/agent";
await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL || "chrome"});
const page=await browser.newPage({viewport:{width:1440,height:1100},acceptDownloads:true});
page.setDefaultTimeout(9000);
const dialog=page.getByRole("dialog",{name:/\//});
const button=name=>dialog.getByRole("button",{name,exact:true});
const open=()=>page.getByRole("button",{name:/^Research agent/}).click();
const close=async()=>{
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"hidden"});
};
const errors=[],unexpected=[];
page.on("pageerror",e=>errors.push(e.message));
page.on("request",req=>{
  if (!["xhr","fetch"].includes(req.resourceType())) return;
  if (req.method()!=="GET" || !["127.0.0.1","localhost"].includes(new URL(req.url()).hostname)) {
    unexpected.push(req.method()+" "+req.url());
  }
});

async function start(ticker,goal="Research brief") {
  await page.goto(base+"/research/"+ticker);
  await open();
  if(goal!=="Research brief") await button(goal).click();
  await button("Run agent").click();
  await button("Add to brief").waitFor();
}
async function download(){
  const [file]=await Promise.all([
    page.waitForEvent("download"),page.getByRole("button",{name:"Export brief",exact:true}).click(),
  ]);
  return JSON.parse(await readFile(await file.path(),"utf8"));
}
async function shot(name) {
  await page.evaluate(()=>document.fonts.ready);
  for(const selector of [".agent-body",".agent-scroll"]) {
    assert(await dialog.locator(selector).evaluate(e=>e.scrollWidth<=e.clientWidth+1),name+" "+selector);
  }
  await page.screenshot({path:out+"/"+name+".png",animations:"disabled"});
}

try {
  await start("PLTR");
  await dialog.getByText("Company only",{exact:true}).waitFor();
  const inspect=dialog.getByRole("link",{name:/Inspect MSFT/});
  assert.match(await inspect.getAttribute("href"),/MSFT%3Afoundry/);
  await shot("desktop");
  await button("Gaps 1").click();
  assert.equal(await dialog.locator(".agent-finding").count(),1);
  await dialog.locator(".agent-finding summary").filter({hasText:"Sources (1)"}).click();
  assert.equal(await dialog.locator(".agent-source blockquote").count(),2);
  await dialog.getByText("No named revenue",{exact:true}).waitFor();
  await button("Inferences 1").click();
  await inspect.waitFor();
  await button("Revenue audit").click();
  await button("Run agent").click();
  await button("Add to brief").waitFor();
  assert.equal(await inspect.count(),0);
  await button("Research brief").click();
  await inspect.waitFor();
  await button("Run again").waitFor();
  console.log("PASS findings filters and restoring the completed brief after changing tasks");
  await dialog.locator(".agent-finding summary").first().click();
  await dialog.locator(".agent-source a").first().waitFor();
  await dialog.locator(".agent-log summary").click();
  await dialog.getByText("MSFT / Peer catalog").waitFor();
  await close();
  assert(!("agent_review" in await download()));
  await open();
  await button("Gaps 1").click();
  await button("Add to brief").click();
  const [inside]=await Promise.all([page.waitForEvent("download"),button("Export brief").click()]);
  const json=JSON.parse(await readFile(await inside.path(),"utf8"));
  assert.equal(json.agent_review.goal,"brief");
  assert(json.agent_review.findings.some(f=>f.peerId));
  await button("All 4").click();
  await button("Open comparison").click();
  await page.waitForURL(/peer=/);
  const approved=(await download()).agent_review;
  assert.equal(approved.offeringId,"PLTR:aip");
  assert(approved.findings.some(f=>f.target?.offeringId==="MSFT:foundry"));
  assert(!approved.trace.some(t=>t.state!=="done"));
  await open();
  await button("Remove").click();
  await close();
  assert(!("agent_review" in await download()));
  await open();
  await button("Add to brief").click();
  await close();
  await page.getByRole("navigation",{name:"Research offerings"}).getByRole("button",{name:/Foundry/}).click();
  assert(!("agent_review" in await download()));
  console.log("PASS evidence, trace, explicit approval, removal and product isolation");

  const route="**/companies/PLTR/comparison-library";
  let release;
  const barrier=new Promise(resolve=>{release=resolve;});
  await page.route(route,async request=>{await barrier;await request.abort().catch(()=>{});});
  await page.goto(base+"/research/PLTR");
  await open();
  await button("Public peers").click();
  await Promise.all([page.waitForRequest(route),button("Run agent").click()]);
  await button("Stop").click();
  release();
  await dialog.getByText(/Stopped\./).waitFor();
  assert.equal(await button("Add to brief").count(),0);
  await page.unroute(route);
  await page.route(route,request=>request.fulfill({status:503,body:"{}"}));
  await button("Research brief").click();
  await button("Run agent").click();
  await dialog.getByText("Screen unavailable").waitFor();
  await dialog.getByText("Checks interrupted").waitFor();
  await dialog.getByText("Company only").waitFor();
  await page.unroute(route);
  await button("Run again").click();
  await inspect.click();
  await page.locator('[data-research-ticker="MSFT"]').waitFor();
  assert.equal(await page.locator(".research-offering-head h2").innerText(),"Microsoft Foundry");
  console.log("PASS cancel, service failure, retry and cross-issuer navigation");

  await page.setViewportSize({width:390,height:844});
  await start("CIEN","Revenue audit");
  await dialog.getByText("Filing lead only").waitFor();
  assert.equal(await dialog.getByText("Named scope").count(),0);
  await shot("mobile");
  await dialog.locator(".agent-log summary").click();
  await dialog.locator(".agent-trace li").last().scrollIntoViewIfNeeded();
  assert(await dialog.locator(".agent-scroll").evaluate(e=>e.scrollTop>0));
  await page.setViewportSize({width:320,height:660});
  await start("MSFT","Revenue audit");
  await dialog.getByText("Lower bound only").waitFor();
  await shot("narrow");
  await button("Records 2").click();
  assert(await button("Gaps 0").isDisabled());
  await page.setViewportSize({width:660,height:320});
  await dialog.locator(".agent-log summary").click();
  await dialog.locator(".agent-trace li").last().scrollIntoViewIfNeeded();
  assert(await dialog.locator(".agent-scroll").evaluate(e=>e.clientHeight>70 && e.scrollTop>0));
  await page.setViewportSize({width:320,height:660});
  await start("ACN","Public peers");
  await dialog.getByText("IBM · Analyst inference").waitFor();
  assert.doesNotMatch(await dialog.innerText(),/NVDA · Analyst inference/);
  await start("AGMH");
  assert(await button("Public peers").isDisabled());
  await dialog.getByText("Product required").waitFor();
  await close();
  await page.setViewportSize({width:390,height:844});
  await page.goto(base);
  const search=page.getByRole("combobox",{name:"Company name, ticker, or product"});
  const mode=page.getByRole("group",{name:"Open search matches with"});
  const agentMode=mode.getByRole("button",{name:"Research agent"});
  await search.fill("AIP");
  await search.press("Shift+Enter");
  await page.getByText(/Multiple exact matches/).waitFor();
  await page.getByRole("option",{selected:true}).filter({hasText:"Arteris"}).waitFor();
  assert.equal(await agentMode.getAttribute("aria-pressed"),"true");
  assert(await mode.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
  await page.screenshot({path:out+"/search-mobile.png",animations:"disabled"});
  await search.press("Enter");
  await dialog.getByText("AIP / Company review").waitFor();
  assert(await button("Public peers").isDisabled());
  await button("Run agent").waitFor();
  await close();
  await page.getByLabel("Search companies and products").click();
  await search.fill("AIP");
  await page.getByRole("option").filter({hasText:"PLTR"}).waitFor();
  await search.press("ArrowDown");
  await search.press("Shift+Enter");
  await dialog.getByText("PLTR / AIP").waitFor();
  assert(await button("Public peers").isEnabled());
  await close();
  await page.getByLabel("Search companies and products").click();
  await search.fill("WaveLogic");
  await agentMode.click();
  await page.getByRole("option").filter({hasText:"WaveLogic 6"}).click();
  await dialog.getByText("CIEN / Company review").waitFor();
  await dialog.getByText(/No unique product profile/).waitFor();
  assert(!new URL(page.url()).searchParams.has("offering"));
  await button("Run agent").click();
  await dialog.getByRole("heading",{name:"Product examples",exact:true}).waitFor();
  await button("Add to brief").click();
  await close();
  assert.equal((await download()).agent_review.offeringId,null);
  await open();
  await dialog.getByLabel("Research scope").selectOption({label:"Blue Planet"});
  await dialog.getByText("CIEN / Blue Planet").waitFor();
  await close();
  assert(!("agent_review" in await download()));
  console.log("PASS search: ticker/product ambiguity, keyboard shortcut, catalog fallback and product selection");

  await page.setViewportSize({width:1280,height:900});
  for(const path of ["/company/PLTR","/company-information","/revenue-coverage"]) {
    await page.goto(base+path);
    if(path==="/company-information") await page.getByLabel("Search company evidence coverage").fill("PLTR");
    if(path==="/revenue-coverage") await page.getByLabel("Search revenue coverage").fill("PLTR");
    await page.getByRole("link",{name:"Research agent for PLTR",exact:true}).click();
    await dialog.getByText("PLTR / Company review").waitFor();
    await close();
  }
  await page.goto(base);
  await search.fill("Blue Planet");
  await search.press("Shift+Enter");
  await dialog.getByText("CIEN / Blue Planet").waitFor();
  await close();
  await page.goto(base);
  await search.fill("missing-issuer-xyz123");
  await page.getByText(/No matches for/).waitFor();
  assert.equal(await agentMode.count(),0);
  console.log("PASS company and directory entries, early submit and no matches");
  const infoRoute="**/companies/PLTR/offerings";
  await page.route(infoRoute,async route=>{
    const upstream=await route.fetch();
    await route.fulfill({json:{...await upstream.json(),ticker:"MSFT"}});
  });
  await page.goto(base+"/research/PLTR?offering=PLTR%3Aaip");
  await page.getByText(/No other product has been substituted/).waitFor();
  assert.equal(await page.getByRole("button",{name:/^Research agent/}).count(),0);
  await page.unroute(infoRoute);
  console.log("PASS mismatched catalog is not attached to the selected issuer");
  assert.deepEqual(unexpected,[]);
  assert.deepEqual(errors,[]);
  console.log("PASS local GETs only and no browser errors");
} finally {
  await browser.close();
}
