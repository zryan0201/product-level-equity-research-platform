import { useEffect, useState } from "react";
import { ArrowUpRight, FileCheck2, Info } from "lucide-react";
import { api } from "../api/client";
import type { QuarterlyFact, QuarterlyUpdate } from "../api/quarterly-filings";
import { safeSourceUrl } from "../lib/research";
import { validRelease } from "../lib/disclosureChecks";
import "./quarterly-filing.css";
import { useMarket } from "./MarketFeed";
import { rollingQuarter } from "../lib/market";

type FilingState = { status: "loading" | "unavailable" } | { status: "ready"; update: QuarterlyUpdate };

export function useQuarterlyFiling(ticker: string): FilingState {
  const [result, setResult] = useState<{ ticker: string; state: FilingState }>();
  useEffect(() => {
    const controller = new AbortController();
    api.quarterlyUpdate(ticker, controller.signal).then(update => {
      if (!controller.signal.aborted) setResult({ticker,state:validRelease(update,ticker)
        ? {status:"ready",update} : {status:"unavailable"}});
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ ticker, state: { status: "unavailable" } });
    });
    return () => controller.abort();
  }, [ticker]);
  const latest = rollingQuarter(useMarket().market,ticker);
  const state = result?.ticker === ticker ? result.state : undefined;
  const base = state?.status==="ready" ? state.update : undefined;
  if (latest && (!base || (latest.as_of>=base.as_of && (!base.fact ||
      latest.fact.end>base.fact.end || (latest.fact.end===base.fact.end && latest.fact.filed>base.fact.filed))))) {
    return {status:"ready",update:latest};
  }
  return state ?? {status:"loading"};
}

export function reportedAmount(fact: QuarterlyFact) {
  return `${fact.currency} ${fact.value.toLocaleString("en-US", { maximumFractionDigits: 6 })}`;
}

const missing: Record<Exclude<QuarterlyUpdate["status"], "verified">, string> = {
  no_cik: "No SEC filing identifier in this universe.",
  no_sec_facts: "No SEC Company Facts record was available.",
  no_eligible_quarter: "No eligible quarterly revenue fact in the SEC source.",
  conflicting_facts: "Conflicting filing facts were withheld.",
  source_error: "SEC source could not be verified for this company.",
  issuer_mismatch: "SEC issuer identity could not be verified.",
  not_in_snapshot: "This issuer was not covered by the quarterly release.",
};

export function QuarterlyFilingCard({ state }: { state: FilingState }) {
  if (state.status !== "ready") return <div className="quarter-filing quarter-filing-status" role="status">
    <Info size={17} aria-hidden="true"/>
    {state.status === "loading" ? "Checking quarterly SEC coverage..." : "Quarterly SEC update unavailable. Historical evidence is unchanged."}
  </div>;
  const { update } = state;
  const label = update.quarter.replace(/^(\d{4})(Q[1-4])$/, "$1 $2");
  if (update.status !== "verified") return <section className="quarter-filing quarter-filing-status" aria-label="Quarterly SEC update">
    <Info size={17} aria-hidden="true"/>
    <div><strong>{label} SEC update</strong> <span>{missing[update.status]} As of {update.as_of}. Missing is not zero.</span></div>
  </section>;
  const { fact } = update;
  const source = safeSourceUrl(fact.source_url);
  return <section className="quarter-filing" aria-label="Quarterly SEC update">
    <div className="quarter-filing-metric">
      <span><FileCheck2 size={16} aria-hidden="true"/> {label} SEC update</span>
      <strong>{reportedAmount(fact)}</strong>
      <small>Reported company revenue, not product revenue</small>
    </div>
    <div className="quarter-filing-period">
      <span>Fiscal quarter · calendar {label} end window</span>
      <strong><time dateTime={fact.start}>{fact.start}</time> to <time dateTime={fact.end}>{fact.end}</time></strong>
      <small>Filed {fact.filed} · Cutoff {update.as_of} · {fact.method === "reviewed_sec_exhibit" ? "Reviewed exhibit" : "SEC Company Facts"}</small>
    </div>
    {source && <a href={source} target="_blank" rel="noreferrer">{fact.form} on EDGAR <ArrowUpRight size={15} aria-hidden="true"/></a>}
  </section>;
}

export function CompanyQuarterlyFiling({ ticker }: { ticker: string }) {
  return <QuarterlyFilingCard state={useQuarterlyFiling(ticker)}/>;
}
