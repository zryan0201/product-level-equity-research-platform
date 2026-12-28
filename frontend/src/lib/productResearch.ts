import sources from "./productSources.json" with {type:"json"};
import type { Finding, Investigation, Step, Subject } from "./researchAgent.ts";

import type { ResearchSource } from "./research.ts";

type Seed=typeof sources[number];
type Page={ticker:string;cik:number;name:string;url:string;title:string;quote:string;sha256:string;
  checked:string;via:"search"|"directory"|"inventory";catalog?:boolean};
type Check={ticker:string;url:string;via:Page["via"];state:"insufficient"|"unavailable"|"link"|"supported"};
type ResponseData={anchor:Page|null;matches:Page[];topic:string;task:string;asOf:string;
  attempts:Check[];search:{status:"complete"|"unavailable"|"skipped";results:number;eligible:number}};

export const originLabels={search:"Web search",directory:"Vendor directory",inventory:"Source inventory"};
export const webSources=(ticker:string)=>sources.filter(s=>s.ticker===ticker);
const states={supported:"Product and use confirmed",link:"Found a product link",
  insufficient:"Insufficient product evidence",unavailable:"Page or crawl permission unavailable"};

function source(p:Page):ResearchSource {
  const u=new URL(p.url);
  if (u.protocol!=="https:" || u.username || u.password || !p.quote || !/^[a-f0-9]{64}$/.test(p.sha256))
    throw Error("Invalid product evidence");
  return {id:p.url,url:u.href,title:p.ticker+" · "+p.title,quote:p.quote,sha256:p.sha256,
    date:p.checked.slice(0,10),dateLabel:"Retrieved"};
}

export async function investigateProducts(subject:Subject,seed:Seed,signal:AbortSignal,
  progress:(steps:Step[])=>void):Promise<Investigation> {
  const {ticker,offering}=subject;
  if (!seed || seed.ticker!==ticker || (offering && offering.name!==seed.name)) throw Error("scope");
  const base={ticker,tool:"Official product pages",purpose:`Check ${seed.name}, then look for evidence of the same use at other listed issuers.`};
  progress([{...base,state:"working",outcome:"Searching and reading vendor pages…"}]);
  const params=new URLSearchParams({ticker,product:seed.id});
  const res=await fetch("/.netlify/functions/products?"+params,{signal,credentials:"omit",referrerPolicy:"no-referrer"});
  if (!res.ok) throw Error("Product discovery unavailable");
  const data:ResponseData=await res.json();
  signal.throwIfAborted();
  const {anchor,matches,attempts,search}=data;
  if (data.topic!==seed.topic || (anchor && (anchor.ticker!==ticker || anchor.cik!==seed.cik ||
      anchor.url!==seed.url || anchor.name!==seed.name))) throw Error("Mismatched product");
  const trace:Step[]=[{...base,state:"done",outcome:seed.name+" · "+seed.topic},
    {ticker,tool:"Listed issuers",state:"done",purpose:"Match each approved site to a current ticker and SEC issuer ID.",outcome:"Directory: "+data.asOf}];
  if (search.status!=="skipped") trace.push({ticker,tool:"Open web",state:"done",
    purpose:"Look for candidates. Search snippets are not evidence.",
    outcome:search.status==="complete" ? `${search.results} URLs · ${search.eligible} eligible issuers` :
      "Search unavailable. Checking official sources only."});
  for (const a of attempts) trace.push({tool:originLabels[a.via],ticker:a.ticker,
    purpose:a.url,outcome:states[a.state],state:a.state==="unavailable"?"failed":"done"});
  const findings:Finding[]=[];
  const seen=new Set([seed.cik]);
  if (anchor) for (const p of matches) {
    if (seen.has(p.cik) || p.ticker===ticker || offering?.peers.some(peer=>peer.ticker===p.ticker&&peer.status==="ecosystem")) continue;
    seen.add(p.cik);
    findings.push({kind:"inference",label:p.name,text:`Both vendors document ${data.task}. This supports a comparison, not interchangeability.`,
      product:{anchor:anchor.name,ticker:p.ticker,cik:p.cik,anchorCik:anchor.cik,topic:data.topic,via:p.via,catalog:!!p.catalog},
      sources:[source(anchor),source(p)]});
  }
  const count=findings.length;
  if (!count) findings.push({kind:"gap",label:anchor ? "No supported product pair":"Anchor evidence missing",
    text:anchor ? "None of the pages checked established a comparable offering. This does not rule out competition." :
      attempts[0]?.state==="unavailable" ? "The official product page could not be read. No peer claim was made." :
      "The official page did not confirm both the product and its use. No peer claim was made.",
    sources:anchor ? [source(anchor)]:[]});
  const partial=!count || search.status!=="complete" || trace.some(t=>t.state==="failed");
  const summary=count ? `${count} product ${count===1?"candidate":"candidates"} with evidence from both vendors.` : "Product comparison withheld.";
  return {goal:"products",version:1,subject:seed.name,ticker,offeringId:offering?.id??null,trace,findings,
    requests:attempts.length+1+Number(search.status!=="skipped"),completedAt:new Date().toISOString(),
    status:partial?"partial":"review",summary:summary+(search.status==="unavailable" ? " Open-web search unavailable. Official sources only.":""),
    followUps:count ? ["Check buyer requirements, deployment model and pricing before treating products as substitutes."] :
      ["Try the filings search for issuer-level leads, or recheck the official pages later."]};
}
