import { useState } from "react";
import { ArrowRight, ArrowUpRight, Search, ScanText } from "lucide-react";
import type { QuarterlyUpdate } from "../api/quarterly-filings";
import { isTradeRequest, rankLocalEvidence, type LocalEvidence } from "../lib/localResearch";
import { observationSource, observedValue, safeSourceUrl, type ResearchOffering, type ResearchSource, type RevenueAnchor } from "../lib/research";
import { reportedAmount } from "./QuarterlyFilingCard";

function linksOf(sources: ResearchSource[]) {
  return [...new Map(sources.flatMap(source => {
    const href = safeSourceUrl(source.url);
    return href ? [[href, { label: source.title, href }] as const] : [];
  })).values()].slice(0, 3);
}

function evidenceItems(offering: ResearchOffering | undefined, anchors: RevenueAnchor[], update?: QuarterlyUpdate): LocalEvidence[] {
  const items: LocalEvidence[] = [];
  if (update?.fact) {
    const fact = update.fact, href = safeSourceUrl(fact.source_url);
    items.push({
      id: "filing", topic: "filing", title: `${update.quarter} SEC company revenue`,
      text: `${reportedAmount(fact)} in consolidated company revenue for ${fact.start} to ${fact.end}, filed ${fact.filed}. This is not product revenue.`,
      keywords: `${update.ticker} consolidated reported total ${fact.currency}`,
      view: "evidence", links: href ? [{ label: `SEC ${fact.form} filing`, href }] : [],
    });
  }
  if (offering) {
    items.push({
      id: "identity", topic: "offering", title: offering.name,
      text: offering.description || "Offering identity recorded; coverage may be incomplete.",
      keywords: `${offering.kind} ${offering.useCases.join(" ")} ${offering.audience}`,
      view: "evidence", links: linksOf(offering.sources),
    });
    for (const peer of offering.peers) {
      const classification = { inferred: "Analyst inference, not validated substitution", candidate: "Identity-only candidate, overlap needs review",
        ecosystem: "Ecosystem relationship, not a competitor claim" }[peer.status];
      items.push({ id: peer.id, topic: "comparison", title: `${peer.name} / ${peer.company}`,
        text: `${classification}. ${peer.overlap} ${peer.difference}`, keywords: `${peer.ticker ?? ""} ${peer.anchor}`,
        view: "compare", links: linksOf(peer.sources) });
    }
  }
  const named = anchors.filter(anchor => anchor.relation === "named_reference")
    .sort((a, b) => b.observation.period_end.localeCompare(a.observation.period_end));
  for (const row of named.filter((r, i, all) => all.findIndex(other => other.scopeId === r.scopeId) === i).slice(0, 5)) {
    items.push({ id: row.id, topic: "revenue", title: `${row.name}: scoped disclosure`,
      text: `${observedValue(row.observation)} for ${row.observation.period_end} (${row.observation.period_type}). ${row.note} Do not allocate broader scope to this product.`,
      keywords: row.granularity, view: "revenue", links: linksOf([observationSource(row.observation, row.name)]) });
  }
  if (!named.length) items.push({ id: "revenue-gap", topic: "revenue", title: "Product revenue not separately verified",
    text: "The current evidence contains no named revenue disclosure for this selection. Company or segment totals cannot be allocated to it.",
    view: "revenue", links: [] });
  items.push({ id: "gaps", topic: "gaps", title: "What to verify next",
    text: offering?.gaps.slice(0, 3).join(" ") || "Start with the issuer filings or official catalog to establish a named offering and its scope.",
    view: "evidence", links: linksOf(offering?.sources ?? []) });
  return items;
}



export default function LocalEvidenceAssistant({ ticker, offering, anchors, update, onView }: {
  ticker: string;
  offering?: ResearchOffering;
  anchors: RevenueAnchor[];
  update?: QuarterlyUpdate;
  onView: (view: LocalEvidence["view"], id: string) => void;
}) {
  const prompts = [
    ...(update?.fact ? ["Quarterly SEC filing"] : []),
    ...(offering?.peers.length ? ["Compare peers"] : []),
    "Product revenue", "What still needs verification?",
  ];
  const [input, setInput] = useState("");
  const [asked, setAsked] = useState("");
  const items = asked ? rankLocalEvidence(asked, evidenceItems(offering, anchors, update)) : [];
  function ask(value: string) {
    setInput(value);
    setAsked(value.trim());
  }
  return <details className="research-assistant">
    <summary><ScanText size={18} aria-hidden="true"/><span>Local evidence assistant</span><small>On device</small></summary>
    <div className="research-assistant-body">
      <p>Find supporting evidence and what to verify next for {ticker}{offering ? ` / ${offering.name}` : ""}. Keyword ranking runs in this browser; your question is not sent to an AI service.</p>
      <form onSubmit={e => { e.preventDefault(); ask(input); }}>
        <input aria-label="Ask the local evidence assistant" placeholder="Ask about filings, revenue, or competitors" maxLength={240} value={input} onChange={e => setInput(e.target.value)}/>
        <button className="research-command" type="submit" disabled={!input.trim()}><Search size={15} aria-hidden="true"/> Find evidence</button>
      </form>
      <div className="research-assistant-prompts" aria-label="Suggested evidence queries">
        {prompts.map(prompt => <button type="button" key={prompt} onClick={() => ask(prompt)}>{prompt}</button>)}
      </div>
      <div className="research-assistant-results" aria-live="polite">
        {asked && (isTradeRequest(asked) ? <p>This tool does not make trade recommendations. Try asking about revenue disclosures, competition, or evidence gaps.</p>
          : !items.length ? <p>No matching evidence in this workspace. Try an offering name, a competitor, or a filing topic.</p>
          : items.map(item => <article key={item.id}>
            <h3>{item.title}</h3><p>{item.text}</p>
            <div>{item.links.map(link => <a key={link.href} className="research-source" href={link.href} target="_blank" rel="noreferrer">{link.label}<ArrowUpRight size={13} aria-hidden="true"/></a>)}
              <button type="button" className="research-source" onClick={() => onView(item.view, item.id)}>{item.id === "filing" ? "View filing details" : "Open research view"} <ArrowRight size={13} aria-hidden="true"/></button></div>
          </article>))}
      </div>
    </div>
  </details>;
}
