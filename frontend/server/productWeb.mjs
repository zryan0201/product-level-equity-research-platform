import sources from "../src/lib/productSources.json" with {type:"json"};
import { issuerIndex, searchProductFilings } from "./edgar.mjs";
import { filingPassage } from "./filingEvidence.mjs";
import {reviewedContext} from "./reviewedContext.mjs";
import records from "./productEvidence.json" with {type:"json"};
import { directory, fetchOfficial, openSearch } from "./webSources.mjs";

// Trust issuer identities, not search rankings. These are additional vendor
// directories, not named products. Product links must be found at run time.
const catalogs=[
  {ticker:"DDOG",cik:1561550,url:"https://www.datadoghq.com/",topic:"SIEM"},
  {ticker:"NET",cik:1477333,url:"https://www.cloudflare.com/products/",topic:"Object storage"},
];
const rules={
  "Endpoint security":{
    category:/\b(?:endpoint|xdr|edr)\b/i,
    evidence:/\bendpoint (?:security|protection|detection)|\b(?:protection|detection and response) for endpoints?\b/i,
    task:"protecting endpoints or detecting threats on them",
  },
  "Object storage":{
    category:/\b(?:object storage|cloud storage|blob storage|b2|r2|s3)\b/i,
    evidence:/\bobject storage\b/i,task:"storing and retrieving objects in the cloud",
  },
  "SIEM":{
    category:/\bsiem\b/i,evidence:/\bsiem\b/i,context:/detect|investigat|unif(?:y|ies)|consolidat|monitor|analy[zs]|security operations/i,task:"monitoring and investigating security events with SIEM",
  },
  "AI accelerators":{
    category:/\b(?:gpus?|ai accelerators?|tensor processing units|ai chips?|trainium|blackwell|gb200|gaudi|instinct)\b/i,
    evidence:/\binference\b/i,context:/\b(?:train\w*|chip\w*|GPUs?|TPUs?|accelerator\w*|AI|LLMs?|language models?|models?|compute|deep learning)\b/i,task:"running AI model inference",
  },
  "Coherent optical transport":{
    category:/wavelogic|pse-6s|coherent optic/i,evidence:/\bcoherent\b.{0,65}\b(?:optic\w*|wavelength|transport|transmission|solution\b|modem\b)|\boptical\b.{0,55}\bcoherent\b/i,
    task:"transporting data using coherent optics",
  },
  "Network orchestration":{
    category:/orchestrat|blue planet|network services platform/i,
    evidence:/\b(?:service|network|domain)\b.{0,44}\borchestrat\w*|\borchestrat\w*\b.{0,44}\b(?:network|services?)\b/i,
    task:"orchestrating network services",
  },
};
const normalize=s=>s.toLowerCase().replace(/[®™]/g,"").replace(/[^a-z0-9]+/g," ").trim();
const negative=/\b(?:does not|do not|cannot|no longer|discontinued|sunset|retired|end of (?:life|sale|support)|unavailable|lack(?:s|ing)?|not (?:a|an|support\w*)|without (?:an? )?(?:endpoint|object storage|siem|inference|support|protection)|instead of|vs\.?|versus|migrat\w+ from|replace[sd]? legacy|integrat\w+ with)\b/i;
const publicity=/\b(?:industry.leader|names .{0,50} a leader|award[- ]winning|awards?|what.s new|magic quadrant|webinar|assessment|report|don.t want|migration|definitions?)\b/i;
const nonProduct=/\b(?:blog|news|training course|support center|case stud(?:y|ies)|webinar|partners?|alternatives|comparison|what is|careers|documentation|access denied|not found|security checkpoint)\b/i;

// An external URL can nominate a product, never an origin, arbitrary path,
// query, redirect, or a public issuer. No user-supplied URLs enter fetch.
export function candidate(raw,topic) {
  let u;
  try { u=new URL(raw); } catch {return;}
  if (u.protocol!=="https:" || u.username || u.password || u.port || u.search ||
      !/^\/[a-zA-Z0-9_/-]{2,155}(?:\.html)?$/.test(u.pathname) || nonProduct.test(normalize(u.pathname))) return;
  u.hash="";
  const known=sources.find(s=>s.url===u.href);
  if (known) return known.topic===topic ? known : undefined;
  const issuer=[...sources,...catalogs].find(s=>new URL(s.url).origin===u.origin);
  if (!issuer || !/^\/(?:(?:en-us|en)\/)?(?:products?|data-center|platform|security\/business|cortex|accelerators|optical-networks|ip-networks)\//.test(u.pathname)) return;
  if (!rules[topic]?.category.test(normalize(u.pathname))) return;
  return {ticker:issuer.ticker,cik:issuer.cik,url:u.href,topic};
}

function excerpt(line,pattern) {
  const match=pattern.exec(line);
  if (!match) return;
  const words=[...line.matchAll(/\S+/g)];
  const i=words.findIndex(w=>w.index+w[0].length>match.index);
  const start=Math.max(0,Math.min(i-8,words.length-23));
  const fragment=line.slice(words[start].index,words[start+23]?.index).trim();
  // Return one contiguous, short passage, not a stitched paraphrase.
  const end=fragment.slice(match.index-words[start].index+match[0].length).search(/[.!?](?: |$)/);
  return end<0 ? fragment : fragment.slice(0,match.index-words[start].index+match[0].length+end+1);
}

export function verifyProduct(item,page) {
  const rule=rules[item.topic];
  const identity=page.title+" "+page.heading;
  if (!rule || !page.title || nonProduct.test(identity) || negative.test(identity)) return;
  // Newly discovered pages must identify a concrete product in both the
  // heading/title and URL. Generic category pages cannot name a peer.
  const path=normalize(new URL(item.url).pathname.split("/").filter(Boolean).at(-1).replace(/\.html$/,""));
  const name=item.name ?? page.title.split(/\s+[|–—-]\s+|:/)[0].trim();
  if (name.length<2 || name.length>76 || !normalize(name) ||
      !((" "+normalize(page.title)+" ").includes(" "+normalize(name)+" ") ||
        (" "+normalize(page.heading)+" ").includes(" "+normalize(name)+" "))) return;
  if (!item.name && (path.length<2 || !normalize(name).includes(path) ||
    normalize(name)===normalize(item.topic) || normalize(name)==="products" ||
    !rule.category.test(identity))) return;
  const supports=s=>s && rule.evidence.test(s) && !negative.test(s) && !nonProduct.test(s) &&
    !publicity.test(s) && (!rule.context || rule.context.test(excerpt(s,rule.evidence)));
  const lines=page.lines.filter(supports);
  if (!lines.length) return;
  const descriptions=[page.description,...lines].filter(supports);
  const strength=s=>4*Number(normalize(s).includes(normalize(name)))+
    2*Number(/provides?|offers?|automate|scalable|built|deliver|unif(?:y|ies)|designed|stor(?:e|ing)|detects?|protects?/i.test(s))+
    Number(s.length>60 && s.length<210);
  const match=descriptions.sort((a,b)=>strength(b)-strength(a))[0];
  if (!match) return;
  const supporting=lines.filter(line=>line!==match && normalize(line).includes(normalize(name)) &&
    !line.includes(excerpt(match,rule.evidence))).slice(0,1).map(s=>excerpt(s,rule.evidence));
  return {ticker:item.ticker,cik:item.cik,name,url:item.url,via:item.via,supporting,sourceType:"Product page",
    title:page.title.slice(0,160),quote:excerpt(match,rule.evidence),
    checked:page.checked,sha256:page.sha256};
}

export const findAnchor=(ticker,id)=>sources.find(s=>s.ticker===ticker&&s.id===id);

export async function compareWeb(anchor,signal,tools={directory,fetchOfficial,openSearch,searchProductFilings,records,context:reviewedContext}) {
  signal.throwIfAborted();
  const {topic}=anchor;
  const index=issuerIndex(await tools.directory(signal),Date.now());
  const current=s=>index.tickers.get(s.ticker)?.cik===s.cik;
  if (!current(anchor)) throw Error("issuer");
  const attempts=[];
  async function inspect(item) {
    const check={ticker:item.ticker,url:item.url,via:item.via,state:"unavailable"};
    attempts.push(check);
    let proof;
    try {
      const page=await tools.fetchOfficial(item.url,signal);
      proof=verifyProduct(item,page);
      check.state=proof ? "supported":"insufficient";
      if (/\b(?:discontinued|retired|end of (?:life|support|sale)|no longer available)\b/i.test(
        [page.title,page.heading,page.description].join(" "))) return;
    } catch { signal.throwIfAborted(); }
    // Only approved identities get fallback searches. Never forward words from
    // arbitrary search hits to EDGAR or reuse another model's archived pages.
    if (!item.id) return proof;
    const documents=(tools.records??[]).filter(d=>d.id===item.id && d.ticker===item.ticker &&
      d.cik===item.cik && d.name===item.name && d.quote.includes(item.name) &&
      Date.parse(d.checked)<=Date.now()+86400000 && (!d.issued || Date.parse(d.issued)<=Date.now()));
    if (!proof && tools.searchProductFilings) {
      const query={ticker:item.ticker,url:item.name+" · exact product name",via:"filing",state:"unavailable"};
      attempts.push(query);
      try {
        const bounded=AbortSignal.any([signal,AbortSignal.timeout(4200)]);
        proof=await tools.searchProductFilings(item,bounded,(doc,row)=>filingPassage(item,doc,row,rules[topic]));
        query.state=proof ? "supported":"insufficient";
        if (proof) query.url=proof.url;
      } catch {signal.throwIfAborted();}
    }
    const extras=[];
    for (const doc of documents) {
      if (doc.url===proof?.url) continue;
      const verified={...doc,via:"archive"};
      attempts.push({ticker:item.ticker,url:doc.url,via:"archive",state:"supported"});
      if (!proof) proof=verified;
      else extras.push(verified);
    }
    if (proof) {
      for (const note of tools.context?.(item)??[]) {
        if (!extras.some(d=>d.url===note.url))
          attempts.push({ticker:item.ticker,url:note.url,via:note.via,state:"supported"});
        extras.push(note);
      }
      return {...proof,extras};
    }
  }
  const base=await inspect({...anchor,via:"inventory"});
  const response={version:2,topic,task:rules[topic].task,asOf:index.asOf,anchor:base??null,attempts,
    search:{status:"skipped",results:0,eligible:0},matches:[]};
  if (!base) return response;
  const selected=new Map();
  function add(item,via) {
    if (!item || item.topic!==topic || item.cik===anchor.cik || !current(item) ||
        selected.has(item.cik) || selected.size>=5) return;
    selected.set(item.cik,{...item,via});
  }
  const urls=await tools.openSearch(anchor,signal).catch(()=>null);
  signal.throwIfAborted();
  for (const url of urls??[]) add(candidate(url,topic),"search");
  response.search={status:urls ? "complete":"unavailable",results:urls?.length??0,eligible:selected.size};
  for (const catalog of catalogs.filter(c=>c.topic===topic&&current(c)&&c.cik!==anchor.cik&&!selected.has(c.cik))) {
    const check={ticker:catalog.ticker,url:catalog.url,via:"directory",state:"unavailable"};
    attempts.push(check);
    try {
      const {links}=await tools.fetchOfficial(catalog.url,signal);
      check.state="insufficient";
      for (const link of links) {
        let url;
        try {url=new URL(link.path,catalog.url);} catch {continue;}
        if (url.origin!==new URL(catalog.url).origin) continue;
        const item=candidate(url.href,topic);
        if (item) {add(item,"directory");check.state="link";break;}
      }
    } catch {signal.throwIfAborted();}
  }
  for (const s of sources) add(s,"inventory");
  // A slow vendor cannot prevent faster independent checks from finishing.
  const peers=await Promise.all([...selected.values()].map(async item=>{
    const result=await inspect(item);
    if (result || item.via!=="search") return result;
    const fallback=sources.find(s=>s.cik===item.cik && current(s) && s.topic===topic && s.url!==item.url);
    if (fallback) return inspect({...fallback,via:"inventory"});
  }));
  response.matches=peers.filter(Boolean).map(p=>({...p,catalog:index.core[p.ticker]===p.cik}));
  return response;
}
