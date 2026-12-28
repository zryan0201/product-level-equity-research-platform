import {validReport, type DiscoveryTools, type Report} from "./onlineResearch.ts";
import {filingExcerpts,filingTopic} from "./filingSignals.ts";
import type {Subject,Step,Investigation} from "./researchAgent.ts";
import {scoreReport,presets} from "./similarity.ts";

export const validTicker=(t:string)=>/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(t);
export interface FilingQuery {peer:string; left:string; right:string}

export async function compareFilings(subject:Subject,query:FilingQuery,tools:DiscoveryTools,
  signal:AbortSignal,progress:(steps:Step[])=>void):Promise<Investigation> {
  const {ticker,offering}=subject;
  const {peer,left,right}=query;
  if (!validTicker(peer) || !validTicker(ticker) || peer===ticker ||
      [left,right].some(s=>s && (s.length>120 || !/[a-z0-9]{2}/i.test(s)))) throw Error("scope");
  const trace:Step[]=[];
  const deadline=AbortSignal.any([signal,AbortSignal.timeout(34000)]);
  const emit=()=>progress(trace.map(s=>({...s})));
  async function read(target:string,scope:string) {
    deadline.throwIfAborted();
    const step:Step={tool:"Annual filing",ticker:target,purpose:scope?"Limit excerpts to: "+scope:"Check business disclosures",state:"working",outcome:""};
    trace.push(step);
    emit();
    try {
      const d:Report=await tools.report(target,deadline);
      deadline.throwIfAborted();
      if(!validReport(d,target) || !tools.listed(d.issuer)) throw Error("issuer");
      const excerpts=filingExcerpts(d.text,scope);
      const {accession,form,date,sha256,url}=d.filing;
      step.state="done";
      step.outcome=`${form} · ${date} · ${excerpts.length} passages · ${tools.mode()}`;
      const sources=excerpts.map(quote=>({id:accession,url,title:target+" · "+form,quote,date,
        dateLabel:"Filed",issuerCik:d.issuer.cik,sha256,retrievedAt:d.retrieved,documentType:form,provenance:tools.mode()}));
      return {cik:d.issuer.cik,sources};
    } catch {
      signal.throwIfAborted();
      step.state="failed";
      step.outcome="Current listing or annual report could not be verified.";
    } finally {emit();}
  }
  const a=await read(ticker,left);
  const b=a?.sources.length ? await read(peer,right) : undefined;
  signal.throwIfAborted();
  const base={version:1 as const,goal:"filings" as const,ticker,subject:ticker+" vs "+peer,
    offeringId:offering?.id??null,filingQuery:query,trace,requests:trace.length,completedAt:new Date().toISOString()};
  const same=a && b && a.cik===b.cik;
  if(!a?.sources.length || !b?.sources.length || same) {
    const target=!a?.sources.length?ticker:peer;
    const summary=same?"Both symbols represent the same SEC issuer.":
      !a || (a.sources.length && !b)?"No usable annual filing for "+target+".":
      "No eligible passage for "+target+" in the requested scope.";
    return {...base,status:"partial",summary,followUps:["Check the ticker and exact wording in EDGAR. No broader scope was substituted."],
      findings:[{kind:"gap",label:"Comparison withheld",text:summary,sources:a?.sources??[]}]};
  }
  const label=(t:string,s:string)=>s?t+" · "+s:t;
  const sources=[a.sources[0],b.sources[0],...a.sources.slice(1),...b.sources.slice(1)];
  const report=scoreReport({...base,status:"review",
    summary:"Annual disclosure overlap only. Not a product match, competitive ranking or revenue estimate.",
    followUps:["Check both filing dates and confirm the products, customers and deployment requirements separately."],
    findings:[{kind:"inference",label:label(peer,right),text:"Only explicit terms in the selected business passages are compared.",
      sources,filingPair:{anchor:label(ticker,left),anchorCik:a.cik,ticker:peer,cik:b.cik,topic:filingTopic}}]},
    {weights:presets.Balanced,shortlist:[]});
  return report;
}
