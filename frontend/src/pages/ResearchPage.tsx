import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowRight, ArrowUpRight, Check, CircleHelp, Download, ExternalLink, FileText, GitCompareArrows,
  History, Layers3, RefreshCw, Search, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { CompanyProfile, OfferingProfile, ProductRevenueResponse } from "../api/types";
import type { CompanyInformationResponse, InformationCoverageRow } from "../api/company-information";
import { buildAnchors, buildOfferings, humanize, money, observedValue,
  observationSource, researchBrief, safeSourceUrl, matchResearchCompanies,
  type ResearchOffering, type ResearchSource, type RevenueAnchor } from "../lib/research";
import "./research.css";
import ComparisonLibrary from "../components/ComparisonLibrary";
import RevenueScenarios from "../components/RevenueScenarios";
import { QuarterlyFilingCard, useQuarterlyFiling } from "../components/QuarterlyFilingCard";
import LocalEvidenceAssistant from "../components/LocalEvidenceAssistant";

interface Bundle {
  company: CompanyProfile; profile: OfferingProfile | null; info: CompanyInformationResponse | null;
  revenue: ProductRevenueResponse | null; unavailable: string[];
}
const views = [
  {id:"compare",label:"Product comparison",Icon:GitCompareArrows},
  {id:"scenario",label:"Your scenario",Icon:SlidersHorizontal},
  {id:"revenue",label:"Revenue boundaries",Icon:Layers3},
  {id:"evidence",label:"Evidence & gaps",Icon:FileText},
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

function CompanyLookup({ticker}:{ticker:string}) {
  const navigate=useNavigate();
  const [entry,setEntry]=useState(ticker), [open,setOpen]=useState(false), [active,setActive]=useState(-1);
  const [companies,setCompanies]=useState<InformationCoverageRow[]>([]), [failed,setFailed]=useState(false);
  const [attempt,setAttempt]=useState(0);
  useEffect(()=>{setEntry(ticker);setOpen(false);setActive(-1);},[ticker]);
  useEffect(()=>{
    const controller=new AbortController(); setFailed(false);
    api.informationCoverage(controller.signal).then(data=>{
      if (!controller.signal.aborted) {setCompanies(data.companies);setFailed(data.status==="unavailable");}
    }).catch(()=>{if(!controller.signal.aborted)setFailed(true);});
    return ()=>controller.abort();
  },[attempt]);
  const matches=matchResearchCompanies(companies,entry), shown=matches.slice(0,8);
  const choose=(value:string)=>{setEntry(value);setOpen(false);setActive(-1);navigate(`/research/${encodeURIComponent(value)}`);};
  function submit() {
    const q=entry.trim().toLowerCase(); if(!q) return;
    const exact=matches.find(c=>c.ticker.toLowerCase()===q || c.company_name.toLowerCase()===q);
    if(active>=0 && shown[active]) choose(shown[active].ticker);
    else if(exact) choose(exact.ticker);
    else if(matches.length===1) choose(matches[0].ticker);
    else if(matches.length) setOpen(true);
    else if(!/\s/.test(q)) choose(entry.trim().toUpperCase());
    else setOpen(true);
  }
  return <div className="research-company-lookup" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget)){setOpen(false);setActive(-1);}}}>
    <form className="research-ticker" onSubmit={e=>{e.preventDefault();submit();}}>
      <label className="sr-only" htmlFor="research-ticker">Company name or ticker</label>
      <input id="research-ticker" role="combobox" aria-autocomplete="list" aria-expanded={open} aria-controls="research-company-options"
        aria-activedescendant={open && active>=0 ? `research-company-option-${active}` : undefined}
        value={entry} onFocus={()=>setOpen(true)} onChange={e=>{setEntry(e.target.value);setOpen(true);setActive(-1);}}
        onKeyDown={e=>{if(e.key==="Escape"){setOpen(false);setActive(-1);} else if(e.key==="ArrowDown" || e.key==="ArrowUp") {e.preventDefault();setOpen(true);if(shown.length)setActive(i=>i<0 ? (e.key==="ArrowDown" ? 0 : shown.length-1) : e.key==="ArrowDown" ? (i+1)%shown.length : (i-1+shown.length)%shown.length);}}}
        maxLength={120} placeholder="Company name or ticker" autoComplete="off"/>
      <button type="submit" aria-label="Open company research" title="Open company research"><Search size={17}/></button>
    </form>
    {open && <div className="research-company-results">
      <ul id="research-company-options" role="listbox" aria-label="Matching companies">{shown.map((c,i)=><li key={c.ticker} id={`research-company-option-${i}`} role="option" aria-selected={active===i}
        onMouseDown={e=>e.preventDefault()} onClick={()=>choose(c.ticker)}><strong>{c.ticker}</strong><span>{c.company_name}</span></li>)}</ul>
      <p className="research-muted">{failed ? "Company directory unavailable. Ticker lookup remains available." : entry.trim() ? `${matches.length} matches in ${companies.length} companies` : `${companies.length} companies`}</p>
      {failed && <button className="research-icon" title="Retry company directory" aria-label="Retry company directory" onClick={()=>setAttempt(v=>v+1)}><RefreshCw size={16}/></button>}
    </div>}
  </div>;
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
        setBundle({company:company.value,profile:profile.status === "fulfilled" ? profile.value : null,
          info:info.status === "fulfilled" ? info.value : null,revenue:revenue.status === "fulfilled" ? revenue.value : null,
          unavailable:[profile.status === "rejected" ? "reviewed offering profiles" : "",
            info.status === "rejected" || info.value.status === "unavailable" ? "company evidence" : "",
            revenue.status === "rejected" ? "named revenue references" : ""].filter(Boolean)});
      });
    return () => controller.abort();
  },[t,attempt]);
  return <div className="research-page">
    <div className="research-shell">
      <div className="research-topbar"><Link to="/company-information"><Layers3 size={16}/> Company universe</Link>
        <CompanyLookup ticker={t}/>
      </div>
      <div className="research-shortcuts" aria-label="Research examples">{["PLTR","NVDA","MSFT","ACN","AAPL"].map(ticker => <Link key={ticker} to={`/research/${ticker}`} aria-current={ticker === t ? "page" : undefined}>{ticker}</Link>)}</div>
      {error ? <div className="research-empty" role="alert"><h1>{t}</h1><p>{error}</p><button className="research-command" onClick={() => setAttempt(v=>v+1)}><RefreshCw size={16}/> Retry</button></div> :
        bundle?.company.company.ticker !== t ? <div className="research-empty" role="status">Loading {t} research evidence...</div> : <Workspace key={`${t}:${attempt}`} ticker={t} bundle={bundle} retry={() => setAttempt(v=>v+1)}/>}
    </div>
  </div>;
}

function Workspace({ ticker, bundle, retry }: { ticker:string; bundle:Bundle; retry:()=>void }) {
  const [params,setParams] = useSearchParams();
  const quarter = useQuarterlyFiling(ticker);
  const offerings = useMemo(()=>buildOfferings(bundle.profile,bundle.info),[bundle]);
  const selected = params.get("offering");
  const offering = offerings.find(o=>o.id===selected) ?? offerings[0];
  const tab = views.some(v=>v.id===params.get("view")) ? params.get("view")! : offerings.length ? "compare" : "revenue";
  const [filter,setFilter] = useState("");
  const visible = offerings.filter(o=>o.name.toLowerCase().includes(filter.toLowerCase()));
  const anchors = useMemo(()=>buildAnchors(offering,bundle.profile,bundle.info,bundle.revenue),[offering,bundle]);
  const named = anchors.filter(a=>a.relation === "named_reference");
  const reviewed = bundle.profile?.status === "available";
  const snapshot = reviewed ? bundle.profile!.reviewed_at : bundle.info?.as_of;
  const choose = (key:string,value:string) => {const next=new URLSearchParams(params);next.set(key,value);setParams(next,{replace:true});};
  const peers = offering?.peers ?? [];
  const inferred = peers.filter(p=>p.status==="inferred").length;
  const libraryView = params.get("comparison")==="library" || !offering;
  const update = quarter.status === "ready" ? quarter.update : undefined;
  return <>
    <header className="research-heading" data-research-ticker={ticker}>
      <div><p className="research-eyebrow">OFFERING RESEARCH</p><h1>{bundle.company.company.name}</h1><p className="research-muted">{ticker} · {bundle.company.company.subsector_label}</p></div>
      <div className="research-actions"><Link className="research-command" to={`/company/${ticker}`}>Company overview<ArrowUpRight size={16}/></Link>
        <button className="research-command" onClick={()=>download({...researchBrief(ticker,offering,anchors,null),
          ...(update ? { quarterly_company_update: update } : {})},`${ticker}-research-brief.json`)}><Download size={16}/> Export brief</button></div>
    </header>
    <div className="research-snapshot"><ShieldCheck size={16}/><span>{reviewed ? "Selected editorial profile" : "Machine-checked partial catalog"} · Snapshot {snapshot ?? "not recorded"}</span><span>Not a live market feed</span></div>
    <QuarterlyFilingCard state={quarter}/>
    {bundle.unavailable.length > 0 && <div className="research-warning" role="status">Temporarily unavailable: {bundle.unavailable.join(", ")}. This is not evidence of zero revenue or no products. <button className="research-icon" aria-label="Retry research sources" title="Retry sources" onClick={retry}><RefreshCw size={16}/></button></div>}
    <div className="research-layout">
      <aside className="research-sidebar"><div className="research-sidebar-inner"><h2>Offerings <span>{offerings.length}</span></h2>
        <label className="research-filter"><Search size={16}/><input aria-label="Filter research offerings" placeholder="Find an offering" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
        <nav aria-label="Research offerings">{visible.map(o=><button key={o.id} aria-pressed={o.id===offering?.id} onClick={()=>choose("offering",o.id)}><span>{o.name}</span><small>{humanize(o.kind)}</small></button>)}</nav>
        {!visible.length && <p className="research-muted">{offerings.length ? "No matching offerings." : "No offering passed this evidence layer. The catalog is incomplete."}</p>}
        <Link className="research-source" to="/company-information">Coverage & missing evidence<ArrowUpRight size={14}/></Link>
      </div></aside>
      <div className="research-content">
        <div className="research-offering-head"><p className="research-eyebrow">{offering ? humanize(offering.kind) : "COMPANY CONTEXT"}</p><h2>{offering?.name ?? "Offering evidence not established"}</h2>
          <p className="research-description">{offering?.description ?? "Existing financial evidence is retained below. No product identity or revenue allocation has been inferred."}</p>
          {offering?.sources[0] && <SourceLink source={offering.sources[0]}/>}
        </div>
        <div className="research-chain" aria-label="Evidence chain">
          <div><span>Offering identity</span><strong>{offering ? (reviewed ? "Reviewed source profile" : "Machine source match") : "Needs evidence"}</strong></div><ArrowRight size={16}/>
          <div><span>Competitive relationship</span><strong>{inferred ? `${inferred} analyst inference${inferred>1?"s":""}` : "Not established"}</strong></div><ArrowRight size={16}/>
          <div><span>Named revenue</span><strong>{named.length ? "Scoped references available" : "Not separately verified"}</strong></div>
        </div>
        <LocalEvidenceAssistant key={offering?.id ?? "none"} ticker={ticker} offering={offering} anchors={anchors} update={update} onView={view => {
          const next = new URLSearchParams(params);
          next.set("view", view);
          if (view === "compare" && offering) next.set("comparison", "offering");
          setParams(next, { replace: true });
          document.getElementById(`research-tab-${view}`)?.focus();
        }}/>
        <div className="research-tabs" role="tablist" aria-label="Research views">{views.map(({id,label,Icon})=><button key={id} role="tab" aria-selected={tab===id} aria-controls="research-panel" id={`research-tab-${id}`} onClick={()=>choose("view",id)}><Icon size={16}/>{label}</button>)}</div>
        <div id="research-panel" role="tabpanel" aria-labelledby={`research-tab-${tab}`}>
          {tab==="compare" && <><div className="research-controls comparison-view-controls">
            <div className="research-segmented" aria-label="Comparison views">
              <button aria-pressed={!libraryView} disabled={!offering} onClick={()=>choose("comparison","offering")}>Selected offering analysis</button>
              <button aria-pressed={libraryView} onClick={()=>choose("comparison","library")}>Complete comparable library</button>
            </div></div><ComparisonLibrary ticker={ticker} offering={offering} expanded={libraryView}/>
            {!libraryView && <Comparison key={offering?.id ?? "none"} offering={offering}/>}</>}
          {tab==="revenue" && <RevenueBoundaries key={offering?.id ?? "none"} anchors={anchors} offering={offering}/>}
          {tab==="scenario" && <RevenueScenarios key={offering?.id ?? "none"} ticker={ticker} offering={offering} anchors={anchors}/>}
          {tab==="evidence" && <Evidence offering={offering} anchors={anchors} bundle={bundle}/>}
        </div>
      </div>
    </div>
  </>;
}

function Comparison({ offering }: { offering?:ResearchOffering }) {
  const [selected,setSelected] = useState(offering?.peers[0]?.id ?? "");
  const peer = offering?.peers.find(p=>p.id===selected);
  return <div className="research-band">
    <div className="research-section-heading"><h3>Offering-to-offering comparison</h3><span className="research-status">No validated substitution score</span></div>
    {offering && <details className="research-profile"><summary>Customer, use case and delivery context</summary><dl className="research-definitions"><dt>Users</dt><dd>{offering.audience}</dd><dt>Use cases</dt><dd>{offering.useCases.join("; ") || "Not independently established"}</dd><dt>Deployment</dt><dd>{offering.deployment}</dd><dt>Pricing</dt><dd>{offering.pricing}</dd></dl>
      {offering.sources.map(s=><SourceRecord key={s.id} source={s}/>)}
      {offering.components.length>0 && <details><summary>Components and capabilities ({offering.components.length})</summary>{offering.components.map(c=><div className="research-component" key={c.name}><strong>{c.name}</strong><p>{c.description}</p>{c.source && <SourceLink source={c.source}/>}</div>)}</details>}
    </details>}
    {peer ? <>
      <label className="research-select-label">Comparison <select aria-label="Comparison offering" value={selected} onChange={e=>setSelected(e.target.value)}>{offering!.peers.map(p=><option key={p.id} value={p.id}>{p.company} · {p.name}{p.status === "ecosystem" ? " (ecosystem)" : ""}</option>)}</select></label>
      <div className="research-comparison-head"><div><small>Selected function / component</small><h4>{peer.anchor}</h4><p>{offering!.name}</p></div><GitCompareArrows size={22}/><div><small>{peer.company}</small><h4>{peer.name}</h4>{peer.ticker ? <Link className="research-source" to={`/research/${encodeURIComponent(peer.ticker)}`}>Research {peer.ticker}<ArrowUpRight size={14}/></Link> : <p className="research-muted">No public ticker assigned in this profile</p>}</div></div>
      <div className={`research-verdict ${peer.status}`}><CircleHelp size={18}/><div><strong>{peer.status === "inferred" ? "Partial functional overlap" : peer.status === "ecosystem" ? "Ecosystem relationship, not a competitor claim" : "Identity-backed candidate only"}</strong><p>{peer.basis}</p></div></div>
      <dl className="research-comparison-details"><dt>Shared function</dt><dd>{peer.overlap}</dd><dt>Important differences</dt><dd>{peer.difference}</dd><dt>Can one replace the other?</dt><dd>{peer.substitution}. Customer-level switching evidence has not been established.</dd><dt>Comparable revenue</dt><dd>Not established at this paired function and period. Parent or product-family revenue is not automatically comparable.</dd></dl>
      <p className="research-warning">Functional similarity does not establish market-share transfer or a revenue impact.</p>
      <h4 className="research-small-heading">Evidence for the relationship</h4>{peer.sources.map(s=><SourceRecord key={s.id} source={s}/>)}
    </> : <div className="research-empty"><CircleHelp size={24}/><h4>No supported comparison in this profile</h4><p>Missing competitors are unknown, not evidence of no competition. Company-level peer lists are not promoted into product substitutes.</p></div>}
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
    <div className="research-financial-states"><div><span>Named-scope disclosures</span><strong>{anchors.some(a=>a.relation==="named_reference") ? "Available at stated scope" : "Not verified"}</strong></div><div><span>Product allocation</span><strong>Not performed</strong></div><div><span>Model product forecast</span><strong>Not released</strong></div></div>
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
