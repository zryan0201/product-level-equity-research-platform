import { validMarket, type Market } from "./market.ts";
import type { DiscoveryTools, Issuer, Report } from "./onlineResearch.ts";

const base="https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed";
type Entry=Issuer & {topics:string[]; supported?:string[]; names?:string[]};
type Index={version:1; asOf:string; records:Entry[]};

async function get(url:string,signal:AbortSignal) {
  const response=await fetch(url,{signal,credentials:"omit",referrerPolicy:"no-referrer"});
  if (!response.ok) throw Error(response.status===429 ? "limited":"unavailable");
  return response.json();
}

type LocalModel = {
  availability:()=>Promise<string>;
  create:(options:{signal:AbortSignal})=>Promise<{prompt:(s:string,opts:{signal:AbortSignal})=>Promise<string>;destroy:()=>void}>;
};

// A model may select an existing topic, never invent a quote, peer or URL.
// Do not download models, ask for credentials or send the question off-device.
export async function localPlan(question:string,topics:string[],signal:AbortSignal) {
  const model=(globalThis as unknown as {LanguageModel?:LocalModel}).LanguageModel;
  if (!model || await model.availability()!=="available") return;
  const timer=AbortSignal.any([signal,AbortSignal.timeout(4500)]);
  const session=await model.create({signal:timer});
  try {
    const text=await session.prompt(
      "Select the closest filing topic to this research question. Return exactly one topic from the list or NONE. "+
      JSON.stringify({topics,question}),{signal:timer});
    return topics.find(t=>t===text.trim().toLowerCase());
  } finally { session.destroy(); }
}

export function discoveryTools(loaded?:Market):DiscoveryTools {
  let market=loaded;
  let index:Index | undefined;
  let mode="SEC online";
  let indexed=!!import.meta.env?.PROD && import.meta.env?.VITE_LIVE_DISCOVERY!=="true";
  const location=import.meta.env?.VITE_DISCOVERY_INDEX || base+"/discovery";
  async function archive(signal:AbortSignal) {
    index ??=await get(location+"/index.json",signal);
    if (!index || index.version!==1 || !Array.isArray(index.records) ||
      !(Math.abs(Date.now()-Date.parse(index.asOf))<=7*86400000)) throw Error("stale");
    mode="Scheduled index · "+index.asOf;
    return index.records;
  }
  async function online(ticker:string,signal:AbortSignal,topic?:string) {
    if (indexed) return;
    const params=new URLSearchParams({ticker});
    if (topic) params.set("topic",topic);
    try {
      const response=await fetch("/.netlify/functions/discover?"+params,{signal,credentials:"omit"});
      if (response.ok) {
        mode="SEC online";
        return await response.json();
      }
      if (response.status===429 || (await response.json()).reason==="configuration") indexed=true;
    } catch { signal.throwIfAborted(); }
  }
  const listed=(p:Issuer)=>!!market && market.listings.some(l=>l.ticker===p.ticker && l.cik===p.cik) &&
    (!Object.prototype.hasOwnProperty.call(market.core,p.ticker) || market.core[p.ticker]===p.cik);
  return {
    mode:()=>mode,
    plan:localPlan,
    listed,
    inCatalog:ticker=>!!market?.core[ticker],
    async report(ticker,signal) {
      if (!market) {
        const m:Market=await get(import.meta.env?.VITE_SEC_FEED_URL || base+"/market.json",signal);
        if (!validMarket(m)) throw Error("directory");
        market=m;
      }
      const entry=market.listings.find(l=>l.ticker===ticker);
      if (!entry || !listed(entry) || !(Math.abs(Date.now()-Date.parse(market.asOf))<=7*86400000)) throw Error("issuer");
      const live:Report | undefined=await online(ticker,signal);
      if (live) return live;
      const records=await archive(signal);
      if (!records.some(r=>r.ticker===ticker && r.cik===entry.cik)) throw Error("missing");
      const file:Report=await get(location+"/"+encodeURIComponent(ticker)+".json",signal);
      if (Date.now()-Date.parse(file.retrieved)>21*86400000) throw Error("stale");
      return file;
    },
    async search(ticker,topic,signal) {
      const live=topic && await online(ticker,signal,topic);
      if (live && live.ticker===ticker && live.topic===topic && Array.isArray(live.hits)) return live.hits;
      const records=await archive(signal);
      const focus=records.find(r=>r.ticker===ticker)?.topics ?? [];
      const affinity=(r:Entry)=>Number(r.topics.includes(topic))*3 +
        r.topics.filter(t=>focus.includes(t)).length/Math.sqrt(1+r.topics.length);
      const ranked=records.filter(r=>r.ticker!==ticker && listed(r)).sort((a,b)=>affinity(b)-affinity(a));
      // Reserve a slot for the reverse direction: a peer can name the anchor
      // even when the anchor's filing only describes the competitive landscape.
      const reverse=ranked.filter(r=>r.names?.includes(ticker));
      const matches=ranked.filter(r=>r.supported?.includes(topic));
      return [...new Set([...reverse.slice(0,1),...matches,...reverse])];
    },
  };
}
