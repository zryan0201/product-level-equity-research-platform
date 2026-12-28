import { Parser } from "htmlparser2";
import { createHash } from "node:crypto";
import { setTimeout as wait } from "node:timers/promises";

const directoryURL = "https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json";
const forms = new Set(["10-K", "20-F", "40-F"]);
const day = 86400000;
const blocks = new Set(["div","p","li","tr","br","h1","h2","h3","h4","section","td"]);
const hidden = new Set(["script","style","head","ix:hidden","ix:header","noscript","svg","template"]);

export function businessText(html) {
  const paragraphs = [];
  let text = "", skip = 0;
  function flush() {
    const line = text.replace(/\s+/g," ").trim();
    if (line && !/^\d+$/.test(line)) paragraphs.push(line);
    text = "";
  }
  const parser = new Parser({
    onopentag(tag, attrs) {
      if (skip || hidden.has(tag) || attrs.hidden!=null ||
          /(?:display:\s*none|visibility:\s*hidden)/i.test(attrs.style ?? "")) skip++;
      else if (blocks.has(tag)) flush();
    },
    ontext(s) { if (!skip) text += s; },
    onclosetag(tag) {
      if (skip) skip--;
      else if (blocks.has(tag)) flush();
    },
  });
  parser.end(html);
  flush();
  const body = paragraphs.join("\n");
  // Avoid matching a table of contents or treating legal exhibits as product evidence.
  const start = [...body.matchAll(/(?:^|\n)[ \t]*item\s+(1[.:\s\u2013\u2014-]+business|4[.:\s\u2013\u2014-]+information on the company)\b/gi)]
    .filter(m=>m.index<45000).at(-1)?.index ?? 0;
  const section = body.slice(start,start+115000);
  const end = section.search(/\n[ \t]*item\s+(?:1a[.:\s\u2013\u2014-]+risk factors|5[.:\s\u2013\u2014-]+operating and financial review)\b/i);
  return (end>=0 ? section.slice(0,end) : section).trim();
}

// Only SEC paths constructed from validated filing identities may receive the SEC contact.
export async function issuerDocument(cik,accession,file,signal) {
  if (!process.env.SEC_USER_AGENT?.includes("@") || !Number.isSafeInteger(cik) || cik<1 ||
      !/^\d{10}-\d{2}-\d{6}$/.test(accession) || !/^[a-z0-9_-][\w.-]*\.html?$/i.test(file)) throw Error("identity");
  const url=`https://www.sec.gov/Archives/edgar/data/${cik}/${accession.replaceAll("-","")}/${file}`;
  const html=await read(url,signal);
  return {url,html,sha256:createHash("sha256").update(html).digest("hex"),checked:new Date().toISOString()};
}

export function productHits(payload,cik,now) {
  const rows=[];
  for (const hit of payload.hits.hits) {
    const {form,ciks,file_date:date,file_type:type}=hit._source;
    const [accession,file,...rest]=hit._id.split(":");
    // Multi-issuer merger exhibits require explicit review, not automated attribution.
    const age=now-Date.parse(date);
    if (ciks?.length!==1 || Number(ciks[0])!==cik || !(age>=0 && age<4*366*day) ||
        !["10-K","20-F","40-F","6-K","8-K"].includes(form) ||
        !(type===form || /^EX-99(?:\.|$)/.test(type)) ||
        !/^\d{10}-\d{2}-\d{6}$/.test(accession) || rest.length ||
        !/^[a-z0-9_-][\w.-]*\.html?$/i.test(file)) continue;
    rows.push({accession,file,date,form,type});
  }
  return rows.sort((a,b)=>b.date.localeCompare(a.date));
}

export async function searchProductFilings(product,signal,match) {
  if (!process.env.SEC_USER_AGENT?.includes("@")) throw Error("configuration");
  const {cik,name}=product;
  return cached("product:"+cik+":"+name,async()=>{
    const now=Date.now();
    const params=new URLSearchParams({q:`"${name}"`,ciks:String(cik).padStart(10,"0"),
      forms:"10-K,20-F,40-F,6-K,8-K",dateRange:"custom",
      startdt:new Date(now-4*365*day).toISOString().slice(0,10),enddt:new Date(now).toISOString().slice(0,10)});
    const raw=await read("https://efts.sec.gov/LATEST/search-index?"+params,signal);
    for (const row of productHits(JSON.parse(raw),cik,now).slice(0,2)) {
      let doc;
      try { doc=await issuerDocument(cik,row.accession,row.file,signal); }
      catch { signal.throwIfAborted(); continue; }
      const evidence=match(doc,row);
      if (evidence) return evidence;
    }
    return null;
  });
}

export function issuerIndex(feed, now) {
  const age = now - Date.parse(feed.asOf);
  if (feed.version!==1 || !Number.isFinite(age) || age < -day || age>7*day) throw Error("directory");
  const tickers = new Map(), issuers = new Map();
  for (const l of feed.listings) {
    if (!Number.isSafeInteger(l.cik) || l.cik<=0 || !/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(l.ticker) ||
        !l.name || !["NYSE","NYSE American","Nasdaq","CBOE","Cboe","BATS"].includes(l.exchange)) continue;
    // Historical profiles with a conflicting or missing CIK must not inherit a reused ticker.
    if (Object.hasOwn(feed.core,l.ticker) && feed.core[l.ticker]!==l.cik) continue;
    tickers.set(l.ticker,l);
    const existing=issuers.get(l.cik);
    if (!existing || (feed.core[l.ticker]===l.cik && feed.core[existing.ticker]!==l.cik)) issuers.set(l.cik,l);
  }
  return {tickers,issuers,core:feed.core,asOf:feed.asOf};
}

const suffix = /(?:[,.\s]+(?:incorporated|inc|corp(?:oration)?|limited|ltd|plc|holdings?|group|company|co|n\.?v|s\.?a))+$|[,.]+$/ig;
function aliases(index) {
  const names = new Map();
  for (const l of index.issuers.values()) {
    const catalog=index.core[l.ticker]===l.cik;
    const legal = l.name.replace(/\s*\/[A-Z]{2,4}\/?$/i,"").replace(/[.,]+$/,"")
      .replace(suffix,"").trim().toLowerCase();
    // Outside the catalog, require an unambiguous multi-word name. A common
    // word or an acronym from a new listing cannot establish competition.
    if (!catalog && (legal.length<9 || !/\s/.test(legal))) continue;
    const keys = [legal];
    const brand = legal.replace(/\s+(?:systems|technologies|technology|networks|communications|software|platforms)$/,"");
    if (catalog && brand.length>=5) keys.push(brand);
    if (catalog && /^[A-Z]{3,5}$/.test(l.ticker) && l.name.split(/\s+/).map(w=>w[0]).join("").startsWith(l.ticker)) keys.push(l.ticker.toLowerCase());
    for (const key of new Set(keys)) {
      if (key.length<3 || /^(?:other|advanced|on|global|power|network|international|sales|software|technology|services|enterprise|data|cloud|information|digital|systems|integrated|communications|supply|broad|security|solutions|app|all|new|customer|mobile|capital|business|partners|united|the|our|internet|future|group|first|companies|customers|key|industry|open|energy|marketing|product|hardware|products|online|providers|markets|performance|access|public|world|direct|range|primary|major|third|large|local|american|smart|common|core|platform|design|contents|target|future|real|service|management)$/i.test(key)) continue;
      if (names.has(key) && names.get(key)?.cik!==l.cik) names.set(key,null);
      else if (!names.has(key)) names.set(key,l);
    }
  }
  return names;
}

export function competition(text,index,cik) {
  const names = aliases(index);
  const found = new Map();
  const cue = /\b(?:competitors?\s+(?:(?:in|for|to)\s+[^.:\n]{1,90}?\s+)?(?:include|are|consist of)|competitors? including|compet(?:e|es|ing)\s+(?:directly\s+|primarily\s+|principally\s+|increasingly\s+)?with|competition (?:primarily |mainly )?from|competitive with)\b/i;
  let list = false;
  for (const line of text.split("\n")) {
    if (line.length<=3) continue;
    const intro = cue.test(line) && /:\s*$/.test(line);
    const bullet = list && (/^[•●▪·*-]/.test(line) || /\b(?:including|such as)\b/i.test(line));
    if (!bullet) list=intro;
    const sentences = bullet ? [line] : line.split(/(?<!\b(?:Inc|Ltd|Co|Corp|U\.S)\.)(?<=[.?!])\s+(?=[A-Z])/);
    for (const sentence of sentences) {
      const signal = sentence.match(cue);
      if (!signal && !bullet) continue;
      if (/\b(?:do(?:es)? not compete|no longer compete|compete with (?:us|our)|compete for talent|not (?:our )?competitors?|potential acquisition|prior to the acquisition)\b/i.test(sentence)) continue;
      const after = sentence.slice(signal ? signal.index+signal[0].length : 0);
      const candidates = after.split(/\b(?:whereas|however|while|our customers|our partners|our suppliers)\b/i)[0].slice(0,850);
      const words = [...candidates.matchAll(/[A-Za-z0-9&-]+/g)];
      for (let i=0;i<words.length;i++) {
        if (!/^[A-Z]/.test(words[i][0])) continue;
        for (let n=Math.min(6,words.length-i);n>0;n--) {
          const from=words[i].index, last=words[i+n-1];
          const phrase=candidates.slice(from,last.index+last[0].length);
          const match=names.get(phrase.toLowerCase());
          if (/^(?:ASIC|FPGA|GPU|CPU|IP|AI|OEM|SOC|ETF|API|IT|USA|ERP|CRM|SaaS|NAND|DRAM|APU|DSP|USB|OS|OEM|IoT|RAM|CDN|SOC|WAN|LAN|PC|IC|IP|SEC|R&D|SOFTWARE|NETWORKS)$/i.test(phrase)) continue;
          if (!match || match.cik===cik || (phrase.length<=4 && phrase!==phrase.toUpperCase() &&
            !match.name.toLowerCase().startsWith(phrase.toLowerCase()+" "))) continue;
          // A brand followed by a different proper name can be an unrelated issuer.
          const next=candidates.slice(last.index+last[0].length).match(/^\s+([A-Z][A-Za-z-]+)/)?.[1];
          if (next && !/^(?:Inc|Incorporated|Corp|Corporation|Ltd|Co|Limited|PLC)$/.test(next) &&
              !match.name.toLowerCase().startsWith((phrase+" "+next).toLowerCase())) continue;
          const evidence=sentence.trim();
          found.set(match.cik+":"+evidence,{ticker:match.ticker,cik:match.cik,
            name:match.name,mention:phrase,passage:evidence,prospective:/\b(?:expect|may|could|potential|future)\b/i.test(sentence)});
          i+=n-1;
          break;
        }
      }
    }
  }
  return [...found.values()].slice(0,32);
}

export function latestAnnual(data,listing,now) {
  if (Number(data.cik)!==listing.cik || !data.tickers?.includes(listing.ticker)) throw Error("identity");
  const filings=data.filings.recent;
  const i=filings.form.findIndex((form,i)=>forms.has(form) && Date.parse(filings.filingDate[i])<=now);
  if (i<0 || now-Date.parse(filings.filingDate[i])>550*day) return null;
  const accession=filings.accessionNumber[i], file=filings.primaryDocument[i];
  if (!/^\d{10}-\d{2}-\d{6}$/.test(accession) || !/^[A-Za-z0-9_-][\w.-]*\.html?$/i.test(file)) throw Error("document");
  return {date:filings.filingDate[i],form:filings.form[i],accession,
    url:`https://www.sec.gov/Archives/edgar/data/${listing.cik}/${accession.replaceAll("-","")}/${file}`};
}

export function searchHits(payload,index,anchor) {
  const seen=new Set([anchor.cik]), hits=[];
  for (const row of payload.hits.hits) {
    const s=row._source;
    if (!forms.has(s.file_type) || s.ciks?.length!==1) continue;
    const l=index.issuers.get(Number(s.ciks[0]));
    if (l && !seen.has(l.cik)) {
      seen.add(l.cik);
      hits.push({ticker:l.ticker,cik:l.cik,name:l.name});
    }
  }
  return hits.slice(0,12);
}

let blockedUntil=0, nextRead=0;
async function read(url,signal) {
  const publicFile=url===directoryURL;
  if (!publicFile) {
    const slot=Math.max(nextRead,Date.now());
    if (blockedUntil>slot || slot>Date.now()+3000) throw Error("limited");
    nextRead=slot+400;
    await wait(Math.max(0,slot-Date.now()),undefined,{signal});
    if (blockedUntil>Date.now()) throw Error("limited");
  }
  const response=await fetch(url,{redirect:"error",signal,
    headers:publicFile ? {} : {"User-Agent":process.env.SEC_USER_AGENT}});
  if (!publicFile && [403,429].includes(response.status)) {
    blockedUntil=Date.now()+60000;
    throw Error("limited");
  }
  if (!response.ok || !response.body) throw Error("upstream");
  let length=0;
  const chunks=[];
  for await (const chunk of response.body) {
    length+=chunk.length;
    if (length>18*1024*1024) throw Error("size");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8");
}

const cache=new Map();
async function cached(key,load) {
  const hit=cache.get(key);
  if (hit?.until>Date.now()) return hit.value;
  const value=await load();
  if (cache.size>=50) cache.delete(cache.keys().next().value);
  cache.set(key,{value,until:Date.now()+3600000});
  return value;
}

// Only registry identities and server-constructed SEC URLs cross the network boundary.
export async function discover(ticker,topic,signal) {
  const now=Date.now();
  const index=await cached("directory",async()=>issuerIndex(JSON.parse(await read(directoryURL,signal)),now));
  const issuer=index.tickers.get(ticker);
  if (!issuer) throw Error("unlisted");
  const doc=await cached("filing:"+issuer.cik+":"+ticker,async()=>{
    const id=String(issuer.cik).padStart(10,"0");
    const filing=latestAnnual(JSON.parse(await read(`https://data.sec.gov/submissions/CIK${id}.json`,signal)),issuer,now);
    if (!filing) throw Error("missing");
    const html=await read(filing.url,signal);
    const text=businessText(html);
    if (text.length<500) throw Error("incomplete");
    return {issuer,filing:{...filing,sha256:createHash("sha256").update(html).digest("hex")},
      retrieved:new Date(now).toISOString(),directory:index.asOf,text,named:competition(text,index,issuer.cik)};
  });
  if (!topic) return doc;
  if (!doc.text.toLowerCase().includes(topic)) throw Error("unsupported");
  return cached("topic:"+issuer.cik+":"+ticker+":"+doc.filing.accession+":"+topic,async()=>{
    const params=new URLSearchParams({q:`"${topic}"`,forms:"10-K,20-F,40-F",dateRange:"custom",
      startdt:new Date(now-450*day).toISOString().slice(0,10),enddt:new Date(now).toISOString().slice(0,10)});
    const response=await read("https://efts.sec.gov/LATEST/search-index?"+params,signal);
    return {ticker,topic,hits:searchHits(JSON.parse(response),index,issuer)};
  });
}
