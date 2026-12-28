import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { agentPath } from "./AgentLink";
import { Activity, ArrowUpRight, Check, CircleAlert, Download, ExternalLink, ListChecks,
  LoaderCircle, Play, ScanSearch, Square, Workflow, X } from "lucide-react";
import { api } from "../api/client";
import type { ResearchSource } from "../lib/research";
import {
  investigate, missions, type Goal, type Investigation, type Step, type Subject,
} from "../lib/researchAgent";
import { investigateOnline } from "../lib/onlineResearch";
import { discoveryTools } from "../lib/discoveryTools";
import { investigateProducts, originLabels, webSources } from "../lib/productResearch";
import { FitCard, WeightControls } from "./ProductStudio";
import { scoreReport, type Choices } from "../lib/similarity";
import {compareFilings,validTicker,type FilingQuery} from "../lib/filingComparison";
import {filingTopic} from "../lib/filingSignals";
import { useMarket } from "./MarketFeed";
import "./research-agent.css";

const tasks = {...missions, filings:{label:"Compare filings",plan:"Compare two listed issuers using annual reports."}, online:{label:"Discover online",plan:"Search annual filings for competitors and shared capabilities."}, products:{label:"Web products",plan:"Compare official product pages."}};
type Task = Goal | "online" | "products" | "filings";

interface Props {
  listingOnly?:boolean;
  subject: Subject;
  included: Investigation | null;
  onInclude: (run: Investigation | null) => void;
  onExport: () => void;
  onCompare: (id:string) => void;
}

function Timeline({steps}: {steps:Step[]}) {
  return <ol className="agent-trace">
    {steps.map(({tool,ticker,state,purpose,outcome},i)=>{
      const Icon = state === "done" ? Check : state === "failed" ? CircleAlert : LoaderCircle;
      return <li key={i} data-state={state}>
        <Icon aria-hidden="true" size={15}/>
        <div><b>{ticker} / {tool}</b><p>{purpose}</p><span>{outcome || "Checking…"}</span></div>
      </li>;
    })}
  </ol>;
}

function Sources({sources}:{sources:ResearchSource[]}) {
  // Count documents, not excerpts. Keep each period and link in the JSON.
  const documents = new Map<string,ResearchSource[]>();
  for (const source of sources) {
    const url = new URL(source.url);
    url.hash="";
    const entries=documents.get(url.href) ?? [];
    entries.push(source);
    documents.set(url.href,entries);
  }
  return <details><summary>Sources ({documents.size})</summary>
    {[...documents].map(([url,entries])=>{
      const first=entries[0];
      return <div className="agent-source" key={url}>
        <a href={first.url} target="_blank" rel="noreferrer">{first.title} <ExternalLink size={12}/></a>
        <small>{new URL(url).hostname}{first.provenance && " · "+first.provenance}{first.date && ` · ${first.dateLabel}: ${first.date}`}</small>
        {entries.map((s,i)=>s.quote && <blockquote key={i}>
          {entries.length>1 && <strong>{s.title}: </strong>}{s.quote}
        </blockquote>)}
      </div>;
    })}
  </details>;
}

const filters = {all:"All",record:"Records",inference:"Inferences",gap:"Gaps"};
const labels = {record:"Record",inference:"Inference",gap:"Gap"};
type Filter = keyof typeof filters;

export default function ResearchAgent({listingOnly=false,subject,included,onInclude,onCompare,onExport}:Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const active = useRef<AbortController | null>(null);
  const {market}=useMarket();
  const location = useLocation();
  const params=new URLSearchParams(location.search);
  const pairLink=params.get("agent")==="filings";
  const discoveryLink=pairLink || params.get("agent")==="online" || params.get("agent")==="products";
  const choices=webSources(subject.ticker).filter(p=>params.get("comparison")!=="similarity" ||
    !params.get("product") || params.get("product")===p.id);
  const [productId,setProductId]=useState(params.get("product") ?? "");
  const product=subject.offering ? choices.find(item=>item.name===subject.offering?.name) :
    choices.find(item=>item.id===productId) ?? (!productId ? choices[0]:undefined);
  const [goal,setGoal] = useState<Task>(pairLink?"filings":params.get("agent")==="products" && choices.length ? "products" : discoveryLink || listingOnly ? "online" : "brief");
  const pair=goal==="filings";
  const [query,setQuery]=useState<FilingQuery>({peer:params.get("against")?.toUpperCase()??"",
    left:subject.offering?.name??"",right:""});
  const invalidPair=pair && (!validTicker(query.peer) || query.peer===subject.ticker ||
    [query.left,query.right].some(s=>s && !/[a-z0-9]{2}/i.test(s)));
  const peer=query.peer ? market?.listings.find(l=>l.ticker===query.peer) : undefined;
  const web=goal==="products";
  const [question,setQuestion]=useState("");
  const online=goal==="online";
  // Results live only for the current issuer/product, never across route changes.
  const [reports,setReports] = useState<Partial<Record<Task,Investigation>>>({});
  const [filter,setFilter] = useState<Filter>("all");
  const [steps,setSteps] = useState<Step[]>([]);
  const [status,setStatus] = useState<"idle"|"working"|"cancelled"|"failed"|"done">("idle");
  const working = status === "working";
  const previous=reports[goal];
  const result = working || (pair && previous?.filingQuery!==query) || (web && previous?.subject!==product?.name) || (online && previous?.question!==question.trim()) ? undefined : previous;
  const failedReads = result?.trace.filter(s=>s.state==="failed") ?? [];
  const visible = result?.findings.filter(f=>filter==="all" || f.kind===filter) ?? [];
  const {ticker,offering} = subject;
  const navigate = useNavigate();
  const catalogMatch = !offering && typeof location.state?.catalogMatch === "string" ? location.state.catalogMatch : null;

  // Open on an explicit search action only. Running tools remains opt-in.
  useEffect(()=>{
    if ((discoveryLink || location.state?.openAgent) && !dialog.current?.open) dialog.current?.showModal();
  },[location.key,location.state,discoveryLink]);

  // The parent keys this panel by issuer and product. Ignore late responses
  // even when a transport does not honor AbortSignal.
  useEffect(()=>()=>{ active.current?.abort(); },[]);
  function stop() {
    if (!active.current) return;
    active.current.abort();
    active.current = null;
    setStatus("cancelled");
  }
  function changeQuery(next:FilingQuery) {
    if(included?.goal==="filings") onInclude(null);
    setQuery(next); setStatus("idle"); setFilter("all"); setSteps([]);
  }
  function adjust(c:Choices) {
    if (!result?.criteria) return;
    if (included===result) onInclude(null);
    setReports({...reports,[goal]:scoreReport(result,c)});
  }
  function changeGoal(next:Task) {
    setGoal(next);
    setFilter("all");
    setSteps([]);
    setStatus(reports[next] ? "done" : "idle");
  }
  async function run() {
    if (active.current || invalidPair || (web && !product)) return;
    const controller = new AbortController();
    active.current = controller;
    setStatus("working");
    setFilter("all");
    setSteps([]);
    try {
      const progress=(trace:Step[])=>{ if (!controller.signal.aborted) setSteps(trace); };
      const report = pair ? await compareFilings(subject,query,discoveryTools(market),controller.signal,progress)
        : goal==="products"
        ? await investigateProducts(subject,product!,controller.signal,progress)
        : online
        ? await investigateOnline(subject,question,discoveryTools(market),controller.signal,progress)
        : await investigate(subject,goal,api,controller.signal,progress);
      if (controller.signal.aborted) return;
      if(included && included===previous && (pair || web)) onInclude(null);
      setReports(previous=>({...previous,[goal]:report}));
      setStatus("done");
    } catch {
      if (!controller.signal.aborted) setStatus("failed");
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  return <>
    <button type="button" className="agent-launch" onClick={()=>dialog.current?.showModal()} aria-haspopup="dialog">
      <Workflow size={16}/> Research agent {included && <Check size={14} aria-label="Included in brief"/>}
    </button>
    <dialog ref={dialog} aria-labelledby="agent-title" className="agent-drawer" onClose={stop}
      onClick={e=>{if (e.target === e.currentTarget) dialog.current?.close();}}>
      <div className="agent-body">
        <header>
          <div><p className="research-eyebrow"><Workflow size={15}/> Research agent</p>
            <h3 id="agent-title">{ticker} / {offering?.name ?? "Company review"}</h3></div>
          <button className="research-icon" aria-label="Close research agent" onClick={()=>dialog.current?.close()}><X size={18}/></button>
        </header>
        <div className="agent-scroll">
          {catalogMatch && <p className="agent-catalog-note">
            <strong>{catalogMatch}</strong> is a catalog match only. No unique product profile was found.
            This review covers {ticker}, not the catalog item.
          </p>}
          {!offering && !!subject.catalog?.length && <label className="agent-scope">
            Research scope
            <select value="" disabled={working} onChange={e=>{
              if (e.target.value) navigate(agentPath(ticker,e.target.value),{state:{openAgent:true}});
            }}>
              <option value="">{ticker} · Company only</option>
              {subject.catalog.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </label>}
          <div role="group" aria-label="Research goal" className="agent-goals">
            {(Object.keys(tasks) as Task[]).filter(k=>!listingOnly || k==="online" || k==="filings" || (k==="products" && choices.length>0)).map(key=>
              <button key={key} type="button" disabled={working || (!offering && key==="peers")}
                aria-pressed={key===goal} onClick={()=>{if (goal!==key) changeGoal(key);}}>{tasks[key].label}</button>)}
          </div>
          {pair && <div className="discovery-form">
            <label htmlFor="filing-peer">Compare {ticker} with</label>
            <input id="filing-peer" value={query.peer} disabled={working} placeholder="Another listed ticker" autoCapitalize="characters"
              autoComplete="off" maxLength={15} onChange={e=>changeQuery({...query,peer:e.target.value.toUpperCase().trim()})}/>
            {invalidPair && query.peer ? <small>Choose a different listed ticker. Each optional phrase needs at least two adjacent letters or digits.</small> :
              peer && <small>{peer.name} · {peer.exchange}</small>}
            <label htmlFor="left-line">{ticker} product or business line</label>
            <input id="left-line" value={query.left} disabled={working || !!offering} maxLength={120} placeholder="Optional exact phrase"
              onChange={e=>changeQuery({...query,left:e.target.value})}/>
            <label htmlFor="right-line">{query.peer||"Peer"} product or business line</label>
            <input id="right-line" value={query.right} disabled={working} maxLength={120} placeholder="Optional exact phrase"
              onChange={e=>changeQuery({...query,right:e.target.value})}/>
            {offering && <Link to={`/research/${ticker}?scope=company&agent=filings&against=${encodeURIComponent(query.peer)}`}>Compare company disclosures instead</Link>}
            <small>Blank fields compare issuer disclosures. A phrase restricts that side to matching passages. Only tickers leave this device. Overlap does not establish product equivalence.</small>
          </div>}
          {web && !offering && choices.length>0 && <label className="agent-scope">
            Product to verify
            <select aria-label="Product to verify" value={product?.id??""} disabled={working} onChange={e=>{
              if(included?.goal==="products")onInclude(null);
              setProductId(e.target.value);setStatus("idle");setFilter("all");setSteps([]);
            }}>
              {!product && <option disabled value="">Select a supported product</option>}
              {choices.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>}
          {web && !product && <div className="agent-catalog-note">
            {offering && choices.length ? <Link to={`/research/${ticker}?scope=company&agent=products`}>
              This exact offering is not covered. Choose another {ticker} product <ArrowUpRight size={14}/></Link> :
              choices.length ? "Select a product to begin." : "No official product sources for this issuer yet. Use Discover online for SEC evidence."}
            <button type="button" onClick={()=>changeGoal("filings")}>Compare two tickers using filings <ArrowUpRight size={14}/></button>
          </div>}
          {online && <form className="discovery-form" onSubmit={event=>{event.preventDefault();run();}}>
            <label htmlFor="discovery-question">What should we investigate?</label>
            <input id="discovery-question" value={question} maxLength={240} disabled={working}
              placeholder={`Who competes with ${offering?.name ?? ticker}?`}
              onChange={e=>{setQuestion(e.target.value);setFilter("all");setStatus("idle");}}/>
            <small>Optional. Specify a capability like optical networking or endpoint security. Your full question stays on this device.</small>
          </form>}
          {!result && !online && !pair && !web && <p className="agent-plan">{offering ? tasks[goal].plan : goal==="brief" && subject.catalog?.length
            ? "Check company disclosures and show product examples. Choose a product for peer research."
            : "Check issuer disclosures only. Company totals are not product revenue."}</p>}
          <div className="agent-controls" data-working={working}>
            {result ? <span title={result.completedAt}><ListChecks size={15}/>
              {result.trace.length} checks · {result.requests} {online || web || pair ? "tool" : "API"} {result.requests===1 ? "read" : "reads"}</span>
              : <span><Activity size={14}/> {web ? "Product pages" : online || pair ? "SEC filings · Read-only" : "Read-only · Snapshot data"}</span>}
            {working
              ? <button onClick={stop}><Square size={13}/> Stop</button>
              : <button disabled={invalidPair || (web && !product)} onClick={run}><Play size={14}/> {status==="idle" ? (pair ? "Compare disclosures" : web ? "Search web" : online ? "Search filings" : "Run agent") : "Run again"}</button>}
          </div>
          {online && !working && !result && <div className="agent-empty">
            <ScanSearch size={25}/><h3>Beyond the catalog</h3>
            <p>Read the annual report, identify listed rivals and check up to three other issuers. Shared capabilities are leads, not proof of substitution.</p>
            <p>{import.meta.env.PROD && import.meta.env.VITE_LIVE_DISCOVERY!=="true"
              ? "Searches a scheduled online index of SEC excerpts, not the whole web."
              : "Searches EDGAR with a scheduled index as backup."} An on-device model can help select terms if available.</p>
          </div>}
          {web && product && !result && !working && <div className="agent-empty">
            <ScanSearch size={25}/><h3>{product.name}</h3>
            <p>Search for alternatives in {product.topic}. Check filings and reviewed product documents if a page is unavailable. You decide which products to shortlist.</p>
            <p>Exa receives the public product name and category. If search is unavailable, the agent uses other approved sources.</p>
          </div>}
          {!online && !web && !pair && status==="idle" && <div className="agent-empty">
            <ScanSearch size={25}/>
            <h3>What gets checked?</h3>
            {goal!=="peers" && <p>Revenue has to match the selected reporting scope. Missing amounts stay unknown.</p>}
            {goal!=="revenue" && offering && <p>Only public issuers in this snapshot qualify for follow-up. Partners and quarantined records are excluded.</p>}
            <p>Up to seven snapshot reads in 20 seconds. No web crawling or external AI. You decide what goes into your brief.</p>
          </div>}
          <div role="status" aria-live="polite">
            {working && <p>Checking {steps[steps.length-1]?.tool ?? "the selection"}…</p>}
            {status==="cancelled" && <p>Stopped. No new findings were added to the brief.</p>}
            {status==="failed" && <p>Unable to finish. Review your sources or run again.</p>}
            {result && status!=="done" && <p>Showing the previous completed run.</p>}
            {result && <div className="agent-meta">
              <strong>{failedReads.length ? "Checks interrupted" : result.status==="partial" ? "Evidence gaps" :
                result.followUps.length ? "Follow-up needed" : "Ready for review"}</strong>
              <time dateTime={result.completedAt}>Run at {new Date(result.completedAt).toLocaleTimeString("en-US",{hour:"2-digit",minute:"2-digit",second:"2-digit"})}</time>
            </div>}
            {failedReads.length>0 && <p className="agent-catalog-note">
              Could not verify {failedReads.map(s=>s.ticker+" / "+s.tool).join(", ")}. Run again to retry.
            </p>}
          </div>
          {working && <Timeline steps={steps}/>}
          {result && <>
            {result.summary && <div className="discovery-summary">
              <strong>{result.trace[0]?.outcome}</strong><p>{result.summary}</p>
            </div>}
            {result.criteria && (pair || product) && <WeightControls topic={pair?filingTopic:product!.topic} weights={result.criteria.weights}
              change={weights=>adjust({...result.criteria!,weights})}/>}
            <div className="agent-filters" role="group" aria-label="Filter findings">
              {(Object.keys(filters) as Filter[]).map(key=>{
                const count=result.findings.filter(f=>key==="all" || f.kind===key).length;
                return <button key={key} aria-pressed={filter===key} disabled={!count}
                  onClick={()=>setFilter(key)}>{filters[key]} <b>{count}</b></button>;
              })}
            </div>
            {visible.map((f,i)=><article className="agent-finding" data-kind={f.kind} key={goal+filter+(f.product?.ticker??i)}>
              <div className="agent-finding-title"><h3>{f.label}</h3><span>{labels[f.kind]}</span></div>
              {f.filingPair && result.criteria && <FitCard finding={f} choices={result.criteria} change={adjust}/>}
              {f.product && <>
                <div className="discovery-kind">{f.product.ticker} · {originLabels[f.product.via]} · {f.product.topic}</div>
                {result.criteria && <FitCard finding={f} choices={result.criteria} change={adjust}/>}
                <div className="agent-web-pair">
                  {f.sources.slice(0,2).map((s,j)=><a key={s.id} href={s.url} target="_blank" rel="noreferrer">
                    <b>{j===0 ? f.product!.anchor : f.label} <ExternalLink size={12}/></b>
                    <small style={{display:"block"}}>{s.documentType} · {s.date}</small>
                    <blockquote>{s.quote}</blockquote>
                  </a>)}
                </div>
              </>}
              {f.discovery && <div className="discovery-kind">
                {f.discovery.scope==="named" ? "Named in filing" : f.discovery.scope==="reverse" ? "Named by peer" : f.discovery.scope==="prospective" ? "Possible future competition" : "Shared capability"}
                {offering && (f.discovery.known ? " · Already in profile" : " · Outside product profile")}
              </div>}
              <p>{f.text}</p>
              {f.discovery && <>
                {!visible.slice(0,i).some(prev=>prev.discovery && prev.sources.length===1 && f.sources.length===1 && prev.sources[0].quote===f.sources[0].quote) && <div className="discovery-pair">
                  {f.sources.map(s=><div key={s.id}><strong>{s.title.split(" · ")[0]}</strong><p>{s.quote}</p></div>)}
                </div>}
                <div className="agent-links">
                  <button type="button" onClick={()=>{
                    changeGoal("filings");changeQuery({...query,peer:f.discovery!.ticker,right:""});
                    dialog.current?.querySelector(".agent-scroll")?.scrollTo(0,0);
                  }}>Compare filings <ArrowUpRight size={14}/></button>
                  <Link to={`/${f.discovery.catalog ? "research":"listing"}/${f.discovery.ticker}`}>
                    Inspect {f.discovery.ticker} <ArrowUpRight size={14}/>
                  </Link>
                </div>
              </>}
              {f.sources.length>0 && <Sources sources={f.sources}/>}
              {f.product && <div className="agent-links">
                <Link to={`/${f.product.catalog?"research":"listing"}/${f.product.ticker}`}>Inspect {f.product.ticker} <ArrowUpRight size={14}/></Link>
              </div>}
              {f.peerId && <div className="agent-links">
                <button onClick={()=>{dialog.current?.close();onCompare(f.peerId!);}}>Open comparison <ArrowUpRight size={14}/></button>
                {f.target && <Link to={`/research/${encodeURIComponent(f.target.ticker)}?offering=${encodeURIComponent(f.target.offeringId)}`}>
                  Inspect {f.target.ticker} <ArrowUpRight size={14}/></Link>}
              </div>}
            </article>)}
            {filter==="all" && result.followUps.length>0 && <section className="agent-next"><h3>Next checks</h3>
              <ul>{result.followUps.map(todo=><li key={todo}>{todo}</li>)}</ul>
            </section>}
            <details key={goal} className="agent-log"><summary>Activity log ({result.trace.length})</summary><Timeline steps={result.trace}/></details>
          </>}
        </div>
        {!working && (result || included) && <footer>
          <span>{included ? `${included.goal==="products" || included.goal==="filings" ? included.subject:tasks[included.goal].label} included.` : "Draft only. Review before adding."}
            {filter!=="all" && " Filters do not limit export."}</span>
          {included && <button className="agent-remove" onClick={()=>onInclude(null)}>Remove</button>}
          {included && included===result && <button className="agent-add" onClick={onExport}>
            <Download size={15}/> Export brief</button>}
          {result && included!==result && <button className="agent-add" onClick={()=>onInclude(result)}>
            <Check size={15}/>{included ? "Replace in brief" : "Add to brief"}</button>}
        </footer>}
      </div>
    </dialog>
  </>;
}
