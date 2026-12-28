import sources from "./productSources.json" with {type:"json"};
import type { Finding, Investigation, Step, Subject } from "./researchAgent.ts";
import type { ResearchSource } from "./research.ts";
import {presets,scoreReport} from "./similarity.ts";

type Seed=typeof sources[number];
type Page={ticker:string;cik:number;name:string;url:string;title:string;quote:string;sha256:string;
  checked:string;via:"search"|"directory"|"inventory"|"filing"|"archive"|"reviewed";digestScope?:"excerpt";catalog?:boolean;
  page?:number;issued?:string;sourceType?:string;extras?:Page[];supporting?:string[]};
type Check={ticker:string;url:string;via:Page["via"];state:"insufficient"|"unavailable"|"link"|"supported"};
type ResponseData={anchor:Page|null;matches:Page[];topic:string;task:string;asOf:string;
  attempts:Check[];search:{status:"complete"|"unavailable"|"skipped";results:number;eligible:number}};

export const originLabels={search:"Web search",directory:"Vendor directory",inventory:"Product page",
  filing:"Live SEC document",archive:"Checked document excerpt",reviewed:"Reviewed issuer context"};
export const webSources=(ticker:string)=>sources.filter(s=>s.ticker===ticker);
const states={supported:"Product and use confirmed",link:"Found a product link",
  insufficient:"Insufficient product evidence",unavailable:"Page or crawl permission unavailable"};

function source(p:Page,owner:Page):ResearchSource {
  const u=new URL(p.url);
  if (u.protocol!=="https:" || u.username || u.password || !p.quote || !/^[a-f0-9]{64}$/.test(p.sha256) ||
      p.cik!==owner.cik || p.ticker!==owner.ticker || p.name!==owner.name ||
      (p.via==="filing" && (u.hostname!=="www.sec.gov" || !u.pathname.startsWith(`/Archives/edgar/data/${p.cik}/`))))
    throw Error("Invalid product evidence");
  if(p.page)u.hash="page="+p.page;
  const date=p.issued??p.checked.slice(0,10);
  return {id:p.url,url:u.href,title:p.ticker+" · "+p.title,quote:p.quote,sha256:p.sha256,
    date,dateLabel:p.issued?"Published / filed":"Retrieved",issuerCik:p.cik,digestScope:p.digestScope??"document",retrievedAt:p.checked,
    provenance:originLabels[p.via],documentType:p.sourceType??"Product page"};
}
function additional(p:Page) {
  return [...(p.extras??[]).flatMap(x=>[source(x,p),...(x.supporting??[]).map(quote=>({...source(x,p),quote}))]),
    ...(p.supporting??[]).map(quote=>({...source(p,p),quote}))];
}

export async function investigateProducts(subject:Subject,seed:Seed,signal:AbortSignal,
  progress:(steps:Step[])=>void):Promise<Investigation> {
  const {ticker,offering}=subject;
  if (!seed || seed.ticker!==ticker || (offering && offering.name!==seed.name)) throw Error("scope");
  const base={ticker,tool:"Product evidence",purpose:`Check ${seed.name}, then look for evidence of the same use at other listed issuers.`};
  progress([{...base,state:"working",outcome:"Checking product pages, filings and supporting documents…"}]);
  const params=new URLSearchParams({ticker,product:seed.id});
  const res=await fetch("/.netlify/functions/products?"+params,{signal,credentials:"omit",referrerPolicy:"no-referrer"});
  if (!res.ok) throw Error("Product discovery unavailable");
  const data:ResponseData=await res.json();
  signal.throwIfAborted();
  const {anchor,matches,attempts,search}=data;
  if (data.topic!==seed.topic || (anchor && (anchor.ticker!==ticker || anchor.cik!==seed.cik ||
      (anchor.url!==seed.url && !["filing","archive"].includes(anchor.via)) || anchor.name!==seed.name)))
    throw Error("Mismatched product");
  const trace:Step[]=[{...base,state:"done",outcome:seed.name+" · "+seed.topic},
    {ticker,tool:"Listed issuers",state:"done",purpose:"Match each approved site to a current ticker and SEC issuer ID.",outcome:"Directory: "+data.asOf}];
  if (search.status!=="skipped") trace.push({ticker,tool:"Open web",state:"done",
    purpose:"Look for candidates. Search snippets are not evidence.",
    outcome:search.status==="complete" ? `${search.results} URLs · ${search.eligible} eligible issuers` :
      "Search unavailable. Checking official sources only."});
  const verified=new Set([anchor,...matches].map(p=>p?.ticker));
  for (const a of attempts) {
    const recovered=a.state==="unavailable" && verified.has(a.ticker);
    trace.push({tool:originLabels[a.via],ticker:a.ticker,
      purpose:a.url,outcome:states[a.state]+(recovered?". Another source supplied the evidence.":""),
      state:a.state==="unavailable" && !recovered?"failed":"done"});
  }
  const findings:Finding[]=[];
  const seen=new Set([seed.cik]);
  if (anchor) for (const p of matches) {
    if (seen.has(p.cik) || p.ticker===ticker || offering?.peers.some(peer=>peer.ticker===p.ticker&&peer.status==="ecosystem")) continue;
    seen.add(p.cik);
    findings.push({kind:"inference",label:p.name,text:`Shared use: ${data.task}.`,
      product:{anchor:anchor.name,ticker:p.ticker,cik:p.cik,anchorCik:anchor.cik,topic:data.topic,via:p.via,catalog:!!p.catalog},
      sources:[source(anchor,anchor),source(p,p),...additional(anchor),...additional(p)]});
  }
  const count=findings.length;
  if (!count) findings.push({kind:"gap",label:anchor ? "No supported product pair":"Anchor evidence missing",
    text:anchor ? "None of the checked materials established a comparable offering. This does not rule out competition." :
      "No available page or document established this exact product and use. The company name alone is not enough.",
    sources:anchor ? [source(anchor,anchor),...additional(anchor)]:[]});
  const partial=!count || search.status!=="complete" || trace.some(t=>t.state==="failed");
  const summary=count ? `${count} product ${count===1?"candidate":"candidates"} with evidence from both sides.` : "Product comparison withheld.";
  const fallback=anchor && ["filing","archive"].includes(anchor.via) ?
    ` ${seed.name}: ${anchor.sourceType} used in place of the product page.`:"";
  const report:Investigation={goal:"products",version:1,subject:seed.name,ticker,offeringId:offering?.id??null,trace,findings,
    requests:attempts.length+1+Number(search.status!=="skipped"),completedAt:new Date().toISOString(),
    status:partial?"partial":"review",summary:summary+fallback+(search.status==="unavailable" ? " Open-web search unavailable. Official sources only.":""),
    followUps:count ? ["Verify product availability, commercial terms and deployment constraints. Similarity is not a substitution probability."] :
      ["Check additional technical documents. An issuer-level mention alone cannot establish product equivalence."]};
  return count ? scoreReport(report,{weights:presets.Balanced,shortlist:[]}) : report;
}
