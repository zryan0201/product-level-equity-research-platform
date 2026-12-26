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
import "./research-agent.css";

interface Props {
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
        <small>{new URL(url).hostname}{first.date && ` · ${first.dateLabel}: ${first.date}`}</small>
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

export default function ResearchAgent({subject,included,onInclude,onCompare,onExport}:Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const active = useRef<AbortController | null>(null);
  const [goal,setGoal] = useState<Goal>("brief");
  // Results live only for the current issuer/product, never across route changes.
  const [reports,setReports] = useState<Partial<Record<Goal,Investigation>>>({});
  const [filter,setFilter] = useState<Filter>("all");
  const [steps,setSteps] = useState<Step[]>([]);
  const [status,setStatus] = useState<"idle"|"working"|"cancelled"|"failed"|"done">("idle");
  const working = status === "working";
  const result = working ? undefined : reports[goal];
  const failedReads = result?.trace.filter(s=>s.state==="failed") ?? [];
  const visible = result?.findings.filter(f=>filter==="all" || f.kind===filter) ?? [];
  const {ticker,offering} = subject;
  const location = useLocation();
  const navigate = useNavigate();
  const catalogMatch = !offering && typeof location.state?.catalogMatch === "string" ? location.state.catalogMatch : null;

  // Open on an explicit search action only. Running tools remains opt-in.
  useEffect(()=>{
    if (location.state?.openAgent && !dialog.current?.open) dialog.current?.showModal();
  },[location.key,location.state]);

  // The parent keys this panel by issuer and product. Ignore late responses
  // even when a transport does not honor AbortSignal.
  useEffect(()=>()=>{ active.current?.abort(); },[]);
  function stop() {
    if (!active.current) return;
    active.current.abort();
    active.current = null;
    setStatus("cancelled");
  }
  function changeGoal(next:Goal) {
    setGoal(next);
    setFilter("all");
    setSteps([]);
    setStatus(reports[next] ? "done" : "idle");
  }
  async function run() {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setStatus("working");
    setFilter("all");
    setSteps([]);
    try {
      const report = await investigate(subject,goal,api,controller.signal,trace=>{
        if (!controller.signal.aborted) setSteps(trace);
      });
      if (controller.signal.aborted) return;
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
            {(Object.keys(missions) as Goal[]).map(key=>
              <button key={key} type="button" disabled={working || (!offering && key==="peers")}
                aria-pressed={key===goal} onClick={()=>{if (goal!==key) changeGoal(key);}}>{missions[key].label}</button>)}
          </div>
          {!result && <p className="agent-plan">{offering ? missions[goal].plan : goal==="brief" && subject.catalog?.length
            ? "Check company disclosures and show product examples. Choose a product for peer research."
            : "Check issuer disclosures only. Company totals are not product revenue."}</p>}
          <div className="agent-controls" data-working={working}>
            {result ? <span title={result.completedAt}><ListChecks size={15}/>
              {result.trace.length} checks · {result.requests} API {result.requests===1 ? "read" : "reads"}</span>
              : <span><Activity size={14}/> Read-only · Snapshot data</span>}
            {working
              ? <button onClick={stop}><Square size={13}/> Stop</button>
              : <button onClick={run}><Play size={14}/> {status==="idle" ? "Run agent" : "Run again"}</button>}
          </div>
          {status==="idle" && <div className="agent-empty">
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
            <div className="agent-filters" role="group" aria-label="Filter findings">
              {(Object.keys(filters) as Filter[]).map(key=>{
                const count=result.findings.filter(f=>key==="all" || f.kind===key).length;
                return <button key={key} aria-pressed={filter===key} disabled={!count}
                  onClick={()=>setFilter(key)}>{filters[key]} <b>{count}</b></button>;
              })}
            </div>
            {visible.map((f,i)=><article className="agent-finding" data-kind={f.kind} key={goal+filter+i}>
              <div className="agent-finding-title"><h3>{f.label}</h3><span>{labels[f.kind]}</span></div>
              <p>{f.text}</p>
              {f.sources.length>0 && <Sources sources={f.sources}/>}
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
          <span>{included ? `${missions[included.goal].label} included.` : "Draft only. Review before adding."}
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
