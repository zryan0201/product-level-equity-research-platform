import {useEffect, useRef, useState} from "react";
import {Check, ChevronDown, ExternalLink, SlidersHorizontal} from "lucide-react";
import type {Finding, Investigation} from "../lib/researchAgent";
import {dimensions,dimensionName,presets,scoreReport,type Choices,type Weights} from "../lib/similarity";
import {investigateProducts,webSources} from "../lib/productResearch";
import {filingTopic} from "../lib/filingSignals";
import "./similarity.css";

export function WeightControls({topic,weights,change}:{topic:string;weights:Weights;change:(w:Weights)=>void}) {
  const keys=dimensions(topic);
  const total=keys.reduce((n,k)=>n+weights[k],0);
  return <section className="weight-controls">
    <div className="fit-bar">
      <h4><SlidersHorizontal size={15}/> What matters to you?</h4>
      <div className="fit-presets">{Object.entries(presets).map(([name,p])=>
        <button key={name} type="button" aria-pressed={keys.every(k=>weights[k]===p[k])}
          onClick={()=>change(p)}>{topic===filingTopic && name!=="Balanced" ? (name==="Technical"?"Channels":"Customers") : name}</button>)}</div>
    </div>
    <div className="fit-weights">{keys.map(key=>
      <label key={key}>{dimensionName(topic,key)}
        <b>{total?Math.round(100*weights[key]/total):0}%</b>
        <input aria-label={dimensionName(topic,key)} type="range" min="0" max="100" step="5" value={weights[key]}
          onChange={e=>change({...weights,[key]:Number(e.target.value)})}/>
      </label>)}
    </div>
    <details><summary>How the percentage works</summary>
      <p>Set a weight to zero to ignore that dimension. We normalize the remaining weights. {topic===filingTopic ? "Each score compares shared terms to all distinct terms in that dimension. A shared business activity is required. We check up to eight passages per issuer; absent terms do not establish a difference." : "Primary use matches when both sources support the same task. Feature and deployment scores count shared tags divided by all distinct tags in the cited text."}</p>
      {keys.includes("rate") && <p>Rate class compares the smaller advertised number with the larger, after unit conversion. Process node is an exact match, not a measure of chip quality. Neither is a controlled speed test. Reach, channel basis and network conditions can differ.</p>}
      <p>Missing data is excluded, not scored zero. Coverage is the share of your weights with evidence on both sides. A score needs two dimensions and at least 50% coverage. Compare coverage before ranking. Even 100% means only that the scored mentions overlap, not that two products are interchangeable.</p>
    </details>
  </section>;
}

function Passage({source:s}:{source:Finding["sources"][number]}) {
  return <div className="fit-source">
    <a className="research-source" target="_blank" rel="noreferrer" href={s.url}>{s.title} <ExternalLink size={13}/></a>
    <small>{s.provenance} · {s.dateLabel}: {s.date}</small>
    <blockquote>{s.quote}</blockquote>
  </div>;
}

export function FitCard({finding,choices,change}:{finding:Finding;choices:Choices;change:(c:Choices)=>void}) {
  const f=finding.product??finding.filingPair,score=finding.similarity;
  if (!score || !f) return null;
  const picked=choices.shortlist.includes(f.ticker);
  return <div className="fit-card">
    <div className="fit-bar">
      <div className="fit-result" aria-live="polite">
        <strong>{score.percent===null?"Not scored":score.percent+"%"}</strong>
        <span>{score.percent===null?(finding.filingPair?"No shared activity or too little evidence":"Insufficient dimensions"):finding.filingPair?"Filing overlap":"Similarity"}<small>{score.coverage}% criteria covered</small></span>
      </div>
      <button type="button" className="fit-pick" aria-pressed={picked} onClick={()=>change({...choices,
        shortlist:picked ? choices.shortlist.filter(t=>t!==f.ticker):[...choices.shortlist,f.ticker]})}>
        {picked && <Check size={13}/>}{picked?"Shortlisted":"Shortlist "+f.ticker}</button>
    </div>
    <div className="fit-matrix">
      <div className="fit-heading"><b>{f.anchor}</b><b>{finding.label}</b></div>
      {score.rows.map(r=><div key={r.dimension} className="fit-row" data-disabled={!choices.weights[r.dimension]}>
        <details>
          <summary><ChevronDown size={14}/>{dimensionName(f.topic,r.dimension)}
            <b>{!choices.weights[r.dimension]?"Off":r.fraction===null?"Missing":Math.round(r.fraction*100)+"%"}</b>
          </summary>
          {r.sourceIndexes.map(i=><Passage key={i} source={finding.sources[i]}/>)}
          {!r.sourceIndexes.length && <p>No supporting passage in the checked documents.</p>}
        </details>
        <span>{r.left.join(" · ")||"Not documented"}</span>
        <span>{r.right.join(" · ")||"Not documented"}</span>
      </div>)}
    </div>
    {score.percent!==null && (score.percent===100 || score.coverage<100) &&
      <p className="fit-warning">Overlap in cited passages only. Missing disclosures can change this score. Open a row to check both sides.</p>}
    {score.rows.some(r=>r.dimension==="rate") && <p className="fit-warning">Advertised classes only. Reach, spectrum and channel basis are not matched.</p>}
  </div>;
}

export function ProductStudio({ticker,id,select,approved,include,download}:{
  ticker:string;id:string;select:(id:string)=>void;approved:Investigation|null;
  include:(value:Investigation|null)=>void;download:()=>void;
}) {
  const options=webSources(ticker);
  const seed=options.find(s=>s.id===id);
  const active=useRef<AbortController|null>(null);
  const saved=approved?.goal==="products" && approved.subject===seed?.name ? approved:null;
  const [report,setReport]=useState<Investigation|null>(saved);
  const [weights,setWeights]=useState(saved?.criteria?.weights??presets.Balanced);
  const [status,setStatus]=useState<"idle"|"working"|"error">("idle");
  const running=status==="working";
  useEffect(()=>()=>active.current?.abort(),[]);
  if (!seed) return <p>Choose a supported product to continue.</p>;
  function change(c:Choices) {
    setWeights(c.weights);
    if (!report?.criteria) return;
    if (approved===report) include(null);
    setReport(scoreReport(report,c));
  }
  async function run() {
    if (!seed || active.current) return;
    const controller=new AbortController();
    active.current=controller;
    setStatus("working");
    try {
      const result=await investigateProducts({ticker,anchors:[],unavailable:[]},seed,controller.signal,()=>{});
      if (controller.signal.aborted) return;
      if (report===approved) include(null);
      const shortlist=report?.criteria?.shortlist.filter(t=>{
        const previous=report.findings.find(f=>f.product?.ticker===t);
        return previous && result.findings.some(f=>f.product?.ticker===t &&
          f.product.cik===previous.product?.cik && f.label===previous.label);
      })??[];
      setReport(result.criteria?scoreReport(result,{weights,shortlist}):result);
      setStatus("idle");
    } catch {
      if (!controller.signal.aborted) setStatus("error");
    } finally {if (active.current===controller) active.current=null;}
  }
  const choices=report?.criteria;
  return <section className="fit-studio">
    <div className="fit-launch">
      <label>Product to compare
        <select value={seed.id} disabled={running} onChange={e=>select(e.target.value)}>
          {options.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>
      <button className="fit-run" type="button" onClick={running?()=>{
        active.current?.abort();active.current=null;setStatus("idle");
      }:run}>{running?"Stop":report?"Refresh evidence":"Find similar products"}</button>
    </div>
    <p>Start with {seed.topic.toLowerCase()}. Check both products against vendor pages, SEC filings and available technical documents. Only the product and category go to Exa.</p>
    <fieldset disabled={running}><WeightControls topic={seed.topic} weights={weights}
      change={w=>change({weights:w,shortlist:choices?.shortlist??[]})}/></fieldset>
    {running && <p role="status">Checking product names, listed issuers and source passages…</p>}
    {status==="error" && <p role="alert">Unable to complete this search. {report?"Showing your previous result.":"Try again later."}</p>}
    {report && !running && <>
      <p role="status">{report.summary}</p>
      {choices && <div className="fit-bar"><strong>{choices.shortlist.length} shortlisted</strong>
        <button className="fit-run" onClick={report===approved?download:()=>include(report)}>
          {report===approved?"Export brief":approved?"Replace in brief":"Add to brief"}</button></div>}
      {choices && <p>Only shortlisted products enter your comparison list. All candidates stay in the evidence log.</p>}
      {report.findings.map(f=><article key={f.product?.ticker??"gap"} className="fit-panel">
        <h3>{f.label} <small>{f.product?.ticker}</small></h3>
        <p>{f.text}</p>
        {choices && <FitCard choices={choices} finding={f} change={change}/>}
        <details><summary>Evidence and dates ({new Set(f.sources.map(s=>s.url)).size} documents)</summary>
          {f.sources.map((s,i)=><Passage key={i} source={s}/>)}
        </details>
      </article>)}
      <details><summary>Research activity ({report.trace.length})</summary>
        {report.trace.map((t,i)=><p key={i}><b>{t.ticker} · {t.tool}</b> {t.outcome}</p>)}
      </details>
    </>}
  </section>;
}
