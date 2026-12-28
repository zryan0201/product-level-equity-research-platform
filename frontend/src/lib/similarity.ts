import {filingTags,filingLabels,filingTopic} from "./filingSignals.ts";
import type { Finding, Investigation } from "./researchAgent.ts";

export const labels={
  use:"Primary use", features:"Technical features", context:"Deployment & use cases",rate:"Advertised rate class",
};
export type Dimension=keyof typeof labels;
export type Weights=Record<Dimension,number>;
export type Choices={weights:Weights;shortlist:string[]};
export interface Breakdown {
  dimension:Dimension;
  left:string[];
  right:string[];
  fraction:number|null;
  sourceIndexes:number[];
}
export interface Similarity {
  percent:number|null;
  coverage:number;
  rows:Breakdown[];
}
export const presets={
  Balanced:{use:40,features:35,context:25,rate:30},
  Technical:{use:20,features:50,context:15,rate:50},
  Deployment:{use:25,features:15,context:60,rate:15},
};
export const dimensions=(topic:string)=>(Object.keys(labels) as Dimension[]).filter(
  k=>k!=="rate" || topic==="Coherent optical transport");

// Exact phrases, not embeddings. A missing mention is never an assertion that
// the product lacks the feature. Compare only the two documented sets.
const features:[string,RegExp][]=[
  ["XDR",/\bxdr\b/i],["EDR",/\bedr\b|endpoint detection and response/i],
  ["Threat detection",/threat detection|detect(?:s|ing)? threats/i],
  ["Investigation",/investigat(?:e|es|ion|ions)/i],["Automated response",/automat\w* (?:incident )?response/i],
  ["Data integration",/consolidat\w*|unif(?:ies|y)\b/i],["Security analytics",/security analytics|analyzes? threat/i],
  ["Replication",/replicat(?:e|ion)|redundan/i],
  ["Durability",/durab(?:le|ility)/i],["Access controls",/access control|permissions/i],
  ["S3 compatibility",/s3.compatible|S3 API/i],["Encryption",/encrypt/i],
  ["Model training",/\btraining\b/i],["GPU",/\bgpus?\b/i],["TPU",/\btpus?\b/i],
  ["DSP",/\bdsp|digital signal processor/i],["Pluggable",/pluggable/i],
  ["Automation",/automat(?:ed|ion|e)/i],["Inventory",/inventory management/i],
  ["Multi-vendor",/multi[ -]?vendor|across domains and vendors/i],["Routing",/rout(?:e optimization|ing)/i],
];
// A generic call to "scale AI" is not evidence of a storage capability.
// Keep domain-specific claims separate so generic keywords do not determine
// the entire feature score for a different industry.
const byTopic:Record<string,[string,RegExp][]>={
  "Object storage":[
    ["Scale",/\b(?:scalability|scalable|auto.?scaling|elastic scaling|horizontal scaling)\b/i],
    ["Availability",/\b(?:data|high|service) availability\b/i],
    ["Security",/\bsecurity\b/i],
    ["Versioning",/\b(?:object )?versioning\b/i],
    ["Retention",/\bretention\b|\bobject lock\b/i],
    ["Lifecycle policies",/\blifecycle (?:policies|rules|management)\b/i],
    ["Tiering",/\btiering\b|\bstorage (?:classes|tiers)\b/i],
  ],
  "AI accelerators":[
    ["Confidential computing",/\bconfidential (?:computing|AI)\b/i],
    ["Federated learning",/\bfederated learning\b/i],
    ["Mixture of experts",/\bmixture.of.experts\b|\bMoE\b/i],
    ["Reasoning",/\breasoning\b/i],
    ["Open software",/\bopen(?:.source)? software\b/i],
    ["Fine-tuning",/\bfine[ -]?tuning\b/i],
    ["Low precision",/\b(?:FP[48]|INT[48]|low.precision)\b/i],
  ],
};
const context:[string,RegExp][]=[
  ["Cloud",/\bcloud\b/i],["Multi-cloud",/multi[ -]?cloud/i],["Hybrid",/\bhybrid\b/i],
  ["Security operations",/\bsoc\b|security operations/i],
  ["Enterprise",/enterprises?/i],["Service provider",/service providers?/i],
  ["Multi-domain",/(?:multi|cross)[ -]?domain/i],["Data center",/data[ -]?cent(?:er|re)/i],
  ["Data lakes",/data lakes?/i],["Analytics",/\banalytics\b/i],["Backup",/backups?/i],
  ["Language models",/language models?|\bllms?\b/i],["Generative AI",/generative ai/i],
  ["HPC",/\bhpc\b|high.performance computing/i],["Long haul",/long[ -]haul/i],
  ["Subsea",/subsea|submarine/i],["Metro",/\bmetro\b/i],
];
export const dimensionName=(topic:string,key:Dimension)=>topic===filingTopic && key!=="rate" ? filingLabels[key] : topic==="Coherent optical transport" && key==="features" ? "Process node (exact)" : labels[key];
function tags(quotes:string[],vocabulary:[string,RegExp][],topic:string) {
  const rules=vocabulary===features ? [...features,...(byTopic[topic]??[])] : vocabulary;
  return rules.filter(([,rx])=>quotes.some(q=>rx.test(q))).map(([label])=>label);
}
function overlap(left:string[],right:string[]) {
  if (!left.length || !right.length) return null;
  return left.filter(x=>right.includes(x)).length/new Set([...left,...right]).size;
}
function nodes(quotes:string[]) {
  return [...new Set(quotes.flatMap(q=>[...q.matchAll(/\b(\d+)\s*nm\s+(?:silicon|coherent|chip|process)/gi)].map(m=>m[1]+" nm")))];
}
function rate(quotes:string[]) {
  const values=new Set<number>();
  for (const q of quotes) for (const m of q.matchAll(/\b(\d+(?:\.\d+)?)\s*([GT])(?:b(?:it)?(?:\/s|ps)|(?=\s+coherent\b))\b/g)) {
    const value=Number(m[1])*(m[2].toUpperCase()==="T"?1000:1);
    if (value>0 && value<=100000) values.add(value);
  }
  return values.size===1 ? [...values][0] : null;
}

export function similarity(f:Finding,weights:Weights):Similarity {
  const pair=f.product??f.filingPair;
  if (!pair || f.sources.length<2 || pair.cik===pair.anchorCik) throw Error("Two issuers required");
  const {topic,anchorCik,cik}=pair;
  const quotes=(id:number)=>f.sources.filter(s=>s.issuerCik===id).map(s=>s.quote).filter(Boolean);
  const a=quotes(anchorCik), b=quotes(cik);
  const indexes=(supports:(q:string,i:number)=>boolean)=>f.sources.flatMap((s,i)=>
    (s.issuerCik===anchorCik || s.issuerCik===cik) && s.quote && supports(s.quote,i) ? [i] : []);
  const rows:Breakdown[]=dimensions(topic).map(dimension=>{
    if(dimension==="rate"){
      const x=rate(a),y=rate(b);
      return {dimension,left:x?[x+" Gb/s"]:[],right:y?[y+" Gb/s"]:[],
        fraction:x && y ? Math.min(x,y)/Math.max(x,y) : null,
        sourceIndexes:indexes(q=>rate([q])!==null)};
    }
    const terms=(q:string[])=>f.filingPair ? filingTags(dimension,q) : dimension==="use" ? (q.length?[topic]:[]) :
      topic==="Coherent optical transport" && dimension==="features" ? nodes(q) :
      tags(q,dimension==="context"?context:features,topic);
    const left=terms(a),right=terms(b);
    return {dimension,left,right,fraction:overlap(left,right),
      sourceIndexes:indexes((q,i)=>!f.filingPair && dimension==="use" ? i<2 : terms([q]).length>0)};
  });
  let total=0,included=0,points=0,count=0;
  for (const row of rows) {
    const weight=weights[row.dimension];
    if(!Number.isFinite(weight) || weight<0 || weight>100) throw Error("Invalid weight");
    total+=weight;
    if(row.fraction===null || !weight) continue;
    included+=weight;
    count++;
    points+=weight*row.fraction;
  }
  // A common channel and audience cannot substitute for a shared activity.
  const linked=!f.filingPair || (rows[0].fraction??0)>0;
  return {rows,coverage:total?Math.round(100*included/total):0,
    percent:linked && count>=2 && included>=total/2 ? Math.round(100*points/included):null};
}

export function scoreReport(report:Investigation,choices:Choices):Investigation {
  const findings=report.findings.map(f=>f.product||f.filingPair?{...f,similarity:similarity(f,choices.weights)}:f);
  findings.sort((a,b)=>(b.similarity?.percent??-1)-(a.similarity?.percent??-1) ||
    (b.similarity?.coverage??0)-(a.similarity?.coverage??0));
  return {...report,findings,criteria:{...choices,method:report.goal==="filings"?"filing-overlap-v1":"documented-overlap-v1"}};
}
