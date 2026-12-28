import type { Choices, Similarity } from "./similarity.ts";
import type { api } from "../api/client";
import type { QuarterlyUpdate } from "../api/quarterly-filings";
import type { FilingHighlight } from "../api/types";
import type { ComparisonLibraryResponse } from "../api/comparison-library";
import { filedPeriod, filingSource, pointQualifiers, reportingKey, sameDisclosure, validRelease } from "./disclosureChecks.ts";
import {
  buildOfferings, humanize, observationSource, safeSourceUrl,
  type ResearchOffering, type ResearchPeer, type ResearchSource, type RevenueAnchor,
} from "./research.ts";

export const missions = {
  brief: { label: "Research brief", plan: "Trace the product, check revenue scope and investigate public peers." },
  revenue: { label: "Revenue audit", plan: "Check linked disclosures. If no figure holds up, look for separately labeled company context." },
  peers: { label: "Public peers", plan: "Screen the relationship library, then check the strongest leads in the issuers' own catalogs." },
};

export type Goal = keyof typeof missions;
export interface Subject {
  ticker: string;
  offering?: ResearchOffering;
  catalog?: ResearchOffering[];
  anchors: RevenueAnchor[];
  update?: QuarterlyUpdate;
  unavailable: string[];
}
type Tools = Pick<typeof api, "quarterlyUpdate" | "filingHighlights" | "comparisonLibrary" | "offerings" | "companyInformation">;
export type Step = { tool: string; ticker: string; purpose: string; outcome: string; state: "working" | "done" | "failed" };
export type Finding = {
  label: string; text: string; kind: "record" | "inference" | "gap";
  sources: ResearchSource[]; peerId?: string; target?: {ticker:string; offeringId:string};
  similarity?: Similarity;
  filingPair?: {anchor:string;anchorCik:number;ticker:string;cik:number;topic:string};
  product?: {anchor:string;anchorCik:number;ticker:string;cik:number;topic:string;via:"search"|"directory"|"inventory"|"filing"|"archive"|"reviewed";catalog:boolean};
  discovery?: {ticker:string; cik:number; scope:"named"|"reverse"|"prospective"|"overlap"; catalog:boolean; known:boolean};
};
export interface Investigation {
  version: 1; goal: Goal | "online" | "products" | "filings";
  filingQuery?: import("./filingComparison.ts").FilingQuery; ticker: string; offeringId: string | null; subject: string;
  question?: string; summary?: string;
  criteria?: Choices & {method:"documented-overlap-v1" | "filing-overlap-v1"};
  completedAt: string; findings: Finding[]; trace: Step[]; followUps: string[];
  status: "review" | "partial"; requests: number;
}

const normalize = (s:string) => s.trim().toLowerCase().replace(/\s+/g, " ");
const usable = (s:ResearchSource) => Boolean(safeSourceUrl(s.url));
const format = (currency:string, n:number) =>
  `${currency} ${n.toLocaleString("en-US", {maximumFractionDigits: 6})}`;
function documentUrl(value:string) {
  return safeSourceUrl(value)?.split("#")[0];
}

// Match both endpoints of the edge, not just the peer ticker. A company match
// or a quarantined relationship can never grant permission to follow a product.
function eligiblePeers(ticker:string, offering:ResearchOffering, lib:ComparisonLibraryResponse) {
  return offering.peers.filter(peer => {
    if (!peer.ticker || peer.ticker === ticker || peer.status === "ecosystem" ||
        !peer.name.trim() || !peer.anchor.trim() || !/^[A-Z0-9][A-Z0-9.-]*$/.test(peer.ticker)) return false;
    const expected = peer.status === "inferred" ? "editorial_inference" : "identity_candidate";
    const origin = peer.status === "inferred" ? "editorial" : "machine_evidence";
    const groups = lib.groups.filter(g => g.level === "offering" && g.origin === origin &&
      g.peer_ticker === peer.ticker && normalize(g.peer_product ?? "") === normalize(peer.name) &&
      g.offering_ids.includes(offering.id) && normalize(g.anchor) === normalize(peer.anchor));
    const group = groups[0];
    if (groups.length!==1 || group.mixed_judgments!==false || group.audit_only!==false ||
        group.peer_in_universe!==true || !Array.isArray(group.records) || group.offering_ids.length!==1 ||
        group.statuses.length!==1 || group.statuses[0]!==expected) return false;
    const documents = new Set(peer.sources.map(s=>documentUrl(s.url)).filter(Boolean));
    return group.records.some(record=>{
      if (record.status!==expected || !Array.isArray(record.sources)) return false;
      const shared = record.sources.map(s=>documentUrl(s.url)).filter(url=>url && documents.has(url));
      return new Set(shared).size>=2;
    });
  }).sort((a,b) => Number(a.status === "candidate") - Number(b.status === "candidate"));
}

function catalogMatch(peer:ResearchPeer, catalog:ResearchOffering[]) {
  const wanted = normalize(peer.name);
  // The only allowed variant is the same name prefixed by the issuer.
  const matches = (name:string) => normalize(name) === wanted || normalize(peer.company + " " + name) === wanted;
  const hits = catalog.flatMap(o => [
    ...(matches(o.name) ? [{id:o.id, name:o.name, source:o.sources[0]}] : []),
    ...o.components.filter(c => matches(c.name)).map(c => ({id:o.id, name:c.name, source:c.source})),
  ]);
  return hits.length === 1 && hits[0].source && usable(hits[0].source) ? hits[0] : null;
}

export async function investigate(
  subject:Subject, goal:Goal, tools:Tools, signal:AbortSignal, onTrace:(steps:Step[])=>void,
):Promise<Investigation> {
  const {ticker, offering, anchors} = subject;
  const findings:Finding[] = [], trace:Step[] = [], followUps = new Set<string>();
  const deadline = performance.now()+20000;
  let requests = 0;
  const report = () => onTrace(trace.map(s=>({...s})));
  function note(label:string, text:string, sources:ResearchSource[],
    extra:Partial<Pick<Finding,"kind"|"peerId"|"target">> = {}) {
    const valid = [...new Map(sources.filter(usable).map(s=>[JSON.stringify([s.url,s.quote]),s])).values()];
    if (!valid.length) return gap(label, "No inspectable source. The claim was withheld.", "Locate the original document.");
    findings.push({kind:"record", label, text, ...extra, sources:valid});
  }
  function gap(label:string, text:string, next:string) {
    findings.push({kind:"gap",label,text,sources:[]});
    followUps.add(next);
  }
  function local(tool:string, purpose:string, outcome:string) {
    trace.push({tool,ticker,purpose,outcome,state:"done"});
    report();
  }

  // Only these typed, read-only tools receive a ticker. Never fetch URLs from
  // documents. A failed tool does not imply a negative research finding.
  async function read<T extends {ticker:string}>(tool:string, target:string, purpose:string,
    call:(ticker:string, signal:AbortSignal)=>Promise<T>, describe:(data:T)=>string):Promise<T | null> {
    signal.throwIfAborted();
    const remaining = deadline-performance.now();
    if (remaining<=0 || requests>=7) {
      trace.push({tool,ticker:target,purpose,state:"failed",outcome:"Run limit reached"});
      followUps.add(`Retry ${tool} for ${target}. The run reached its limit.`);
      report();
      return null;
    }
    const step:Step = {tool,ticker:target,purpose,state:"working",outcome:""};
    trace.push(step);
    report();
    const controller = new AbortController();
    const cancel = () => controller.abort();
    signal.addEventListener("abort",cancel,{once:true});
    const timeout = setTimeout(cancel, Math.min(remaining,10000));
    try {
      signal.throwIfAborted();
      requests++;
      const interrupted = new Promise<never>((_,reject)=>{
        controller.signal.addEventListener("abort",()=>reject(Error("Read interrupted")),{once:true});
      });
      const data = await Promise.race([call(target,controller.signal),interrupted]);
      signal.throwIfAborted();
      if (controller.signal.aborted || data.ticker !== target) throw Error("Source mismatch");
      step.outcome = describe(data);
      step.state = "done";
      return data;
    } catch {
      signal.throwIfAborted();
      step.state = "failed";
      step.outcome = controller.signal.aborted ? "Timed out" : "Unavailable or issuer mismatch";
      followUps.add(`Retry ${tool} for ${target} before relying on this result.`);
      return null;
    } finally {
      clearTimeout(timeout);
      signal.removeEventListener("abort",cancel);
      if (!signal.aborted) report();
    }
  }

  let highlights:FilingHighlight[] | undefined;
  async function filings(reason:string) {
    if (!highlights) {
      const data = await read("Filing highlights",ticker,reason,tools.filingHighlights,
        d=>`${d.highlights.length} filing observations`);
      highlights = data?.status === "available" ? data.highlights : [];
    }
    return highlights;
  }

  async function companyContext() {
    let update = subject.update;
    if (update?.ticker === ticker) {
      local("SEC quarter","Check the loaded company snapshot",update.status);
    } else {
      update = await read("SEC quarter",ticker,"Look for consolidated revenue",tools.quarterlyUpdate,d=>d.status) ?? undefined;
    }
    if (update?.status === "verified") {
      const f = update.fact;
      if (validRelease(update,ticker)) {
        note("Company only",`${format(f.currency,f.value)} for ${f.start} to ${f.end}. Not product revenue.`,
          [{id:f.accession,title:`SEC ${f.form} · ${ticker}`,url:f.source_url,quote:"",date:f.filed,dateLabel:"Filed",sha256:""}]);
        return;
      }
      gap("Quarter withheld","The reported period, issuer or source did not pass validation.",
        "Verify the fiscal quarter and filing date before using this amount.");
    } else if (update?.status==="conflicting_facts" || update?.status==="issuer_mismatch") {
      gap("Quarter withheld",update.status==="issuer_mismatch" ? "The issuer could not be confirmed." :
        "Conflicting SEC observations were withheld.","Resolve the quarterly filing discrepancy.");
    }
    const rows = await filings("Quarter unavailable. Look for historical company totals instead.");
    const annual = rows.filter(r=>{
      const [start,end,type,currency] = r.period_key.split("|");
      return r.scope_kind==="company" && r.method.startsWith("direct_reported") &&
        type==="FY" && currency===r.currency && pointQualifiers.has(r.value_qualifier) &&
        Number.isFinite(r.amount) && r.amount>=0 && filingSource(r);
    }).sort((a,b)=>b.period_key.localeCompare(a.period_key));
    const row = annual[0];
    if (row && annual.some(h=>h.period_key===row.period_key && h.amount!==row.amount)) {
      gap("Conflicting company totals","Annual amounts disagree. No company figure selected.",
        "Check the consolidated filing and any restatements.");
      return;
    }
    if (!row) {
      gap("Company context missing","No usable company total in these sources. Missing is not zero.",
        "Inspect the issuer's financial statements for the relevant period.");
      return;
    }
    note("Historical company context",`${format(row.currency,row.amount)} for FY ended ${row.period_key.split("|")[1]} (${humanize(row.value_qualifier)}). Not quarterly or product revenue.`,
      [filingSource(row)!]);
  }

  // A phrase match may suggest a document to read, never a financial join.
  async function lookForLead(name:string) {
    const phrase = normalize(name);
    if (phrase.length < 4) return;
    const rows = await filings("No explicit revenue link. Search the issuer's filing labels for a lead.");
    const labels = rows.filter(h=>h.method.startsWith("direct_reported_named") &&
      (" " + normalize(h.label) + " ").includes(" " + phrase + " ") && filingSource(h));
    const scopes = new Set(labels.map(h=>h.scope_id));
    if (scopes.size !== 1) {
      local("Label review","Require one unambiguous disclosure lead",scopes.size ? "Multiple scopes. No selection." : "No lead");
      return;
    }
    const row = labels.sort((a,b)=>b.period_key.localeCompare(a.period_key))[0];
    note("Filing lead only",`The issuer also reports "${row.label}". ${row.scope_note} This name match does not establish product revenue.`,
      [filingSource(row)!],{kind:"inference"});
    followUps.add(`Check which products and services the "${row.label}" disclosure includes.`);
  }

  // Show how the issuer actually breaks down revenue, without mapping a
  // product to a segment or combining rows from unrelated filings.
  function explainMissingLink(name:string) {
    const dimensions = ["segment","customer_segment","product_service_category","service_type"];
    const rows = anchors.filter(a=>a.relation==="reporting_context" && dimensions.includes(a.granularity) &&
      a.observation.method.startsWith("direct_reported") && a.observation.source_quote?.trim() &&
      filedPeriod(a.observation.period_start,a.observation.period_end,a.observation.period_type,a.observation.source_filed_date) &&
      safeSourceUrl(a.observation.source_url))
      .sort((a,b)=>b.observation.period_end.localeCompare(a.observation.period_end) ||
        dimensions.indexOf(a.granularity)-dimensions.indexOf(b.granularity));
    const first = rows[0];
    if (!first) {
      gap("No named revenue","No separate figure in this selection. Company totals cannot be allocated to it.",
        `Find a disclosure that specifies the period and scope for ${name}.`);
      return;
    }
    const r = first.observation;
    const examples = rows.filter(({granularity,observation:o})=>granularity===first.granularity &&
      o.period_start===r.period_start && o.period_end===r.period_end && o.period_type===r.period_type &&
      o.source_url===r.source_url && o.currency===r.currency);
    const sample = [...new Map(examples.map(a=>[a.scopeId,a])).values()].slice(0,2);
    const dimension = humanize(first.granularity);
    const names = sample.map(a=>a.name.replace(/\b(Software|Home)and\b/g,"$1 and")).join(" and ");
    const period = r.period_type==="Q" ? "quarter" : "fiscal year";
    local("Reporting breakdown","Find a documented reporting dimension",`${dimension} · ${r.period_end}`);
    note("No named revenue",
      `For the ${period} ended ${r.period_end}, ${ticker} reports by ${dimension}, including ${names}. These figures cannot be assigned to ${name}.`,
      sample.map(a=>observationSource(a.observation,a.name)),{kind:"gap"});
    followUps.add(`Does ${ticker} break out ${name} separately from its ${dimension} figures?`);
  }

  async function revenue() {
    if (!offering) return companyContext();
    const scoped = anchors.filter(a=>a.relation==="named_reference" &&
      offering?.references.some(r=>r.scope_id===a.scopeId)).sort((a,b)=>b.observation.period_end.localeCompare(a.observation.period_end));
    const latest = scoped[0];
    local("Scope check","Require an explicit product-to-disclosure link",
      latest ? `${scoped.length} observations · checking latest period` : "No linked disclosure");
    if (!latest) {
      explainMissingLink(offering.name);
      await lookForLead(offering.name);
      return companyContext();
    }
    const r = latest.observation;
    const current = scoped.filter(a=>a.observation.period_end===r.period_end);
    if (current.some(a=>a.scopeId!==latest.scopeId || reportingKey(a.observation)!==reportingKey(r))) {
      gap("Multiple reporting scopes","Several different disclosures end on the same date. No single amount selected.",
        "Compare reporting periods, geography, customers and sales coverage in Revenue boundaries.");
      return companyContext();
    }
    const bound = r.value_qualifier === "strict_lower_bound";
    const value = bound ? r.lower_bound : r.revenue_amount;
    const source = observationSource(r,latest.name);
    if (!usable(source) || !source.quote?.trim() || value == null || !Number.isFinite(value) ||
        !/^[A-Z]{3}$/.test(r.currency) || !["FY","Q"].includes(r.period_type) ||
        (!bound && !pointQualifiers.has(r.value_qualifier)) ||
        (bound ? r.revenue_amount != null : r.lower_bound != null) || value<0 ||
        !r.method.startsWith("direct_reported_named_scope_") ||
        !filedPeriod(r.period_start,r.period_end,r.period_type,r.source_filed_date)) {
      gap("Figure withheld","The most recent reference lacks a usable direct disclosure.",
        "Verify the original amount, period, currency and source excerpt.");
      return companyContext();
    }
    const rows = await filings("Cross-check the same scope, period and currency, not a parent total.");
    const same = rows.filter(h=>sameDisclosure(h,r,latest.scopeId));
    const conflict = current.some(a=>a.observation.revenue_amount!==r.revenue_amount ||
      a.observation.lower_bound!==r.lower_bound || a.observation.value_qualifier!==r.value_qualifier) ||
      same.some(h=>bound ? h.amount<=value : h.amount!==value);
    if (conflict) {
      note("Conflicting disclosures","Values or qualifiers disagree for the same scope and period. No figure selected.",
        [...current.map(a=>observationSource(a.observation,a.name)),...same.map(h=>filingSource(h)!)],{kind:"gap"});
      followUps.add("Reconcile conflicting values against the source filing.");
      return companyContext();
    }
    const qualifier = bound ? "Strict lower bound" : humanize(r.value_qualifier);
    const check = trace.some(s=>s.tool==="Filing highlights" && s.state==="failed") ? "Filing cross-check unavailable." :
      !same.length ? "No matching row in filing highlights." : "Consistent within this snapshot, not independent verification.";
    if (!same.length && !bound) followUps.add("Check the named amount against the original filing. No same-scope row was verified.");
    const prefix = bound ? "> " : /round|approx/.test(r.value_qualifier) ? "Approx. " : "";
    note(bound ? "Lower bound only" : "Named scope",`${latest.name} · ${humanize(latest.granularity)} · ${r.period_type} ended ${r.period_end}: ${prefix}${format(r.currency,value)} (${qualifier}). ${check} ${latest.note} No allocation to components.`,
      [source,...same.map(h=>filingSource(h)!)]);
    if (bound) followUps.add("Obtain an exact disclosure before using this as a scenario baseline.");
    if (!r.is_global_product_total) followUps.add(`Check sales scope: ${r.sales_scope}; geography: ${r.geography}; customers: ${r.customer_scope}.`);
  }

  async function follow(peer:ResearchPeer) {
    const target = peer.ticker!;
    const profile = await read("Peer catalog",target,`Look up ${peer.name} and its components`,
      tools.offerings,d=>d.status === "available" ? `${d.offerings.length} reviewed offerings` : "No reviewed profile");
    let match = profile?.status === "available" ? catalogMatch(peer,buildOfferings(profile,null)) : null;
    if (profile?.status === "not_curated") {
      const info = await read("Issuer evidence",target,"No reviewed catalog. Check source-matched names.",
        tools.companyInformation,d=>d.status === "unavailable" ? "Unavailable" : `${d.offerings.length} names`);
      if (info && info.status !== "unavailable") match = catalogMatch(peer,buildOfferings(null,info));
    }
    const reviewed = peer.status === "inferred";
    const text = reviewed ? `${peer.anchor} vs. ${peer.name}. ${peer.overlap} ${peer.difference}` :
      `${peer.name} is an identity-only lead, not a verified competitor.`;
    const failed = trace.some(s=>s.ticker===target && s.state==="failed");
    const suffix = match ? `Catalog name matched: ${match.name}.` :
      failed ? "Catalog unavailable. Product identity still needs review." : "No unique name confirmed in the peer catalog.";
    note(`${target} · ${reviewed ? "Analyst inference" : "Review lead"}`,
      `${text} ${suffix} Substitution is not established.`,
      [...peer.sources, ...(match?.source ? [match.source] : [])],
      {kind:"inference",peerId:peer.id, target:match ? {ticker:target,offeringId:match.id} : undefined});
    if (!match) followUps.add(`Confirm ${target}'s product and version in official documentation.`);
    followUps.add(`Compare deployment requirements and actual customer switching evidence for ${target}.`);
  }

  async function screen() {
    if (!offering) {
      if (goal==="brief" && subject.catalog?.length) {
        const examples = subject.catalog.flatMap(item=>{
          const source = item.sources.find(usable);
          return source ? [{name:item.name,source}] : [];
        }).slice(0,3);
        local("Company catalog","Check product identities without assuming a peer relationship",
          `${examples.length} examples with sources`);
        if (examples.length) {
          note("Product examples",
            `The catalog includes ${examples.map(item=>item.name).join(", ")}. These are examples, not a revenue ranking or a complete list.`,
            examples.map(item=>item.source));
          followUps.add("Choose a product to assess its specific disclosures and public peer links.");
          return;
        }
      }
      gap("Product required","Company peers are not product matches.","Verify a named product before screening peers.");
      return;
    }
    if (!offering.peers.some(p=>p.ticker && p.ticker!==ticker && p.status!=="ecosystem")) {
      local("Relationship checks","Check for product links before loading the library",
        offering.peers.length ? "No external non-partner ticker to investigate" : "No product links in this profile");
      gap("No eligible public peer","This profile has no product link to another public issuer to screen. This does not imply no competition.",
        "Find source-backed products with comparable use cases and verify their listed parent.");
      return;
    }
    const library = await read("Comparison library",ticker,"Inspect the exact product link and public issuer membership.",
      tools.comparisonLibrary,d=>`${d.groups.length} groups · ${d.status}`);
    if (!library || !["available","partial"].includes(library.status)) {
      gap("Screen unavailable","No peer promoted without the relationship policy.","Restore the comparison library.");
      return;
    }
    if (library.status === "partial") {
      gap("Screen incomplete","Only part of the comparison library is available. Peer results were withheld.",
        "Repeat the screen when the complete library is available.");
      return;
    }
    const candidates = eligiblePeers(ticker,offering,library);
    local("Relationship checks","Exclude partners, audit-only rows, ambiguous mappings and issuers outside the universe.",
      `${candidates.length} of ${offering.peers.length} links eligible · inspect up to 2`);
    if (!candidates.length) {
      gap("No eligible public peer","No in-universe product link met the evidence rules. This does not imply no competition.",
        "Verify the public parent, both product names and comparable use cases.");
      return;
    }
    for (const peer of candidates.slice(0,2)) await follow(peer);
    if (candidates.length>2) followUps.add("Review remaining leads in the comparable library.");
  }

  signal.throwIfAborted();
  local("Research scope","Lock the selection before collecting evidence",offering?.name ?? "Company only");
  if (offering) note(offering.name,offering.description,offering.sources.slice(0,2));
  if (subject.unavailable.length) {
    gap("Incomplete workspace",`Unavailable: ${subject.unavailable.join(", ")}.`,"Retry missing workspace sources.");
  }
  if (goal !== "peers") await revenue();
  if (goal !== "revenue") await screen();
  signal.throwIfAborted();
  const partial = trace.some(step=>step.state==="failed") || findings.some(f=>f.kind==="gap");
  return {
    version:1, goal, ticker, offeringId:offering?.id ?? null, subject:offering?.name ?? ticker,
    completedAt:new Date().toISOString(), status:partial ? "partial" : "review",
    findings, trace, requests, followUps:[...followUps],
  };
}
