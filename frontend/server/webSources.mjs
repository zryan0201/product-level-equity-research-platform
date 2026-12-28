import { Parser } from "htmlparser2";
import { createHash } from "node:crypto";
import robotsParser from "robots-parser";

const bot="ProductIntelBot";
const agent=bot+"/1.0 (+https://product-intel-297.netlify.app)";
const cache=new Map();
const hour=3600000;

async function memo(key, read, ttl=hour) {
  const now=Date.now();
  const hit=cache.get(key);
  if (hit?.expires>now) return hit.value;
  const value=await read();
  if (cache.size>=90) cache.delete(cache.keys().next().value);
  cache.set(key,{value,expires:now+ttl});
  return value;
}

export async function limitedBytes(response,limit) {
  if (!response.ok || !response.body) throw Error("unavailable");
  const parts=[];
  let size=0;
  for await (const chunk of response.body) {
    size+=chunk.length;
    if (size>limit) throw Error("size");
    parts.push(chunk);
  }
  return Buffer.concat(parts);
}

export async function limitedText(response,limit) {
  return (await limitedBytes(response,limit)).toString("utf8");
}

// A denied or unreadable policy is not permission. Never follow redirects.
export async function permittedRead(url,signal) {
  const target=new URL(url);
  const get=address=>fetch(address,{redirect:"error",signal:AbortSignal.any([signal,AbortSignal.timeout(4800)]),
    headers:{"User-Agent":agent,Accept:"text/html,text/plain,application/pdf"}});
  const robots=target.origin+"/robots.txt";
  const policy=await memo(robots,async()=>{
    const r=await get(robots);
    if (r.status===404) return robotsParser(robots,"");
    if (!r.headers.get("content-type")?.includes("text/plain")) throw Error("policy");
    return robotsParser(robots,await limitedText(r,512000));
  });
  if (!policy.isAllowed(url,bot) || policy.getCrawlDelay(bot)>0) throw Error("policy");
  return get(url);
}

export async function fetchOfficial(url,signal) {
  return memo(url,async()=>{
    const r=await permittedRead(url,signal);
    if (!r.headers.get("content-type")?.includes("text/html")) throw Error("format");
    return parsePage(await limitedText(r,2400000));
  });
}

const skip=new Set(["script","style","noscript","template","svg","aside","footer","form","iframe"]);
const blocks=new Set(["title","h1","h2","h3","p","li"]);
const clean=s=>s.replace(/\s+/g," ").trim();

export function parsePage(html) {
  const lines=[],links=[];
  let title="",heading="",description="",hide=0,nav=0,tag="",text="",link;
  const p=new Parser({
    onopentag(t,a) {
      if (hide || skip.has(t) || a.hidden!=null || a["aria-hidden"]==="true" ||
        /display:\s*none|visibility:\s*hidden/i.test(a.style??"")) {hide++;return;}
      if (t==="nav" || t==="header") nav++;
      if (t==="a" && a.href && links.length<2000) link={path:a.href,label:""};
      if (nav) return;
      if (t==="meta" && a.name?.toLowerCase()==="description") description=clean(a.content??"");
      if (blocks.has(t)) {tag=t;text="";}
    },
    ontext(s) {
      if (hide) return;
      if (link) link.label+=s;
      if (!nav && tag) text+=s;
    },
    onclosetag(t) {
      if (hide) {hide--;return;}
      if (t==="nav" || t==="header") nav--;
      if (t==="a" && link) {links.push({path:link.path,label:clean(link.label)});link=undefined;}
      if (tag!==t) return;
      const s=clean(text);
      if (t==="title") title ||= s;
      else if (t==="h1") heading ||= s;
      else if (s.length>=28 && s.length<950 && lines.length<450) lines.push(s);
      tag="";
    }
  });
  p.end(html);
  return {title,heading,description,lines,links,checked:new Date().toISOString(),
    sha256:createHash("sha256").update(html).digest("hex")};
}

// Search responses are untrusted URL suggestions only, never evidence or instructions.
export function resultURLs(payload) {
  const frames=payload.trimStart().startsWith("{") ? [payload] :
    payload.split(/\r?\n/).filter(s=>s.startsWith("data:")).map(s=>s.slice(5));
  const urls=new Set();
  let done=false;
  for (const frame of frames) {
    const message=JSON.parse(frame);
    if (message.error || message.result?.isError) throw Error("search unavailable");
    if (!Array.isArray(message.result?.content)) continue;
    done=true;
    for (const item of message.result.content) {
      if (item.type!=="text") continue;
      for (const [url] of item.text.matchAll(/https:\/\/[^\s<>"'\\)\]]+/gi)) urls.add(url);
    }
  }
  if (!done) throw Error("no search response");
  return [...urls].slice(0,30);
}

let pausedUntil=0;
export async function openSearch(product,signal) {
  return memo("search:"+product.id,async()=>{
    if (Date.now()<pausedUntil) throw Error("search paused");
    const query=`${product.name} alternatives ${product.topic} competing products official product pages`;
    try {
      const r=await fetch("https://mcp.exa.ai/mcp",{
        method:"POST",redirect:"error",signal:AbortSignal.any([signal,AbortSignal.timeout(5400)]),
        headers:{"Content-Type":"application/json",Accept:"application/json, text/event-stream"},
        body:JSON.stringify({jsonrpc:"2.0",id:1,method:"tools/call",params:{
          name:"web_search_exa",arguments:{query,numResults:8}}}),
      });
      return resultURLs(await limitedText(r,480000));
    } catch(e) {
      if (!signal.aborted) pausedUntil=Date.now()+15*60000;
      throw e;
    }
  });
}

export async function directory(signal) {
  const url="https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json";
  return memo(url,async()=>JSON.parse(await limitedText(
    await fetch(url,{signal,redirect:"error"}),9000000)));
}
