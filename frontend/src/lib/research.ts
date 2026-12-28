import type { CompanyInformationResponse } from "../api/company-information";
import type { OfferingProfile, ProductRevenueResponse, RevenueObservation, RevenueScope } from "../api/types";

export interface ResearchSource {
  digestScope?:"document"|"excerpt"; issuerCik?:number; retrievedAt?:string; documentType?:string; provenance?:string;
  id: string; title: string; url: string; quote: string;
  date: string | null; dateLabel: string; sha256: string;
}
export interface ResearchPeer {
  id: string; name: string; company: string; ticker: string | null;
  anchor: string; status: "inferred" | "candidate" | "ecosystem";
  overlap: string; difference: string; basis: string; substitution: string;
  sources: ResearchSource[];
}
export interface ResearchOffering {
  id: string; name: string; kind: string; description: string;
  evidenceLevel: "reviewed" | "machine_checked";
  audience: string; useCases: string[]; deployment: string; pricing: string;
  components: { name: string; description: string; source?: ResearchSource }[];
  sources: ResearchSource[]; peers: ResearchPeer[]; references: RevenueScope[];
  contextScopeIds: string[]; gaps: string[];
  changes: { description: string; date: string | null; source?: ResearchSource }[];
}
export interface RevenueAnchor {
  id: string; scopeId: string; name: string; granularity: string; note: string;
  relation: "named_reference" | "reporting_context";
  observation: RevenueObservation;
}

export const humanize = (value: string) => value.replace(/_/g, " ");
export function matchResearchCompanies<T extends {ticker:string; company_name:string}>(companies:T[], query:string):T[] {
  const q=query.trim().toLowerCase();
  if (!q) return [];
  const rank=(c:T) => c.ticker.toLowerCase()===q ? 0 : c.company_name.toLowerCase()===q ? 1 : c.ticker.toLowerCase().startsWith(q) ? 2 : 3;
  return companies.filter(c=>`${c.ticker} ${c.company_name}`.toLowerCase().includes(q))
    .sort((a,b)=>rank(a)-rank(b) || a.ticker.localeCompare(b.ticker));
}
export function safeSourceUrl(value?: string | null): string | undefined {
  try {
    const url = new URL(value ?? "");
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url.href : undefined;
  } catch { return undefined; }
}
export function money(value: number | null, currency = "USD"): string {
  if (value == null || !Number.isFinite(value)) return "Not established";
  try { return new Intl.NumberFormat("en-US", {style:"currency", currency, notation:"compact", maximumFractionDigits:2}).format(value); }
  catch { return `${currency} ${value.toLocaleString("en-US")}`; }
}
export function observedValue(r: RevenueObservation): string {
  if (r.lower_bound != null) return `> ${money(r.lower_bound, r.currency)}`;
  const prefix = /round|approx/.test(r.value_qualifier) ? "~ " : "";
  return prefix + money(r.revenue_amount, r.currency);
}
export function observationSource(r: RevenueObservation, name: string): ResearchSource {
  return {id:r.observation_id, title:`${name} disclosure`, url:r.source_url, quote:r.source_quote,
    date:r.source_filed_date, dateLabel:"Filed / published", sha256:r.source_sha256};
}

export function buildOfferings(profile: OfferingProfile | null, info: CompanyInformationResponse | null): ResearchOffering[] {
  if (profile?.status === "available") {
    const sources = new Map(profile.sources.map(s => [s.id, {
      id:s.id, title:s.title, url:s.url, quote:s.evidence_quote,
      date:s.filed_at ?? s.retrieved_at?.slice(0,10) ?? null,
      dateLabel:s.filed_at ? "Filed" : "Retrieved", sha256:s.sha256,
    }]));
    const pick = (ids: string[]) => [...new Set(ids)].flatMap(id => sources.has(id) ? [sources.get(id)!] : []);
    return profile.offerings.map(o => ({
      id:o.id, name:o.name, kind:o.offering_type, description:o.description, evidenceLevel:"reviewed",
      audience:o.audience, useCases:o.use_cases, deployment:o.deployment, pricing:o.pricing,
      components:o.components.map(c => ({name:c.name, description:c.description, source:sources.get(c.source_id)})),
      sources:pick([o.source_id, o.customer_scope_source_id, o.deployment_source_id]),
      peers:[...profile.comparables.filter(c => c.anchor_id === o.id).map((c,i):ResearchPeer => ({
        id:`inferred:${i}`, name:c.peer_product, company:c.peer_company, ticker:c.peer_ticker,
        anchor:c.anchor_component, status:"inferred", overlap:c.overlap, difference:c.difference,
        basis:c.basis, substitution:c.substitutability, sources:pick(c.source_ids),
      })), ...(profile.ecosystem_relationships ?? []).filter(c => c.anchor_id === o.id).map((c,i):ResearchPeer => ({
        id:`ecosystem:${i}`, name:c.peer_product, company:c.peer_company, ticker:c.peer_ticker,
        anchor:o.name, status:"ecosystem", overlap:c.description, difference:"Partner technology is not automatically a competitor.",
        basis:"Recorded ecosystem relationship", substitution:"Not asserted", sources:pick(c.source_ids),
      }))],
      references:o.revenue.reference_scopes ?? [],
      contextScopeIds:o.revenue_context_scope_ids ?? profile.revenue_observations.filter(r =>
        r.dimension === "customer_segment" && o.customer_scopes.includes(r.name)).map(r => r.scope_id),
      gaps:[...o.revenue.needed_evidence, "Substitution and revenue transfer have not been empirically validated."],
      changes:profile.changes.filter(c => c.offering_id === o.id).map(c => ({description:c.description, date:c.effective_date, source:sources.get(c.source_id)})),
    }));
  }
  if (!info || info.status === "unavailable") return [];
  const sources = new Map(info.sources.map(s => [s.id,s]));
  return info.offerings.map(o => {
    const s = sources.get(o.source_id);
    return {
      id:o.id, name:o.name, kind:o.kind, description:o.description, evidenceLevel:"machine_checked",
      audience:"Not independently established", useCases:[], deployment:"Not independently established",
      pricing:"Not independently established", components:[],
      sources:[{id:o.source_id,title:s?.title ?? "Offering source",url:o.source_url,quote:o.source_quote,
        date:s?.filed_at ?? s?.retrieved_at?.slice(0,10) ?? null,dateLabel:s?.filed_at ? "Filed" : "Retrieved",sha256:s?.sha256 ?? ""}],
      peers:info.comparable_candidates.filter(c => c.anchor_offering_id === o.id).map((c,i) => ({
        id:`candidate:${i}`, name:c.peer_name,company:c.peer_ticker,ticker:c.peer_ticker,anchor:o.name,status:"candidate",
        overlap:"Not validated. Only the offering identities have supporting source evidence.",
        difference:"Customer, capability, deployment and pricing differences have not been established.",
        basis:"Machine candidate; not a reviewed competitive relationship", substitution:"Not validated",
        sources:[{id:`anchor:${i}`,title:`${o.name} identity source`,url:c.anchor_source_url,quote:"",date:null,dateLabel:"Date",sha256:""},
          {id:`peer:${i}`,title:`${c.peer_name} identity source`,url:c.peer_source_url,quote:"",date:null,dateLabel:"Date",sha256:""}],
      })),
      references:o.reported_revenue_references ?? [], contextScopeIds:[],
      gaps:["Customer use case and functional comparability need supporting evidence.",
        "An offering-specific numeric disclosure or independently supported operating drivers are needed."], changes:[],
    };
  });
}

// Keep named references and broad context separate. Never join a product by fuzzy name.
export function buildAnchors(offering: ResearchOffering | undefined, profile: OfferingProfile | null,
  info: CompanyInformationResponse | null, revenue: ProductRevenueResponse | null): RevenueAnchor[] {
  const anchors: RevenueAnchor[] = [];
  function add(scope: RevenueScope, relation: RevenueAnchor["relation"]) {
    for (const r of scope.observations) anchors.push({
      id:JSON.stringify([relation,scope.scope_id,r.period_start,r.period_end,r.period_type,r.currency,r.source_url,r.value_qualifier,r.revenue_amount,r.lower_bound,r.xbrl_axis,r.xbrl_member]),
      scopeId:scope.scope_id,name:scope.name,granularity:scope.granularity,note:scope.scope_note,
      relation,observation:r,
    });
  }
  const refs = offering?.references ?? [];
  refs.forEach(s => add(s,"named_reference"));
  if (profile?.status === "available") {
    for (const r of profile.revenue_observations) {
      add({scope_id:r.scope_id,name:r.name,granularity:r.dimension,
        scope_note:"Reported context only. No allocation to the selected offering or its components.",observations:[r]},"reporting_context");
    }
  } else if (info && info.status !== "unavailable") {
    for (const r of info.revenue_observations) {
      add({scope_id:r.scope_id,name:r.name,granularity:r.dimension,
        scope_note:r.scope_note ?? "Official reporting context only. Dimensions can overlap; no allocation to a selected offering or its components.", observations:[{
        ...r, observation_id:r.scope_id,period_type:r.period_type as "FY"|"Q",fiscal_year:r.fiscal_year ?? null,
        lower_bound:r.lower_bound ?? null,value_qualifier:r.value_qualifier ?? "reported_at_filing_precision",method:r.method ?? "direct_reported_scope_xbrl",
        geography:r.geography ?? "as_reported",customer_scope:r.customer_scope ?? "as_reported",sales_scope:r.sales_scope ?? "reported_context_only",is_global_product_total:false,
        source_type:r.source_type ?? "official_sec_filing",xbrl_context:r.xbrl_context ?? null,forecast_eligible:false,inherit_numeric_to_children:false,
      }]},"reporting_context");
    }
  }
  // Missing supplemental company evidence can still expose the existing revenue dataset,
  // but none of these scopes become an offering match just because a label looks similar.
  if (!anchors.some(a=>a.relation==="reporting_context") && revenue) revenue.reported_context.forEach(s => add(s,"reporting_context"));
  return [...new Map(anchors.map(a => [a.id,a])).values()].sort((a,b) =>
    a.relation.localeCompare(b.relation) || b.observation.period_end.localeCompare(a.observation.period_end) || a.name.localeCompare(b.name));
}

export function scenarioBlockReason(anchor: RevenueAnchor | undefined): string | null {
  if (!anchor) return "No source-backed revenue observation is selected.";
  const r = anchor.observation;
  if (r.lower_bound != null || r.value_qualifier === "strict_lower_bound") return "A disclosed lower bound is not an exact starting amount.";
  if (!Number.isFinite(r.revenue_amount) || r.revenue_amount == null || r.revenue_amount <= 0) return "A positive, finite reported amount is required.";
  if (!["reported_exact","reported_at_filing_precision","reported_rounded","approximately_reported"].includes(r.value_qualifier) || !r.method.startsWith("direct_reported")) return "This observation is not eligible as a directly reported scenario baseline.";
  if (!safeSourceUrl(r.source_url) || !r.source_quote?.trim()) return "The baseline needs an inspectable source and evidence quote.";
  if (!/^[A-Z]{3}$/.test(r.currency) || !["FY","Q"].includes(r.period_type) ||
    !/^\d{4}-\d{2}-\d{2}$/.test(r.period_start) || !/^\d{4}-\d{2}-\d{2}$/.test(r.period_end) || r.period_start >= r.period_end)
    return "The baseline needs a valid currency and reporting period.";
  return null;
}

export function calculateSensitivity(anchor: RevenueAnchor | undefined, activity: number, price: number, acknowledged: boolean) {
  if (!acknowledged || scenarioBlockReason(anchor) || !Number.isFinite(activity) || !Number.isFinite(price) ||
    activity < -50 || activity > 50 || price < -30 || price > 30) return null;
  const baseline = anchor!.observation.revenue_amount!;
  const result = baseline * (1 + activity / 100) * (1 + price / 100);
  return {baseline, result, change:result-baseline, changePercent:(result/baseline-1)*100,
    activityPercent:activity, realizedPricePercent:price,
    classification:"user_assumption_sensitivity_not_forecast", scope:anchor!.name,
    periodStart:anchor!.observation.period_start,periodEnd:anchor!.observation.period_end,currency:anchor!.observation.currency,
    formula:"reported_scope_revenue * (1 + activity_change/100) * (1 + realized_price_change/100)",
    limitations:["Same reporting scope and period length; no product allocation or competitor attribution.",
      "Assumes unchanged mix, FX, recognition timing and all other drivers. Not a fitted model or confidence interval."]};
}

export function researchBrief(ticker: string, offering: ResearchOffering | undefined, anchors: RevenueAnchor[],
  scenario: ReturnType<typeof calculateSensitivity>, selectedAnchor?: RevenueAnchor) {
  return {schema_version:1, ticker, exported_at:new Date().toISOString(),
    offering:offering ?? null, revenue_evidence:anchors, scenario,
    scenario_baseline:scenario ? selectedAnchor ?? null : null,
    policy:{catalog_complete:false,similarity_probability_available:false,
      scenario_is_forecast:false,missing_revenue_is_zero:false,product_allocation_performed:false}};
}
