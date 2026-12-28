import {chromium} from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
const base=process.env.UI_BASE||"http://127.0.0.1:5173";
const browser=await chromium.launch({channel:"chrome"});
try {
  const p=await browser.newPage({viewport:{width:390,height:844}});
  p.setDefaultTimeout(48000);
  const errors=[],requests=[];
  p.on("pageerror",e=>errors.push(e.message));
  p.on("request",r=>requests.push(new URL(r.url()).pathname));
  await p.goto(base);
  await p.getByText("Guided research").waitFor();
  await p.locator("summary").filter({hasText:"Growth leaders"}).click();
  await p.getByText("Loading…",{exact:true}).first().waitFor({state:"hidden"});
  assert.equal(await p.locator("canvas").count(),0);
  assert(!requests.some(s=>/\/(graph|subsectors)$/.test(s)));
  const demo=p.getByRole("link",{name:/Web products/});
  await demo.click();
  const covered=new Set();
  for(const [ticker,id] of [["MSFT","blobs"],["CRWD","falcon"],["NVDA","blackwell"],["MSFT","sentinel"],["CIEN","wavelogic"],["CIEN","blueplanet"]]) {
    if(id!=="blobs") await p.goto(base+"/research/"+ticker+"?agent=products&product="+id);
    const d=p.locator("dialog.agent-drawer");
    await d.getByRole("button",{name:"Search web"}).waitFor();
    const api=p.waitForResponse(r=>r.url().includes("/.netlify/functions/products?"));
    await d.getByRole("button",{name:"Search web"}).click();
    const res=await api;
    const data=await res.json();
    console.log(ticker,id,res.status(),data.search?.status,data.matches?.map(m=>m.ticker+" "+m.name+" ("+m.via+")"),data.attempts?.filter(a=>a.state==="unavailable").map(a=>a.ticker));
    assert.equal(res.status(),200);
    await d.getByRole("button",{name:"Add to brief"}).waitFor();
    assert(await d.locator(".agent-scroll").evaluate(e=>e.scrollWidth<=e.clientWidth));
    const pairs=d.locator(".agent-web-pair");
    assert.equal(await pairs.count(),data.matches.length);
    if(!data.matches.length)assert((await d.innerText()).includes("withheld"));
    if(data.search.status==="unavailable")assert((await d.innerText()).includes("Official sources only"));
    if(data.matches.length){
      covered.add(ticker);
      await pairs.first().scrollIntoViewIfNeeded();
      assert.equal(await pairs.first().locator("a").count(),2);
      assert.equal((await pairs.first().locator("a").first().getAttribute("href")).split("#")[0],data.anchor.url);
      const peerURL=await pairs.first().locator("a").last().getAttribute("href");
      assert(data.matches.some(m=>m.url===peerURL.split("#")[0]));
    }
    await d.getByRole("button",{name:"Add to brief"}).click();
    const saved=p.waitForEvent("download");
    await d.getByRole("button",{name:"Export brief"}).click();
    const {agent_review:review}=JSON.parse(fs.readFileSync(await (await saved).path()));
    assert.equal(review.goal,"products");
    assert.equal(review.ticker,ticker);
    assert.equal(review.findings.filter(f=>f.product).length,data.matches.length);
    for(const f of review.findings.filter(f=>f.product)){
      const other=data.matches.find(m=>m.cik===f.product.cik);
      assert(other.cik!==data.anchor.cik);
      assert.deepEqual(f.sources.slice(0,2).map(s=>s.quote),[data.anchor.quote,other.quote]);
      assert.deepEqual(f.sources.slice(0,2).map(s=>s.sha256),[data.anchor.sha256,other.sha256]);
    }
  }
  assert(covered.size>=2,"At least two distinct companies must return documented pairs");
  assert.deepEqual(errors,[]);
  console.log("PASS mobile product evidence and export");
} finally {await browser.close()}
