import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createRequire} from "node:module";
const require=createRequire(import.meta.url);
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base=process.env.UI_BASE || "http://127.0.0.1:5175", api=process.env.API_BASE || "http://127.0.0.1:8011";
const out=path.resolve(process.env.VERIFY_OUT || "verification/revenue-scenarios");fs.mkdirSync(out,{recursive:true});
const browser=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL || "chrome"});
const context=await browser.newContext({viewport:{width:1440,height:1100},acceptDownloads:true});
const page=await context.newPage();page.setDefaultTimeout(20000);
const checks=[],errors=[],writes=[];page.on("pageerror",e=>errors.push(e.message));
page.on("request",r=>{if(r.url().startsWith(api) && !["GET","OPTIONS"].includes(r.method()))writes.push(r.url());});
const key="product-intel:revenue-scenarios:v1:PLTR";
async function check(name,fn){await fn();checks.push({name,status:"pass"});console.log("PASS",name);}
async function open(ticker="PLTR",p=page) {await p.goto(`${base}/research/${ticker}?view=scenario`);await p.getByRole("heading",{name:"Your revenue scenario",exact:true}).waitFor();}
async function baseline(p=page,term="Commercial ·",type="FY") {
  const opts=await p.getByLabel("Sensitivity baseline").locator("option").evaluateAll(els=>els.map(e=>({value:e.value,text:e.textContent})));
  const option=opts.find(o=>o.text.startsWith(term)&&o.text.includes(` · ${type} · `));assert(option,term);
  await p.getByLabel("Sensitivity baseline").selectOption(option.value);
}
async function shift(label,value,p=page){await p.getByLabel(label).focus();for(let i=0;i<Math.abs(value);i++)await p.keyboard.press(value>0?"ArrowRight":"ArrowLeft");}
async function setName(name,p=page){await p.getByLabel("Scenario name",{exact:true}).fill(name);}
async function ack(p=page){await p.getByRole("checkbox",{name:/I assume this revenue scope/}).check();}
async function reset(){await page.getByLabel("Reset assumptions").click();}
async function overflow(p=page){assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Horizontal overflow");}
async function screenshot(name,p=page){await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(out,`${name}.png`),fullPage:true});}
async function exportOne(button="Export scenario",p=page){const [d]=await Promise.all([p.waitForEvent("download"),p.getByRole("button",{name:button,exact:true}).click()]);const file=path.join(out,d.suggestedFilename());await d.saveAs(file);return JSON.parse(fs.readFileSync(file));}
try {
  await check("Future results require a disclosed baseline, target and explicit assumptions",async()=>{
    await open();assert.equal(await page.locator(".research-scenario-result").count(),0);
    await baseline();await ack();assert.equal(await page.locator(".research-scenario-result").count(),0);
    await page.getByLabel("Future scenario window").selectOption({index:1});
    assert(!await page.getByRole("checkbox",{name:/I assume/}).isChecked());
    await ack();await setName("Base");await page.getByLabel("Scenario reasoning").fill("Business activity and realized yield remain unchanged.");
    await page.getByRole("button",{name:"Save scenario",exact:true}).click();
    assert.equal(await page.locator("[data-saved-scenario]").count(),1);
    const data=await exportOne();assert.equal(data.policy.isModelForecast,false);
    assert.equal(data.scenarios[0].result.result,data.scenarios[0].anchor.observation.revenue_amount);
    assert(data.scenarios[0].target.end>new Date().toISOString().slice(0,10));
    assert.equal(data.scenarios[0].anchor.relation,"reporting_context");
    assert((await page.locator(".revenue-scenarios").textContent()).includes("not AIP revenue"));
  });
  await check("Three user views save, compare and export with transparent arithmetic",async()=>{
    await reset();await setName("Upside");await shift("Activity change percent",20);await shift("Realized price change percent",-5);await ack();
    await page.getByLabel("Scenario reasoning").fill("More billable activity, partly offset by lower realized yield.");
    assert((await page.locator(".research-scenario-result").textContent()).includes("14.00%"));
    await page.getByRole("button",{name:"Save scenario",exact:true}).click();
    await reset();await setName("Downside");await shift("Activity change percent",-10);await ack();
    await page.getByRole("button",{name:"Save scenario",exact:true}).click();
    assert.equal(await page.locator("[data-saved-scenario]").count(),3);
    assert.equal(await page.locator(".scenario-comparison thead th").count(),4);
    const data=await exportOne("Export saved");assert.equal(data.scenarios.length,3);
    const upside=data.scenarios.find(s=>s.name==="Upside");
    assert.equal(upside.result.result,upside.anchor.observation.revenue_amount*1.2*.95);
    assert(upside.anchor.observation.source_url);assert.equal(writes.length,0);
    await screenshot("three-scenario-comparison");
  });
  await check("Reload persistence, explicit edits and company isolation",async()=>{
    await page.reload();await page.locator("[data-saved-scenario]").first().waitFor();
    assert.equal(await page.locator("[data-saved-scenario]").count(),3);
    await page.getByLabel("Edit Upside",{exact:true}).click();
    assert.equal(await page.locator(".research-scenario-result").count(),0);
    await shift("Activity change percent",1);await ack();
    await page.getByRole("button",{name:"Update scenario",exact:true}).click();
    assert.equal(await page.locator("[data-saved-scenario]").count(),3);
    await open("NVDA");assert.equal(await page.locator("[data-saved-scenario]").count(),0);
    await baseline(page,"NVIDIA Blackwell ·","Q");
    await page.getByLabel("Future scenario window").selectOption({index:1});await ack();
    assert((await page.locator(".revenue-scenarios").textContent()).includes("not individual component revenue"));
    const data=await exportOne();assert.equal(data.scenarios[0].anchor.name,"NVIDIA Blackwell");
    assert.equal(data.policy.productAllocation,false);
  });
  await check("Mismatched windows cannot be compared and deletion is explicit",async()=>{
    await open();await baseline();await page.getByLabel("Future scenario window").selectOption({index:2});await setName("Different year");await ack();
    await page.getByRole("button",{name:"Save scenario",exact:true}).click();
    await page.getByLabel("Clear scenario comparison").click();
    await page.getByRole("checkbox",{name:"Compare Base",exact:true}).check();
    assert(await page.getByRole("checkbox",{name:"Compare Different year",exact:true}).isDisabled());
    page.once("dialog",d=>d.accept());await page.getByLabel("Delete Different year",{exact:true}).click();
    assert.equal(await page.locator("[data-saved-scenario]").count(),3);
  });
  await check("Saved baseline changes fail closed without rewriting user assumptions",async()=>{
    const before=await page.evaluate(k=>localStorage.getItem(k),key);
    await page.route("**/companies/PLTR/offerings",async route=>{
      const response=await route.fetch(),body=await response.json();
      for(const r of body.revenue_observations)if(r.name==="Commercial" && r.period_type==="FY")r.revenue_amount+=1;
      await route.fulfill({response,json:body});
    });
    await open();await page.locator("[data-saved-scenario]").first().waitFor();
    assert(await page.getByRole("checkbox",{name:"Compare Base",exact:true}).isDisabled());
    assert((await page.locator(".scenario-saved").textContent()).includes("Baseline evidence changed"));
    const data=await exportOne("Export saved");assert(data.scenarios.every(s=>s.result===null));
    assert.equal(await page.evaluate(k=>localStorage.getItem(k),key),before);
    await page.unroute("**/companies/PLTR/offerings");
  });
  await check("Blocked storage and corrupted books remain exportable without silent loss",async()=>{
    const c=await browser.newContext({acceptDownloads:true});
    await c.addInitScript(()=>{Storage.prototype.setItem=function(){throw new DOMException("Quota exceeded","QuotaExceededError");};});
    const p=await c.newPage();await open("PLTR",p);await baseline(p);await p.getByLabel("Future scenario window").selectOption({index:1});await ack(p);
    await p.getByRole("button",{name:"Save scenario",exact:true}).click();
    assert((await p.getByRole("alert").textContent()).includes("Save failed"));assert.equal(await p.locator("[data-saved-scenario]").count(),0);
    assert((await exportOne("Export scenario",p)).scenarios[0].result);await c.close();
    const c2=await browser.newContext();const p2=await c2.newPage();await open("PLTR",p2);
    await p2.evaluate(k=>localStorage.setItem(k,"invalid json"),key);await p2.reload();await p2.getByRole("alert").waitFor();
    assert.equal(await p2.evaluate(k=>localStorage.getItem(k),key),"invalid json");await c2.close();
  });
  await check("Three-way comparison and controls fit desktop, tablet and narrow mobile",async()=>{
    await open();await page.locator("[data-saved-scenario]").first().waitFor();
    for(const name of ["Base","Upside","Downside"])await page.getByRole("checkbox",{name:`Compare ${name}`,exact:true}).check();
    await page.getByLabel("Edit Upside",{exact:true}).click();await ack();
    for(const width of [1440,820,390,320]) {
      await page.setViewportSize({width,height:1050});await overflow();
      await screenshot(`scenario-${width}`);
      const table=page.locator(".scenario-comparison-scroll");
      assert(await table.evaluate(el=>el.scrollWidth>=el.clientWidth));
      if(width<600)await table.evaluate(el=>el.scrollLeft=el.scrollWidth);
      if(width===390) {
        await page.locator(".research-assumptions").scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,"mobile-controls.png")});
        await table.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,"mobile-comparison.png")});
      }
    }
  });
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
} catch(error) {checks.push({name:"verification",status:"fail",error:String(error)});await screenshot("failure").catch(()=>{});throw error;}
finally {fs.writeFileSync(path.join(out,"verification.json"),JSON.stringify({testedAt:new Date().toISOString(),base,api,checks,errors,writes},null,2));await browser.close();}
