// Types mirror the live API's real response shapes (probed from
// product-intel-api.onrender.com), not guesses.

export interface SearchResult {
  offering_id?: string;
  kind: "company" | "product";
  ticker: string;
  name: string;
  name_class: string;
  company_name: string;
  primary_subsector_code: string | null;
  subsector_label: string | null;
  quality_score: number | null;
  rank: number;
}
export interface SearchResponse {
  query: string;
  count: number;
  results: SearchResult[];
}

export interface Company {
  ticker: string;
  company_id: string;
  name: string;
  market_cap_usd: number | null;
  rank: number | null;
  primary_subsector_code: string;
  fit_status: string | null;
  quality_score: number | null;
  smart_review_priority: string | null;
  revenue_disclosure_level: string | null;
  product_detail_level: string | null;
  sec_cik: number | null;
  sec_sic: number | null;
  sec_sic_description: string | null;
  annual_filing_form_type: string | null;
  annual_filing_date: string | null;
  sec_filing_url: string | null;
  business_change_risk: string | null;
  qa_flags: string | null;
  subsector_label: string;
  sector_code: string;
  sector_label: string;
  branding_profile: string | null;
}
export interface RevenueSource {
  id: number;
  name: string;
  revenue_text: string | null;
  revenue_usd_millions: number | null;
  percent: number | null;
  products: string | null;
  confidence: string | null;
  share_of_disclosed_pct: number | null;
}
export interface Tag {
  kind: string;
  tag: string;
}
export interface CompanyProfile {
  company: Company;
  listings: any[];
  revenue_sources: RevenueSource[];
  /** "market_platform" = finer SEC-extracted TTM breakdown; "segment_reporting" = legacy */
  revenue_breakdown_source?: string;
  /** ISO code of the breakdown's native filing currency (USD unless a foreign filer) */
  revenue_breakdown_currency?: string;
  market_revenue_quality?: {
    period_end?: string;
    share_basis?: "company_total" | "listed_segments_only";
    excluded_periods: { period_end: string | null; reason: string }[];
  };
  tags: Tag[];
  counts: { products: number; peers: number; product_matches: number };
}

export interface SegmentPoint {
  period_end: string;
  revenue: number; // in the series' unit (usd_millions for market_platform)
  method?: string; // disclosed | reported | derived
  source_accession?: string | null;
  revenue_native_m?: number; // present for FX-converted foreign filers
  currency?: string; // native ISO code when FX-converted
  fx_rate?: number; // quarterly-average USD per native unit
}
export interface SegmentSeries {
  name: string;
  breakdown_type: string; // "market_platform" (SEC-extracted) | pilot types
  unit: string | null; // "usd_millions" for market_platform
  method: string | null;
  currency?: string; // native filing currency (USD unless foreign filer)
  quarterly: SegmentPoint[];
}
export interface SegmentsResponse {
  ticker: string;
  count: number;
  segments: SegmentSeries[];
}

export interface GrowthMetric {
  scope: string;
  name: string;
  latest_period: string | null;
  latest_value: number | null;
  unit: string | null;
  yoy_pct: number | null;
  cagr_3y_pct: number | null;
  forecast_next_yoy_pct: number | null;
  forecast_method: string | null;
  n_periods: number | null;
  quality: string | null;
  mixed_source: number | null;
  low_base_flag: number | null;
}
export interface GrowthResponse {
  ticker: string;
  covered: boolean;
  reason?: string;
  metrics: GrowthMetric[];
  disclaimer: string;
  quarterly_revenue?: { period_end: string; revenue: number; fiscal_period: string }[];
  annual_revenue?: { period_end: string; fiscal_year: number; revenue: number; unit: string }[];
}

export interface Product {
  name: string;
  name_class: string;
  granularity: string | null;
  is_entity: number;
  source: string | null;
  description: string | null;
  lanes: string | null;
}
export interface ProductsResponse {
  ticker: string;
  count: number;
  products: Product[];
}

export interface Peer {
  peer_ticker: string;
  tier: string | null;
  score: number | null;
  method: string | null;
  source: string | null;
  note: string | null;
  peer_name: string | null;
  market_cap_usd: number | null;
  quality_score: number | null;
}
export interface PeersResponse {
  ticker: string;
  count: number;
  peers: Peer[];
}

export interface InsightBullet {
  point: string;
  basis: string;
}
export interface InsightResponse {
  ticker: string;
  headline: string;
  summary: string;
  bullets: InsightBullet[];
  caveats: string[];
  revenue_concentration: number | null;
  method: string;
  generated_at: string;
}

export interface EvidenceItem {
  listing_id: number;
  context: string;
  kind: "url" | "local_path" | "snippet";
  value: string;
  product_lane_label: string | null;
}
export interface EvidenceResponse {
  ticker: string;
  count: number;
  sec_filing_url: string | null;
  evidence: EvidenceItem[];
}

export interface GraphNode {
  ticker: string;
  name: string;
  market_cap_usd: number | null;
  primary_subsector_code: string;
  subsector_label: string;
  quality_score: number | null;
  revenue_yoy_pct: number | null;
  forecast_next_yoy_pct: number | null;
}
export interface GraphEdge {
  source: string;
  target: string;
  peer_strength: number;
  human_validated: boolean;
  match_count: number;
  top_match_score: number;
  strength: number;
}
export interface GraphResponse {
  center: string | null;
  node_count: number;
  edge_count: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  legend: Record<string, string>;
}

export interface Comparable {
  level: string;
  anchor_product: string;
  peer_ticker: string;
  peer_product: string;
  score: number;
  confidence: string | null;
  tier: string | null;
  description: string | null;
  peer_name: string | null;
  peer_market_cap: number | null;
  peer_subsector_code: string | null;
  peer_subsector_label: string | null;
}
export interface ComparablesResponse {
  ticker: string;
  count: number;
  matches: Comparable[];
}

export interface Subsector {
  code: string;
  label: string;
  sector_code: string;
  sector_label: string;
  company_count: number;
}
export interface SubsectorsResponse {
  count: number;
  subsectors: Subsector[];
}

export interface RevenueObservation {
  observation_id: string;
  period_start: string;
  period_end: string;
  period_type: "FY" | "Q";
  fiscal_year: string | null;
  revenue_amount: number | null;
  lower_bound: number | null;
  currency: string;
  value_qualifier: string;
  geography: string;
  customer_scope: string;
  sales_scope: string;
  is_global_product_total: boolean;
  method: string;
  source_url: string;
  source_quote: string;
  source_filed_date: string | null;
  source_sha256: string;
  source_type: string;
  xbrl_axis: string | null;
  xbrl_member: string | null;
  xbrl_context: string | null;
  forecast_eligible: boolean;
  inherit_numeric_to_children: boolean;
  estimated_revenue_low?: number;
  estimated_revenue_mid?: number;
  estimated_revenue_high?: number;
  calculation?: { parent_name: string; reported_parent_revenue: number; reported_share_percent: number;
    parent_rounding_unit_usd: number; share_rounding_unit_percentage_points: number; range_assumption: string };
}
export interface RevenueScope {
  scope_id: string;
  name: string;
  granularity: string;
  scope_note: string;
  observations: RevenueObservation[];
}
export interface RevenueCoverageCompany {
  ticker: string;
  company_name: string;
  subsector_code: string;
  company_scope_status: string;
  status: "named_revenue_available" | "broader_revenue_only" | "no_verified_revenue_evidence";
  named_scope_count: number;
  named_observation_count: number;
  derived_scope_count?: number;
  derived_observation_count?: number;
  reported_context_count: number;
  verified_product_count: number;
}
export interface ProductRevenueResponse extends RevenueCoverageCompany {
  offering_profile_reviewed_at?: string;
  release: { release_id: string; built_at: string; schema_version: number };
  named_scopes: RevenueScope[];
  derived_scopes?: RevenueScope[];
  reported_context: RevenueScope[];
  products: { product_id: string; name: string; description: string; entity_type: string; source_url: string;
    same_scope_ids: string[]; revenue_status: string }[];
  policies: { numeric_inheritance: string; scopes_are_additive: boolean; missing_revenue_is_zero: boolean;
    product_forecasts_available: boolean; broader_context_is_product_revenue: boolean };
}

export interface OfferingSource {
  id: string; title: string; url: string; kind: string; sha256: string;
  evidence_quote: string; retrieved_at: string | null; reviewed_at: string; filed_at?: string;
}
export interface OfferingComponent {
  id: string; name: string; kind: string; description: string; source_id: string;
  independent_revenue_verified: boolean;
}
export interface Offering {
  id: string; name: string; aliases: string[]; offering_type: string; granularity: string;
  description: string; source_id: string; audience: string; use_cases: string[];
  customer_scopes: string[]; customer_scope_basis: string; customer_scope_source_id: string;
  deployment: string; deployment_source_id: string; pricing: string;
  components: OfferingComponent[];
  revenue_context_scope_ids?: string[];
  revenue_link_note?: string;
  revenue: {status: string; amount: null; estimate: null; forecast: null; needed_evidence: string[]; reference_scopes?: RevenueScope[]};
}
export interface OfferingRevenue extends RevenueObservation {
  scope_id: string; name: string; dimension: string; source_id: string;
  share_of_company_percent: number | null; yoy_percent: number | null;
  qoq_percent: number | null; yoy_growth_contribution_pp: number | null;
  calculation_note?: string;
}
export interface OfferingProfile {
  ticker: string; status: "available" | "not_curated"; reviewed_at: string;
  offerings: Offering[]; sources: OfferingSource[]; revenue_observations: OfferingRevenue[];
  geography_definition: string;
  catalog_scope?: string; revenue_tree_label?: string; reporting_context_label?: string;
  serving_policy?: {catalog_mode:string; legacy_peer_policy:string};
  financial_highlights?: {name:string; metric:string; amount:number; period_start:string; period_end:string; period_type:string; source_id:string}[];
  revenue_trees?: {period_start: string; period_end: string; period_type: string; root: RevenueTreeNode}[];
  commercial_models: {id:string; name:string; offering_type:string; monetization:string; recognition:string; source_id:string}[];
  relationships: {from:string; to:string; type:string; description:string; source_id:string}[];
  ecosystem_relationships?: {anchor_id:string; peer_company:string; peer_ticker:string; peer_product:string; relationship:string; description:string; source_ids:string[]}[];
  comparables: {anchor_id:string; anchor_component:string; peer_company:string; peer_ticker:string|null;
    peer_product:string; relationship:string; basis:string; overlap:string; difference:string;
    source_ids:string[]; substitutability:string; similarity_score:null}[];
  changes: {type:string; offering_id:string; description:string; source_id:string; effective_date:string|null}[];
  limitations: string[];
}
export interface RevenueTreeNode {
  scope_id: string; children: RevenueTreeNode[]; share_of_parent_percent: number | null;
  reconciliation: string; rounding_tolerance: number | null; child_sum_difference?: number;
  unavailable_note: string | null;
}
export interface FilingHighlight {
  id: string; period_key: string; scope_id: string; label: string; scope_kind: string; scope_note: string;
  amount: number; currency: string; value_qualifier: string; method: string; basis: string;
  is_global_product_total: boolean; geography: string; customer_scope: string; sales_scope: string;
  yoy_percent: number | null; prior_amount: number | null; comparison_basis: string;
  evidence: {period_start: string; period_end: string; period_type: string; source_url: string;
    source_filed_date: string; source_sha256: string; source_quote: string; source_type: string;
    xbrl_axis: string | null; xbrl_member: string | null; xbrl_context: string | null}[];
  calculation_note: string | null; input_scope_ids: string[];
}
export interface FilingHighlightsResponse {
  ticker: string; status: "available" | "needs_source_backfill"; evaluated_as_of: string;
  method: string; coverage_level: string; latest_period_end: string | null; latest_filed_date: string | null;
  days_since_latest_filing: number | null; verified_product_count: number; full_offering_chain_reviewed: boolean;
  selected_offering_chain_reviewed: boolean;
  periods: {key: string; period_start: string; period_end: string; period_type: string; currency: string}[];
  highlights: FilingHighlight[]; rejected_observations: Record<string, number>; limitations: string[]; next_steps: string[];
}
export interface RevenueCoverageResponse {
  release: ProductRevenueResponse["release"];
  count: number;
  companies: RevenueCoverageCompany[];
  summary: { named_revenue_companies: number; broader_revenue_only_companies: number; unresolved_companies: number };
}
