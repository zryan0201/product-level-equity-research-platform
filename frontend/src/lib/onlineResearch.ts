import type { Finding, Investigation, Step, Subject } from "./researchAgent.ts";
import type { ResearchSource } from "./research.ts";
import { capabilities, normalizeText, passages, provider, weak } from "./capabilities.ts";

export type Issuer = {ticker:string; cik:number; name:string};
type Mention = Issuer & {mention:string; passage:string; prospective:boolean};
export type Report = {
  issuer:Issuer; filing:{form:string; date:string; url:string; accession:string; sha256:string};
  retrieved:string; directory:string; text:string; named:Mention[];
};
export type DiscoveryTools = {
  report:(ticker:string, signal:AbortSignal)=>Promise<Report>;
  search:(ticker:string, topic:string, signal:AbortSignal)=>Promise<Issuer[]>;
  listed:(issuer:Issuer)=>boolean;
  inCatalog:(ticker:string)=>boolean;
  mode:()=>string;
  plan?:(question:string,topics:string[],signal:AbortSignal)=>Promise<string | undefined>;
};

export function validReport(d:Report,ticker:string) {
  if (d?.issuer?.ticker!==ticker || !Number.isSafeInteger(d.issuer.cik) || d.issuer.cik<1 ||
     !d.filing || !Array.isArray(d.named) || typeof d.text!=="string") return false;
  const {form,url,date,accession,sha256}=d.filing;
  const base=`https://www.sec.gov/Archives/edgar/data/${d.issuer.cik}/${accession?.replace(/-/g,"")}/`;
  return ["10-K","20-F","40-F"].includes(form) && /^\d{10}-\d\d-\d{6}$/.test(accession) &&
    /^[a-f0-9]{64}$/.test(sha256) && /^\d{4}-\d\d-\d\d$/.test(date) && Date.parse(date)<=Date.parse(d.retrieved) &&
    Date.parse(d.retrieved)<=Date.now()+86400000 && url.startsWith(base) && /^[\w-][\w.-]*\.html?$/i.test(url.slice(base.length));
}

function source(d:Report,quote:string):ResearchSource {
  const f=d.filing;
  return {id:f.accession,title:`${d.issuer.ticker} · ${f.form} · checked ${d.retrieved.slice(0,10)}`,
    url:f.url,sha256:f.sha256,date:f.date,dateLabel:"Filed",quote};
}

function words(s:string) {
  return new Set(normalizeText(s).match(/[a-z0-9-]{4,}/g)?.filter(w=>
    !/^(?:what|which|competes?|competing|their|does|company|companies|product|products|with|that|this|from|using|provides?|include|customers?|services?|solutions?|platform|software|business|other|technology|based|competitors?)$/.test(w)));
}

function relevance(s:string,tokens:Set<string>) {
  return [...words(s)].filter(w=>tokens.has(w)).length;
}

function passageFor(lines:string[],topic:string,tokens:Set<string>) {
  return lines.filter(s=>normalizeText(s).includes(topic) && !weak.test(s) && provider.test(s) && s.length<800)
    .sort((a,b)=>relevance(b,tokens)-relevance(a,tokens))[0];
}

export async function investigateOnline(subject:Subject,question:string,tools:DiscoveryTools,
  signal:AbortSignal,onTrace:(trace:Step[])=>void):Promise<Investigation> {
  const {ticker,offering}=subject;
  const trace:Step[]=[], findings:Finding[]=[], followUps:string[]=[];
  const name=offering?.name ?? ticker;
  const prompt=question.trim().slice(0,240);
  const topicWords=words(`${prompt} ${name} ${offering?.description ?? ""} ${offering?.useCases.join(" ") ?? ""}`);
  const deadline=AbortSignal.timeout(40000);
  const abort=AbortSignal.any([signal,deadline]);
  let requests=0, limited=false;
  const emit=()=>onTrace(trace.map(s=>({...s})));
  const log=(tool:string,purpose:string,outcome:string)=>{
    trace.push({tool,ticker,purpose,outcome,state:"done"});
    emit();
  };
  async function read<T>(target:string,tool:string,purpose:string,run:()=>Promise<T>,describe:(v:T)=>string) {
    signal.throwIfAborted();
    if (requests>=5 || limited || deadline.aborted) return;
    requests++;
    const step:Step={ticker:target,tool,purpose,state:"working",outcome:""};
    trace.push(step);
    emit();
    try {
      const value=await run();
      abort.throwIfAborted();
      step.outcome=describe(value);
      step.state="done";
      return value;
    } catch(error) {
      signal.throwIfAborted();
      limited=error instanceof Error && error.message==="limited";
      step.outcome=limited ? "SEC rate limit. Stopped." : "Unavailable or mismatched issuer. No conclusion.";
      step.state="failed";
      followUps.push(`Check ${target} directly in EDGAR before relying on this screen.`);
    } finally { emit(); }
  }
  function report(target:string,cik?:number) {
    return read(target,"Annual filing",cik ? "Check the other issuer's own business description." : "Locate annual business and competition disclosures.",
      async()=>{
        const d=await tools.report(target,abort);
        if (!validReport(d,target) || !tools.listed(d.issuer) || (cik && d.issuer.cik!==cik)) throw Error("identity");
        return d;
      },d=>`${d.filing.form} · ${d.filing.date} · ${tools.mode()}`);
  }
  function finish(summary:string):Investigation {
    signal.throwIfAborted();
    const incomplete=trace.some(s=>s.state==="failed") || findings.some(f=>f.kind==="gap") || deadline.aborted;
    return {goal:"online",version:1,ticker,subject:name,question:prompt,summary,offeringId:offering?.id ?? null,
      completedAt:new Date().toISOString(),findings,trace,requests,followUps,status:incomplete?"partial":"review"};
  }
  const anchor=await report(ticker);
  if (!anchor) {
    findings.push({label:"No usable annual filing",kind:"gap",sources:[],
      text:"The online source was unavailable or outside coverage. This does not indicate a lack of competition."});
    return finish("Discovery incomplete. Use the catalog checks or retry later.");
  }
  const q=normalizeText(prompt);
  const product=offering ? normalizeText(offering.name) : "";
  const lines=passages(anchor.text);
  const topics=capabilities.filter(topic=>lines.some(l=>normalizeText(l).includes(topic) && !weak.test(l)));
  const score=(t:string)=>100*Number(q.includes(t))+10*relevance(t,topicWords)+
    8*Number(!!passageFor(lines,t,topicWords))+
    5*Number(!!product && lines.some(l=>normalizeText(l).includes(product) && normalizeText(l).includes(t)));
  topics.sort((a,b)=>score(b)-score(a));
  const explicit=capabilities.find(t=>q.includes(t));
  let topic=explicit ? topics.find(t=>t===explicit) : topics[0];
  let model=false;
  if (!explicit && prompt && topics.length>1 && tools.plan) {
    const choice=await tools.plan(prompt,topics,abort).catch(()=>undefined);
    signal.throwIfAborted();
    if (choice && topics.includes(choice)) { topic=choice; model=true; }
  }
  const context=topic ? passageFor(lines,topic,topicWords) : undefined;
  const topicMention=topic && lines.find(l=>normalizeText(l).includes(topic) && !weak.test(l));
  log(model ? "On-device language model" : "Evidence-based query",
    "Choose a capability present in the annual filing.",topic ?? "Only direct competition statements qualify.");
  const known=new Set(offering?.peers.map(p=>p.ticker) ?? []);
  const excluded=new Set(offering?.peers.filter(p=>p.status==="ecosystem").map(p=>p.ticker) ?? []);
  const eligible=(p:Issuer)=>p.cik!==anchor.issuer.cik && p.ticker!==ticker && tools.listed(p) && !excluded.has(p.ticker);
  const direct=(p:Mention)=>!!product && normalizeText(p.passage).includes(product);
  const asked=(p:Mention)=>q.includes(normalizeText(p.mention)) || q.split(/\W+/).includes(p.ticker.toLowerCase());
  const strength=(p:Mention)=>100*Number(asked(p))+50*Number(direct(p))+20*Number(!!topic&&normalizeText(p.passage).includes(topic))+
    relevance(p.passage,topicWords)-5*Number(p.prospective);
  const names=anchor.named.filter(p=>eligible(p) && p.mention && p.passage.includes(p.mention) &&
    anchor.text.includes(p.passage)).sort((a,b)=>strength(b)-strength(a));
  const candidates=new Map<number,Issuer & {named?:Mention}>();
  for (const p of names) if (!candidates.has(p.cik)) candidates.set(p.cik,{...p,named:p});
  const namedCount=candidates.size;
  const focus=names.some(direct);
  const evidence=product && lines.find(s=>normalizeText(s).includes(product) && provider.test(s) && !weak.test(s));
  if (context || evidence || topicMention) {
    const excerpt=context || topicMention || evidence;
    findings.push({kind:"record",label:topic ? `${ticker} · ${topic}` : name,
      text:excerpt || "",sources:[source(anchor,excerpt || "")]});
  }
  if (namedCount<3) {
    const hits=await read(ticker,"Filing search",context ? `Find other filings discussing "${topic}".` : "Check which other issuers name this company.",
      ()=>tools.search(ticker,context && topic ? topic : "",abort),rows=>`${rows.length} leads · ${tools.mode()}`);
    for (const p of hits ?? []) if (eligible(p) && !candidates.has(p.cik)) candidates.set(p.cik,p);
  }
  log("Issuer screen","Require a different exchange-listed issuer and exclude known partners.",
    `${namedCount} named · ${candidates.size-namedCount} additional leads. Inspect up to three.`);
  const namedHere:string[]=[], reverseHere:string[]=[], future:string[]=[], similar:string[]=[];
  for (const p of [...candidates.values()].slice(0,3)) {
    const peer=await report(p.ticker,p.cik);
    const support=peer && topic && passageFor(passages(peer.text),topic,topicWords);
    const named=p.named;

    const reverse=peer?.named.find(m=>m.ticker===ticker && m.cik===anchor.issuer.cik && !m.prospective &&
      m.mention && m.passage.includes(m.mention) && peer.text.includes(m.passage));
    if (!named && reverse && peer) {
      const sources=[source(peer,reverse.passage)];
      if (context && topic && normalizeText(reverse.passage).includes(topic)) sources.unshift(source(anchor,context));
      findings.push({kind:"record",label:`${p.ticker} · ${p.name}`,
        text:`${p.ticker} names ${ticker} in its own competition discussion. This is the other issuer's assessment, not a product substitution claim.`,
        sources,discovery:{ticker:p.ticker,cik:p.cik,scope:"reverse",catalog:tools.inCatalog(p.ticker),known:known.has(p.ticker)}});
      reverseHere.push(p.ticker);
      continue;
    }
    if (!named && (!support || !context || !peer)) continue;
    const scope=named ? named.prospective ? "prospective" : "named" : "overlap";
    const claim=named ? named.prospective ? `${ticker} flagged possible future competition.` :
      direct(named) ? `${ticker} names ${p.name} in the ${name} competition discussion.` :
      `${ticker} names this issuer in a competition discussion.${offering ? " This is not a direct match to "+name+"." : ""}` :
      `Both issuers discuss ${topic}. This is a search lead, not a named competitor.`;
    const sources=[source(anchor,named?.passage ?? context!)];
    if (support && context && peer) sources.push(source(peer,support));
    if (!named) similar.push(p.ticker);
    else if (named.prospective) future.push(p.ticker);
    else namedHere.push(p.ticker);
    findings.push({kind:named && !named.prospective ? "record":"inference",label:`${p.ticker} · ${p.name}`,
      text:claim+(support && context && named ? ` Both filings also mention ${topic}.` : ""),sources,
      discovery:{ticker:p.ticker,cik:p.cik,scope,catalog:tools.inCatalog(p.ticker),known:known.has(p.ticker)}});
  }
  if (!findings.some(f=>f.discovery)) {
    findings.push({kind:"gap",label:"No supported public lead",text:"No lead cleared the source checks. This is not evidence of no competition.",
      sources:[source(anchor,"")]});
    followUps.push("Check a different capability or inspect the issuer's competition section.");
  } else {
    followUps.push("Compare deployment requirements and customer use cases before assuming that either product can replace the other.");
  }
  if (offering && !focus) followUps.push(`Look for an explicit ${name} reference before attributing company-level competition to this product.`);
  const answer:string[]=[];
  if (namedHere.length) {
    const specific=offering && namedHere.every(t=>names.some(p=>p.ticker===t && direct(p)));
    answer.push(`${ticker} names ${namedHere.join(", ")} in its ${specific ? name+" " : ""}competition discussion.`);
  }
  if (future.length) answer.push(`${ticker} flags possible competition from ${future.join(", ")}.`);
  if (reverseHere.length) answer.push(`${reverseHere.join(", ")} ${reverseHere.length===1?"names":"name"} ${ticker} in competition disclosures, not the other way around in these results.`);
  if (similar.length) answer.push(`Also investigate ${similar.join(", ")} for ${topic}. Shared capabilities alone do not establish competition.`);
  if (!answer.length) answer.push("No supported match in the filings checked. Coverage is limited.");
  if (offering && !focus) answer.push(`These are company-level findings, not proven substitutes for ${name}.`);
  return finish(answer.join(" "));
}
