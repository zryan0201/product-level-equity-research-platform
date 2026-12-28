import {readFileSync,existsSync,mkdirSync,writeFileSync,renameSync} from "node:fs";
import {join} from "node:path";
import {readSnapshot} from "./backend-fixtures.mjs";
import {discover,issuerIndex} from "../server/edgar.mjs";
import {capabilities,normalizeText,passages,provider,weak} from "../src/lib/capabilities.ts";

const root=process.argv[2];
if (!root || !process.env.SEC_USER_AGENT?.includes("@")) throw Error("Supply output directory and SEC_USER_AGENT");
const market=JSON.parse(readFileSync(join(root,"market.json")));
const index=issuerIndex(market,Date.now());
const dir=join(root,"discovery");
mkdirSync(dir,{recursive:true});
const read=file=>existsSync(file) ? JSON.parse(readFileSync(file)) : null;
function publish(file,data) {
  writeFileSync(file+".tmp",JSON.stringify(data)+"\n");
  renameSync(file+".tmp",file);
}
const profiles={...readSnapshot("company_information").companies,...readSnapshot("offering_profiles").companies};
const universe=Object.keys(profiles).filter(t=>profiles[t].offerings.length && index.tickers.has(t));
// Also search issuers with catalog relationships but no product profile.
const related=Object.values(profiles).flatMap(p=>[...(p.comparables??[]),...(p.comparable_candidates??[])])
  .map(p=>p.peer_ticker).filter(t=>index.tickers.has(t));
const queue=new Set([...universe,...related]);
const records=[];
let failures=0,checks=0;

function excerptPack(doc) {
  const selected=new Set();
  const candidates=passages(doc.text).filter(p=>p.length<=650 && !weak.test(p));
  const labels=profiles[doc.issuer.ticker]?.offerings.map(o=>normalizeText(o.name)) ?? [];
  for (const phrase of [...capabilities,...labels]) {
    const lines=candidates.filter(p=>normalizeText(p).includes(phrase));
    const best=lines.find(s=>provider.test(s)) ?? lines[0];
    if (best && selected.size<30) selected.add(best);
  }
  const named=doc.named.filter(x=>x.passage.length<=950 && index.tickers.get(x.ticker)?.cik===x.cik);
  for (const x of named) selected.add(x.passage);
  return {...doc,named,text:[...selected].join("\n")};
}

for (const ticker of queue) {
  const listing=index.tickers.get(ticker);
  if (!listing) continue;
  const file=join(dir,ticker+".json");
  let doc=read(file);
  if (doc && doc.issuer.cik!==listing.cik) doc=null;
  const age=Date.now()-Date.parse(doc?.retrieved);
  const changed=market.filings[listing.cik]?.some(f=>["10-K","20-F","40-F"].includes(f.form) &&
    f.date>=(doc?.filing.date??"") && f.accession!==doc?.filing.accession);
  if (!doc || age>14*86400000 || changed) {
    checks++;
    try {
      const next=await discover(ticker,"",AbortSignal.timeout(24000));
      if (next.issuer.cik!==listing.cik || (doc && next.filing.date<doc.filing.date)) throw Error("identity");
      doc=excerptPack(next);
      publish(file,doc);
    } catch (error) {
      if (error.message==="limited") throw Error("SEC access limited. No new index published.");
      if (!["unlisted","missing"].includes(error.message)) failures++;
      console.log(ticker,doc ? "Keeping prior excerpt" : "No eligible excerpt",
        ["size","missing","identity","unlisted"].includes(error.message) ? error.message : "source unavailable");
      if (failures>=12 && failures>checks*0.3) throw Error("Too many unavailable sources");
    }
  }
  if (checks && checks%25===0 && records.length%5===0) console.log(checks,"issuer checks");
  if (!doc || Date.now()-Date.parse(doc.retrieved)>21*86400000 ||
      Date.now()-Date.parse(doc.filing.date)>550*86400000) continue;
  const text=normalizeText(doc.text);
  const topics=capabilities.filter(s=>text.includes(s));
  const statements=passages(doc.text).filter(line=>provider.test(line) && !weak.test(line)).map(normalizeText);
  const names=[...new Set(doc.named.filter(p=>!p.prospective && index.tickers.get(p.ticker)?.cik===p.cik).map(p=>p.ticker))];
  records.push({ticker,cik:listing.cik,name:listing.name,topics,names,
    supported:topics.filter(topic=>statements.some(s=>s.includes(topic)))});
  // One hop only. Do not recursively ingest the entire graph.
  if (universe.includes(ticker)) {
    for (const peer of doc.named) if (queue.size<universe.length+80) queue.add(peer.ticker);
  }
}
const file=join(dir,"index.json");
if (records.length<Math.max(10,(read(file)?.records.length??0)*0.9)) throw Error("Incomplete discovery inventory");
publish(file,{version:1,asOf:market.asOf,records});
console.log({profiles:universe.length,reports:records.length,checks,failures});
