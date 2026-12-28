import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { ArrowRight, ArrowUpRight, Check, CircleHelp, Download, ExternalLink, FileText, GitCompareArrows,
  History, Layers3, RefreshCw, Search, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { CompanyProfile, OfferingProfile, ProductRevenueResponse } from "../api/types";
import type { CompanyInformationResponse } from "../api/company-information";
import { buildAnchors, buildOfferings, humanize, money, observedValue,
  observationSource, researchBrief, safeSourceUrl,
  type ResearchOffering, type ResearchSource, type RevenueAnchor } from "../lib/research";
import "./research.css";
import ComparisonLibrary from "../components/ComparisonLibrary";
import RevenueScenarios from "../components/RevenueScenarios";
import { RecentFilings } from "../components/MarketFeed";
import { QuarterlyFilingCard, useQuarterlyFiling } from "../components/QuarterlyFilingCard";
import LocalEvidenceAssistant from "../components/LocalEvidenceAssistant";
import { ProductStudio } from "../components/ProductStudio";
import { webSources } from "../lib/productResearch";
import ResearchAgent from "../components/ResearchAgent";
import type { Investigation } from "../lib/researchAgent";

interface Bundle {
  company: CompanyProfile; profile: OfferingProfile | null; info: CompanyInformationResponse | null;
  revenue: ProductRevenueResponse | null; unavailable: string[];
}
const views = [
  {id:"compare",label:"Product comparison",Icon:GitCompareArrows},
  {id:"revenue",label:"Revenue boundaries",Icon:Layers3},
  {id:"evidence",label:"Evidence & gaps",Icon:FileText},
  {id:"scenario",label:"Your scenario",Icon:SlidersHorizontal},
] as const;

function download(value: unknown, filename: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
  const a = document.createElement("a"); a.href=url; a.download=filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
}
function SourceLink({ source }: { source: ResearchSource }) {
  const href = safeSourceUrl(source.url);
  return href ? <a className="research-source" href={href} target="_blank" rel="noreferrer">{source.title}<ExternalLink size={13}/></a> : <span className="research-muted">Source link unavailable</span>;
}
function SourceRecord({ source }: { source: ResearchSource }) {
  return <details className="research-source-record"><summary><FileText size={16}/><span>{source.title}</span><small>{source.dateLabel}: {source.date ?? "Not recorded"}</small></summary>
    {source.quote ? <blockquote>{source.quote}</blockquote> : <p className="research-muted">No excerpt is stored for this reference.</p>}
    <SourceLink source={source}/>{source.sha256 && <p className="research-hash">SHA-256 {source.sha256}</p>}
  </details>;
}

export default function ResearchPage() {
  const { ticker = "PLTR" } = useParams();
  const t = ticker.toUpperCase();
  const [bundle,setBundle] = useState<Bundle | null>(null);
  const [error,setError] = useState("");
  const [attempt,setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setBundle(null); setError("");
    Promise.allSettled([api.company(t,controller.signal),api.offerings(t,controller.signal),api.companyInformation(t,controller.signal),api.productRevenue(t,controller.signal)])
      .then(([company,profile,info,revenue]) => {
        if (controller.signal.aborted) return;
        if (company.status === "rejected") {
          setError(company.reason instanceof ApiError && company.reason.status === 404 ? "This ticker is not in the current company universe." : "Company data is temporarily unavailable."); return;
        }
        if (company.value.company.ticker!==t) {
          setError("The returned issuer does not match your selection. No research was opened.");
          return;
        }
        const catalog=profile.status==="fulfilled" && profile.value.ticker===t ? profile.value : null;
        const evidence=info.status==="fulfilled" && info.value.ticker===t ? info.value : null;
        const references=revenue.status==="fulfilled" && revenue.value.ticker===t ? revenue.value : null;
        setBundle({company:company.value,profile:catalog,info:evidence,revenue:references,
          unavailable:[!catalog ? "reviewed offering profiles" : "",
            !evidence || evidence.status==="unavailable" ? "company evidence" : "",
            !references ? "named revenue references" : ""].filter(Boolean)});
      });
    return () => controller.abort();
  },[t,attempt]);
  return <div className="research-page">
    <div className="research-shell">
      {error ? <div className="research-empty" role="alert"><h1>{t}</h1><p>{error}</p><button className="research-command" onClick={() => setAttempt(v=>v+1)}><RefreshCw size={16}/> Retry</button></div> :
        bundle?.company.company.ticker !== t ? <div className="research-empty" role="status">Loading {t} research evidence...</div> : <Workspace key={`${t}:${attempt}`} ticker={t} bundle={bundle} retry={() => setAttempt(v=>v+1)}/>}
    </div>
  </div>;
}

function Workspace({ ticker, bundle, retry }: { ticker:string; bundle:Bundle; retry:()=>void }) {
  const [params,setParams] = useSearchParams();
  const quarter = useQuarterlyFiling(ticker);
  const {hash} = useLocation();
  useEffect(()=>{
    if (hash!=="#comparison") return;
    const frame = requestAnimationFrame(()=>document.getElementById("research-tab-compare")?.scrollIntoView({block:"start"}));
    return ()=>cancelAnimationFrame(frame);
  },[hash,ticker]);
  const offerings = useMemo(()=>buildOfferings(bundle.profile,bundle.info),[bundle]);
  const selected = params.get("offering");
  const webOptions=webSources(ticker);
  const custom=!selected && webOptions.length>0 && params.get("comparison")==="similarity";
  const webId=params.get("product")??webOptions[0]?.id;
  const companyScope = !selected && (custom || params.get("scope")==="company" || params.get("agent")==="products");
  const offering = companyScope ? undefined : selected ? offerings.find(o=>o.id===selected) : offerings[0];
  const [approved,setApproved] = useState<Investigation | null>(null);
  const subjectId = offering?.id ?? null;
  const sameProduct = !custom || (approved?.goal==="products" && approved.subject===webOptions.find(p=>p.id===webId)?.name);
  const included = sameProduct && approved?.offeringId === subjectId && approved.ticker === ticker ? approved : null;
  useEffect(()=>setApproved(null),[subjectId]);
  const tab = views.some(v=>v.id===params.get("view")) ? params.get("view")! :
    !offering ? "revenue" : offering.peers.length ? "compare" : offering.references.length ? "revenue" : "evidence";
  const [filter,setFilter] = useState("");
  useEffect(() => setFilter(""), [selected]);
  const visible = offerings.filter(o=>o.name.toLowerCase().includes(filter.toLowerCase()));
  const anchors = useMemo(()=>buildAnchors(offering,bundle.profile,bundle.info,bundle.revenue),[offering,bundle]);
  const named = anchors.filter(a=>a.relation === "named_reference");
  const reviewed = bundle.profile?.status === "available";
  const snapshot = reviewed ? bundle.profile!.reviewed_at : bundle.info?.as_of;
  function choose(key:string, value:string) {
    const next = new URLSearchParams(params);
    next.set(key, value);
    next.delete("agent");
    if (key === "offering") {
      next.delete("scope");
      if (custom) next.delete("comparison");
      next.delete("product");
      if (tab === "compare" && params.get("comparison") === "library") next.set("view", "compare");
      next.delete("peer");
    }
    setParams(next, {replace:key !== "offering"});
  }
  const peers = offering?.peers ?? [];
  const inferred = peers.filter(p=>p.status==="inferred").length;
  const libraryView = params.get("comparison")==="library" || !offering ||
    (hash==="#comparison" && peers.length===0);
  const peer = params.has("peer") ? peers.find(p=>p.id === params.get("peer")) : peers[0];
  const captions = {
    compare: custom ? "Your criteria" : inferred ? `${inferred} analyst inference${inferred > 1 ? "s" : ""}` :
      peers.length ? "Candidate links" : "No supported pair",
    revenue: named.length ? "Scoped references" : "No linked disclosure",
    evidence: offering ? (reviewed ? "Reviewed profile" : "Machine match") : "Needs evidence",
    scenario: "Test assumptions",
  };
  const update = quarter.status === "ready" ? quarter.update : undefined;
  function openView(view:string,id:string) {
    if (id === "filing") {
      const filing = document.querySelector<HTMLElement>(".research-shell .quarter-filing");
      filing?.scrollIntoView({block:"center"});
      filing?.querySelector("a")?.focus({preventScroll:true});
      return;
    }
    const next = new URLSearchParams(params);
    next.set("view", view);
    if (view === "compare" && offering) {
      next.set("comparison", "offering");
      next.set("peer", id);
    }
    setParams(next, { replace: true });
    const target = document.getElementById(`research-tab-${view}`);
    target?.focus({preventScroll:true});
    target?.scrollIntoView({block:"start"});
  }
  function exportBrief() {
    download({...researchBrief(ticker,offering,anchors,null),
      selection:{view:tab, comparison:custom ? webId : tab==="compare" && !libraryView ? peer?.id ?? null : null},
      ...(included ? { agent_review: included } : {}),
      ...(included?.criteria ? { selected_comparables: included.findings.flatMap(f=>
        f.product && included.criteria!.shortlist.includes(f.product.ticker)
          ? [{anchor:included.subject,product:f.label,ticker:f.product.ticker,cik:f.product.cik,
              similarity_percent:f.similarity?.percent??null,coverage_percent:f.similarity?.coverage}]
          : []) } : {}),
      ...(update ? { quarterly_company_update: update } : {})},`${ticker}-research-brief.json`);
  }
  return <>
    <header className="research-heading" data-research-ticker={ticker}>
      <div><p className="research-eyebrow">{ticker} · {bundle.company.company.subsector_label}</p>
        <h1>{bundle.company.company.name}</h1></div>
      <div className="research-actions"><Link className="research-command" to={`/company/${ticker}`}>Company overview<ArrowUpRight size={16}/></Link>
        <button className="research-command" onClick={exportBrief}><Download size={16}/> Export brief</button></div>
    </header>
    {selected && !offering && <div className="research-warning" role="alert">
      This offering is not available in this snapshot. No other product has been substituted.
      <Link className="research-source" to={`/research/${ticker}`}> Reset selection</Link>
    </div>}
    <QuarterlyFilingCard state={quarter}/>
    <RecentFilings ticker={ticker}/>
    {bundle.unavailable.length > 0 && <div className="research-warning" role="status">Temporarily unavailable: {bundle.unavailable.join(", ")}. This is not evidence of zero revenue or no products. <button className="research-icon" aria-label="Retry research sources" title="Retry sources" onClick={retry}><RefreshCw size={16}/></button></div>}
    <div className="research-snapshot"><ShieldCheck size={15}/><span>{reviewed ? "Selected editorial profile" : "Machine-checked partial catalog"} · Snapshot {snapshot ?? "not recorded"}</span><span>Not a live market feed</span></div>
    <div className="research-layout">
      {offerings.length>0 && <label className="mobile-offerings">Product
        <select aria-label="Research offering" value={offering?.id ?? ""} onChange={e=>choose("offering",e.target.value)}>
          {!offering && <option value="" disabled>Select a product</option>}
          {offerings.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>}
      <aside className="research-sidebar"><div className="research-sidebar-inner"><h2>Offerings <span>{offerings.length}</span></h2>
        {offerings.length>1 && <label className="research-filter"><Search size={16}/><input aria-label="Filter research offerings" placeholder="Find an offering" value={filter} onChange={e=>setFilter(e.target.value)}/></label>}
        <nav aria-label="Research offerings">{visible.map(o=><button key={o.id} aria-pressed={o.id===offering?.id} onClick={()=>choose("offering",o.id)}><span>{o.name}</span><small>{humanize(o.kind)}</small></button>)}</nav>
        {!visible.length && <p className="research-muted">{offerings.length ? "No matching offerings." : "No offering passed this evidence layer. The catalog is incomplete."}</p>}
        <Link className="research-source" to="/company-information">Coverage & missing evidence<ArrowUpRight size={14}/></Link>
      </div></aside>
      <div className="research-content">
        <div className="research-offering-head"><p className="research-eyebrow">{offering ? humanize(offering.kind) : "COMPANY CONTEXT"}</p>
          <div className="agent-title-row">
            <h2>{companyScope ? "Company research" : offering?.name ?? "Offering evidence not established"}</h2>
            {(!selected || offering) && <ResearchAgent key={subjectId ?? "company"}
              subject={{ticker,offering,anchors,update,unavailable:bundle.unavailable,
                catalog:offering ? undefined : offerings}}
              included={included} onInclude={setApproved} onExport={exportBrief} onCompare={id=>openView("compare",id)}/>}
          </div>
          <p className="research-description">{companyScope && offerings.length
            ? "Viewing issuer disclosures. Select a product to investigate its revenue links and peers."
            : offering?.description ?? "Existing financial evidence is retained below. No product identity or revenue allocation has been inferred."}</p>
          {offering?.sources[0] && <SourceLink source={offering.sources[0]}/>}
        </div>
        <LocalEvidenceAssistant key={offering?.id ?? "none"} ticker={ticker} offering={offering} anchors={anchors} update={update} onView={openView}/>
        <div className="research-tabs" role="tablist" aria-label="Research views">{views.map(({id,label,Icon})=><button key={id} role="tab" aria-label={label} aria-selected={tab===id} aria-controls="research-panel" id={`research-tab-${id}`} onClick={()=>choose("view",id)}><Icon size={17}/><span>{label}<small>{captions[id]}</small></span></button>)}</div>
        <div id="research-panel" role="tabpanel" aria-labelledby={`research-tab-${tab}`}>
          {tab==="compare" && <><div className="research-controls comparison-view-controls">
            <div className="library-switch" aria-label="Comparison views">
              {webOptions.length>0 && !custom && <Link className="research-source"
                to={`/research/${ticker}?scope=company&view=compare&comparison=similarity&product=${webOptions.find(o=>o.name===offering?.name)?.id??webOptions[0].id}#comparison`}>
                <SlidersHorizontal size={14}/> Define similarity</Link>}
              {custom && <button onClick={()=>choose("comparison","library")}>Complete comparable library<ArrowUpRight size={14}/></button>}
              {libraryView && offering && <button onClick={()=>choose("comparison","offering")}>← Selected offering analysis</button>}
              {!libraryView && <button onClick={()=>choose("comparison","library")}>Complete comparable library<ArrowUpRight size={14}/></button>}
            </div></div>
            {custom ? <ProductStudio key={webId} id={webId} ticker={ticker}
              select={id=>{if(included?.goal==="products")setApproved(null);choose("product",id);}}
              approved={included} include={setApproved} download={exportBrief}/> :
              libraryView ? <ComparisonLibrary ticker={ticker} offering={offering}/> :
              !peer && params.has("peer") ? <div className="research-warning" role="alert">
                This comparison is not in the current profile. <button onClick={()=>choose("offering",offering!.id)}>Reset comparison</button>
              </div> :
              <Comparison key={offering?.id} offering={offering} selected={peer?.id} onSelect={id=>choose("peer",id)}/>}</>}
          {tab==="revenue" && <RevenueBoundaries key={offering?.id ?? "none"} anchors={anchors} offering={offering}/>}
          {tab==="scenario" && <RevenueScenarios key={offering?.id ?? "none"} ticker={ticker} offering={offering} anchors={anchors}/>}
          {tab==="evidence" && <Evidence offering={offering} anchors={anchors} bundle={bundle}/>}
        </div>
      </div>
    </div>
  </>;
}

function Comparison({ offering, selected, onSelect }: {
  offering?:ResearchOffering; selected?:string; onSelect:(id:string)=>void;
}) {
  const peer = offering?.peers.find(p=>p.id===selected);
  return <div className="research-band">
    <h3 className="mb-3 font-semibold">Offering-to-offering comparison</h3>
    {peer ? <>
      {offering!.peers.length > 1 && <label className="research-select-label">Comparison <select aria-label="Comparison offering" value={selected} onChange={e=>onSelect(e.target.value)}>{offering!.peers.map(p=><option key={p.id} value={p.id}>{p.company} · {p.name}{p.status === "ecosystem" ? " (ecosystem)" : ""}</option>)}</select></label>}
      <div className="research-comparison-head"><div><small>Selected function / component</small><h4>{peer.anchor}</h4><p>{offering!.name}</p></div><GitCompareArrows size={22}/><div><small>{peer.company}</small><h4>{peer.name}</h4>{peer.ticker ? <Link className="research-source" to={`/research/${encodeURIComponent(peer.ticker)}`}>Research {peer.ticker}<ArrowUpRight size={14}/></Link> : <p className="research-muted">No public ticker assigned in this profile</p>}</div></div>
      <div className={`research-verdict ${peer.status}`}><CircleHelp size={18}/><div><strong>{peer.status === "inferred" ? "Partial functional overlap" : peer.status === "ecosystem" ? "Ecosystem relationship, not a competitor claim" : "Identity-backed candidate only"}</strong><p>{peer.basis}</p></div></div>
      <dl className="research-comparison-details"><dt>Shared function</dt><dd>{peer.overlap}</dd><dt>Important differences</dt><dd>{peer.difference}</dd><dt>Can one replace the other?</dt><dd>{peer.substitution}. Customer-level switching evidence has not been established.</dd><dt>Comparable revenue</dt><dd>Not established at this paired function and period. Parent or product-family revenue is not automatically comparable.</dd></dl>
      <p className="research-warning">No validated substitution score. Functional similarity does not establish market-share transfer or a revenue impact.</p>
      <h4 className="research-small-heading">Evidence for the relationship</h4>{peer.sources.map(s=><SourceRecord key={s.id} source={s}/>)}
    </> : <div className="research-empty"><CircleHelp size={24}/><h4>No supported comparison in this profile</h4><p>Missing competitors are unknown, not evidence of no competition. Company-level peer lists are not promoted into product substitutes.</p></div>}
    {offering && <details className="research-profile"><summary>Customer, use case and delivery context</summary><dl className="research-definitions"><dt>Users</dt><dd>{offering.audience}</dd><dt>Use cases</dt><dd>{offering.useCases.join("; ") || "Not independently established"}</dd><dt>Deployment</dt><dd>{offering.deployment}</dd><dt>Pricing</dt><dd>{offering.pricing}</dd></dl>
      {offering.sources.map(s=><SourceRecord key={s.id} source={s}/>)}
      {offering.components.length>0 && <details><summary>Components and capabilities ({offering.components.length})</summary>{offering.components.map(c=><div className="research-component" key={c.name}><strong>{c.name}</strong><p>{c.description}</p>{c.source && <SourceLink source={c.source}/>}</div>)}</details>}
    </details>}
  </div>;
}

function RevenueBoundaries({ anchors, offering }: { anchors:RevenueAnchor[]; offering?:ResearchOffering }) {
  const [basis,setBasis] = useState(anchors.some(a=>a.relation==="named_reference") ? "named_reference" : "reporting_context");
  const [dimension,setDimension]=useState("all");
  const rows=anchors.filter(a=>a.relation===basis);
  const dimensions=[...new Set(rows.map(a=>a.granularity))].sort();
  const selectedDimension=dimensions.includes(dimension) ? dimension : "all";
  const dimensionRows=rows.filter(a=>selectedDimension==="all" || a.granularity===selectedDimension);
  const periods=[...new Set(dimensionRows.map(a=>`${a.observation.period_end}|${a.observation.period_type}`))].sort().reverse();
  const [selectedPeriod,setPeriod]=useState("");
  const period=periods.includes(selectedPeriod) ? selectedPeriod : periods[0];
  const shown=dimensionRows.filter(a=>`${a.observation.period_end}|${a.observation.period_type}`===period);
  return <div className="research-band"><h3>What the numbers actually cover</h3>
    <div className="research-financial-states"><div><span>Named-scope disclosures</span><strong>{anchors.some(a=>a.relation==="named_reference") ? "Available at stated scope" : "No linked disclosure"}</strong></div><div><span>Product allocation</span><strong>Not performed</strong></div><div><span>Model product forecast</span><strong>Not released</strong></div></div>
    <div className="research-controls"><div className="research-segmented" aria-label="Revenue evidence basis">{[["named_reference","Named references"],["reporting_context","Broader context"]].map(([key,name])=><button key={key} aria-pressed={basis===key} onClick={()=>{setBasis(key);setPeriod("");setDimension("all");}}>{name}</button>)}</div>
      {periods.length>0 && <label className="research-select-label">Period<select aria-label="Research revenue period" value={period} onChange={e=>setPeriod(e.target.value)}>{periods.map(p=><option key={p} value={p}>{p.replace("|"," · ")}</option>)}</select></label>}</div>
    {dimensions.length>1 && <label className="research-select-label">Reporting dimension<select aria-label="Revenue reporting dimension" value={selectedDimension} onChange={e=>{setDimension(e.target.value);setPeriod("");}}><option value="all">All disclosed dimensions (not additive)</option>{dimensions.map(d=><option key={d} value={d}>{humanize(d)}</option>)}</select></label>}
    <p className="research-warning">{basis==="named_reference" ? "A linked disclosure keeps its original product-family, geography and customer boundaries. It is not revenue for every component." : `These amounts are reporting context, not an allocation to ${offering?.name ?? "a product"}. Dimensions and scopes may overlap; they are not additive.`}</p>
    {!shown.length ? <div className="research-empty"><h4>No {basis==="named_reference" ? "named-scope" : "broader-scope"} disclosure available here</h4><p>Missing evidence is not zero revenue.</p></div> : shown.map(a=><div className="research-revenue-row" key={a.id}><div className="research-section-heading"><div><h4>{a.name}</h4><small>{humanize(a.granularity)}</small></div><strong className="research-amount" title={`${a.observation.currency} ${a.observation.revenue_amount ?? a.observation.lower_bound}`}>{observedValue(a.observation)}</strong></div>
      <p className="research-muted">{a.observation.period_start} to {a.observation.period_end} · {humanize(a.observation.value_qualifier)}</p>
      <dl className="research-definitions"><dt>Geography</dt><dd>{humanize(a.observation.geography)}</dd><dt>Customer coverage</dt><dd>{humanize(a.observation.customer_scope)}</dd><dt>Sales boundary</dt><dd>{humanize(a.observation.sales_scope)}</dd></dl>
      <p className="research-warning">{a.note || "Retain the disclosed scope. Do not assign this amount to individual models or capabilities."}</p><SourceRecord source={observationSource(a.observation,a.name)}/></div>)}
  </div>;
}

function Evidence({ offering, anchors, bundle }: { offering?:ResearchOffering; anchors:RevenueAnchor[]; bundle:Bundle }) {
  const [sourceLimit,setSourceLimit]=useState(20);
  const sources=[...new Map([...(offering?.sources ?? []),...(offering?.peers.flatMap(p=>p.sources) ?? []),
    ...anchors.map(a=>observationSource(a.observation,a.name))].map(s=>[`${s.url}|${s.quote}`,s])).values()];
  const checks=[{name:"Offering identity",state:offering ? (offering.evidenceLevel==="reviewed" ? "Selected source-backed profile" : "Machine-checked source identity") : "Needs evidence",ok:!!offering},
    {name:"Functional relationship",state:offering?.peers.some(p=>p.status==="inferred") ? "Analyst inference; substitution unvalidated" : "Needs evidence",ok:false},
    {name:"Named revenue",state:anchors.some(a=>a.relation==="named_reference") ? "References retain original scope and precision" : "Not separately verified",ok:anchors.some(a=>a.relation==="named_reference")},
    {name:"Financial-impact model",state:"Not fitted or validated; sensitivity is hypothetical",ok:false}];
  return <div className="research-band"><h3>Evidence readiness</h3><div className="research-readiness">{checks.map(c=><div key={c.name}>{c.ok ? <Check size={17}/> : <CircleHelp size={17}/>}<span>{c.name}</span><strong>{c.state}</strong></div>)}</div>
    <h4 className="research-small-heading">What would strengthen this chain</h4><ul className="research-gap-list">{(offering?.gaps ?? ["A verified named offering and official description are needed."]).map(g=><li key={g}>{g}</li>)}</ul>
    <h4 className="research-small-heading"><History size={17}/> Recorded changes</h4>
    {offering?.changes.length ? offering.changes.map((c,i)=><div className="research-change" key={i}><small>{c.date ?? "Effective date not established"}</small><p>{c.description}</p>{c.source && <SourceLink source={c.source}/>}</div>) : <p className="research-muted">No change record in this snapshot. This does not establish that the offering is unchanged.</p>}
    <p className="research-muted">Latest cached filing: {bundle.info?.latest_cached_filing_date ?? "Not recorded"}. Sources have not been refreshed live by this view.</p>
    <h4 className="research-small-heading">Source register · {sources.length} references</h4>{sources.slice(0,sourceLimit).map((s,i)=><SourceRecord key={`${s.id}:${i}`} source={s}/>)}
    {sources.length>sourceLimit && <button className="research-command" onClick={()=>setSourceLimit(n=>n+20)}>More sources<ArrowRight size={16}/></button>}
    <details className="research-profile"><summary>Catalog limitations</summary><ul className="research-gap-list">{(bundle.profile?.status==="available" ? bundle.profile.limitations : bundle.info?.gaps ?? []).map(g=><li key={g}>{g}</li>)}</ul></details>
  </div>;
}
