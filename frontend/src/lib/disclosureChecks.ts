import type { QuarterlyUpdate } from "../api/quarterly-filings";
import type { FilingHighlight, RevenueObservation } from "../api/types";
import { safeSourceUrl, type ResearchSource } from "./research.ts";

const validDate = (s:string) => /^\d{4}-\d{2}-\d{2}$/.test(s) &&
  Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0,10) === s;

// Match the serving pipeline's fiscal windows, including 52/53-week years.
// SEC quarter releases use 105 days; historical filing highlights allow 106.
export function filedPeriod(start:string,end:string,type:string,filed:string|null,maxQuarter=106) {
  if (!validDate(start) || !validDate(end) || !filed || !validDate(filed) || filed<end) return false;
  const days=(Date.parse(end)-Date.parse(start))/86400000+1;
  return type==="Q" ? days>=75 && days<=maxQuarter : type==="FY" && days>=350 && days<=381;
}

export function validRelease(update:QuarterlyUpdate,ticker:string) {
  if (update.ticker!==ticker || update.scope!=="consolidated_company_revenue" || !validDate(update.as_of)) return false;
  if (update.status!=="verified") return true;
  const f=update.fact;
  return !!f && filedPeriod(f.start,f.end,"Q",f.filed,105) && f.filed<=update.as_of &&
    validDate(update.window_start) && validDate(update.window_end) &&
    update.window_start<=f.end && f.end<=update.window_end && Number.isFinite(f.value) && f.value>=0 &&
    /^[A-Z]{3}$/.test(f.currency) && !!safeSourceUrl(f.source_url);
}

export const pointQualifiers = new Set(["reported_exact","reported_at_filing_precision","reported_rounded","approximately_reported"]);

export function reportingKey(r:RevenueObservation) {
  return JSON.stringify([r.period_start,r.period_end,r.period_type,r.currency,r.geography,
    r.customer_scope,r.sales_scope,r.xbrl_axis,r.xbrl_member]);
}

// Highlights may also carry the prior-year comparison. Never cite that
// excerpt for the current amount or treat a different XBRL member as a match.
function currentEvidence(row:FilingHighlight) {
  return row.evidence?.find(e=>
    row.period_key===[e.period_start,e.period_end,e.period_type,row.currency].join("|") &&
    filedPeriod(e.period_start,e.period_end,e.period_type,e.source_filed_date) &&
    safeSourceUrl(e.source_url) && e.source_quote?.trim());
}

export function filingSource(row:FilingHighlight):ResearchSource | undefined {
  const source=currentEvidence(row);
  if (!source) return;
  return {id:row.id,title:row.label,url:source.source_url,quote:source.source_quote,
    date:source.source_filed_date,dateLabel:"Filed",sha256:source.source_sha256};
}

export function sameDisclosure(h:FilingHighlight,r:RevenueObservation,scopeId:string) {
  if (h.scope_id!==scopeId || h.currency!==r.currency ||
      h.period_key!==[r.period_start,r.period_end,r.period_type,r.currency].join("|") ||
      h.geography!==r.geography || h.customer_scope!==r.customer_scope || h.sales_scope!==r.sales_scope ||
      !h.method.startsWith("direct_reported") || !pointQualifiers.has(h.value_qualifier) ||
      !Number.isFinite(h.amount) || h.amount<0) return false;
  const evidence=currentEvidence(h);
  return !!evidence && evidence.xbrl_axis===r.xbrl_axis && evidence.xbrl_member===r.xbrl_member;
}
