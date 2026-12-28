import test from "node:test";
import assert from "node:assert/strict";
import { compareWeb,findAnchor } from "../server/productWeb.mjs";
import { productHits } from "../server/edgar.mjs";
import { filingPassage } from "../server/filingEvidence.mjs";
import { reviewedContext } from "../server/reviewedContext.mjs";
import records from "../server/productEvidence.json" with {type:"json"};
import { investigateProducts } from "../src/lib/productResearch.ts";
import { similarity,scoreReport,presets } from "../src/lib/similarity.ts";

const cien=findAnchor("CIEN","wavelogic"),nok=findAnchor("NOK","pse");
const signal=new AbortController().signal;
const blocked={
  fetchOfficial:async()=>{throw Error("blocked");},
  directory:async()=>({version:1,asOf:new Date().toISOString(),core:{CIEN:cien.cik,NOK:nok.cik},
    listings:[cien,nok].map(p=>({...p,exchange:"NYSE"}))}),
  openSearch:async()=>[],searchProductFilings:async()=>null,records,context:reviewedContext,
};
test("only current, single-issuer, supported SEC documents can become evidence",()=>{
  const id="0000123456-26-000123:";
  const hit=(fields={},file="deck.htm")=>({_id:id+file,
    _source:{ciks:["0000936395"],form:"8-K",file_type:"EX-99.2",file_date:"2026-07-01",...fields}});
  const hits=[hit(),hit({ciks:["936395","1"]}),hit({ciks:["1"]}),hit({file_date:"2027-01-01"}),
    hit({file_date:"2017-01-01"}),hit({file_type:"EX-10"}),hit({},"../deck.htm")];
  assert.deepEqual(productHits({hits:{hits}},cien.cik,Date.parse("2026-07-31")).map(p=>p.file),["deck.htm"]);
});

test("one shared keyword does not erase documented differences in storage or accelerator products",()=>{
  function compare(topic,a,b) {
    return similarity({product:{topic,anchorCik:1,cik:2},
      sources:[{issuerCik:1,quote:a},{issuerCik:2,quote:b}]},presets.Balanced);
  }
  const storage=compare("Object storage","Scalable cloud object storage",
    "Cloud object storage with scalability, data availability and security");
  assert.equal(storage.rows[1].fraction,1/3);
  assert.equal(storage.percent,77);
  const sparse=compare("Object storage","Scalable cloud object storage","Scale AI with object storage");
  assert.equal(sparse.percent,null);
  const compute=compare("AI accelerators","Confidential AI training, inference and federated learning",
    "Chips optimized for training and inference");
  assert.equal(compute.rows[1].fraction,1/3);
  assert.equal(compute.percent,69);
  assert(!compute.rows[1].left.includes("Scale"));
});

test("filing excerpts must show the exact model and use together, not hidden or negative text",()=>{
  const passage=html=>filingPassage(cien,{html},{form:"8-K",type:"EX-99.2",file:"presentation.htm"},
    {evidence:/coherent solution/i});
  const yes="WaveLogic 6 Extreme is a coherent solution";
  assert.equal(passage(yes).quote,yes);
  for(const s of ["WaveLogic 6 is a coherent solution","WaveLogic 6 Extreme-X is a coherent solution",
    "WaveLogic 6 Extreme was retired. Other coherent solution",
    "WaveLogic 6 Extreme and WaveLogic 6 Nano: a coherent solution",
    "<script>"+yes+"</script>","<div hidden>"+yes+"</div>","<div style='display:none'>"+yes+"</div>"])
    assert.equal(passage(s),undefined);
});

test("blocked vendor: prefer live filing and refuse context-only or wrong-issuer fallback",async()=>{
  const calls=[];
  const result=await compareWeb(cien,signal,{...blocked,searchProductFilings:async(p,s,match)=>{
    calls.push(p.ticker);
    if(p===nok || p.ticker==="NOK") return null;
    return match({html:"WaveLogic 6 Extreme: 1.6T coherent solution",url:"https://www.sec.gov/Archives/edgar/data/936395/example.htm"},
      {form:"8-K",type:"EX-99.2",file:"presentation.htm"});
  }});
  assert.deepEqual(calls,["CIEN","NOK"]);
  assert.equal(result.anchor.via,"filing");
  assert.equal(result.matches[0].via,"archive");
  const no=await compareWeb(cien,signal,{...blocked,records:records.map(d=>({...d,cik:0}))});
  assert.equal(no.anchor,null);
  assert.equal(no.search.status,"skipped");
});

test("dated evidence drives reproducible, user-weighted comparisons without changing the source record",async t=>{
  const data=await compareWeb(cien,signal,blocked);
  t.mock.method(globalThis,"fetch",async()=>Response.json(data));
  const report=await investigateProducts({ticker:"CIEN"},cien,signal,()=>{});
  const f=report.findings[0];
  assert.equal(f.product.ticker,"NOK");
  assert.equal(f.similarity.percent,58);
  assert.equal(f.similarity.coverage,100);
  assert.deepEqual(f.similarity.rows.map(r=>r.fraction),[1,0,.5,.75]);
  assert.deepEqual(f.similarity.rows[0].sourceIndexes,[0,1]);
  assert.deepEqual(f.similarity.rows[1].sourceIndexes.map(i=>f.sources[i].issuerCik),[cien.cik,nok.cik]);
  const other=scoreReport(report,{weights:presets.Technical,shortlist:["NOK"]});
  assert.equal(other.findings[0].similarity.percent,48);
  assert.deepEqual(other.findings[0].sources,f.sources);
  assert.deepEqual(report.criteria.shortlist,[]);
  assert.equal(f.similarity.percent,58);
  const thin={...f,sources:f.sources.slice(0,2)};
  assert.equal(similarity(thin,presets.Balanced).coverage,54);
  assert.equal(similarity(thin,presets.Balanced).percent,89);
  assert.equal(similarity(thin,presets.Deployment).percent,null);
  assert.equal(similarity(f,{use:100,features:0,context:0,rate:0}).percent,null);
  assert.equal(similarity(f,{use:0,features:0,context:0,rate:0}).percent,null);
  assert.throws(()=>similarity(f,{...presets.Balanced,use:NaN}));
});

test("optical rates exclude cellular generations, byte units and conflicting claims",()=>{
  const compare=quote=>similarity({product:{topic:cien.topic,anchorCik:1,cik:2},
    sources:[{issuerCik:1,quote},{issuerCik:2,quote:"1200 Gbps"}]},presets.Balanced);
  for(const s of ["5G deployment","4 TB","1.6 TB/s","1.6 Tb/s or 800 Gb/s"])
    assert.equal(compare(s).percent,null);
  assert.equal(compare("1.6 Tb/s").rows.at(-1).fraction,.75);
});

test("storage compares distinct features, not optical fields or repeated words",()=>{
  const f={product:{topic:"Object storage",anchorCik:1,cik:2},
    sources:[{issuerCik:1,quote:"Cloud encryption, encryption and replication"},
      {issuerCik:2,quote:"Cloud encryption"},{issuerCik:3,quote:"Replication"}]};
  assert.deepEqual(similarity(f,presets.Balanced).rows.map(x=>x.fraction),[1,.5,1]);
});
