export interface InformationSource {
  id: string; url: string; title: string; sha256: string;
  filed_at: string | null; retrieved_at: string | null; kind: string;
}
export interface InformationFact {
  scope_id: string; name: string; dimension: string; revenue_amount: number;
  period_start: string; period_end: string; period_type: string; currency: string;
  source_id: string; source_url: string; source_quote: string; source_filed_date: string;
  xbrl_axis: string | null; xbrl_member: string | null; xbrl_concept: string;
  yoy_percent: number | null; qoq_percent: number | null; source_sha256: string;
  fiscal_year?: string | null; lower_bound?: number | null; value_qualifier?: string;
  method?: string; geography?: string; customer_scope?: string; sales_scope?: string;
  source_type?: string; xbrl_context?: string | null; scope_note?: string;
}
export interface InformationOffering {
  id: string; name: string; kind: string; description: string; description_status: string;
  source_id: string; source_url: string; source_quote: string; evidence_status: string;
  current_availability: string; revenue_scope_ids: string[];
  reported_revenue_references?: import("./types").RevenueScope[];
}
export interface CompanyInformationResponse {
  ticker: string; status: "unavailable" | "needs_sources" | "evidence_available";
  company_name: string; as_of: string; latest_cached_filing_date: string | null;
  days_since_latest_cached_filing: number | null; selected_editorial_profile_available: boolean;
  offerings: InformationOffering[]; sources: InformationSource[];
  revenue_observations: InformationFact[]; financial_highlights: InformationFact[];
  revenue_partitions: { id: string; dimension: string; axis: string; period_start: string; period_end: string;
    period_type: string; source_id: string; total_scope_id: string; child_scope_ids: string[] }[];
  business_evidence: { topic: string; text: string; source_id: string; source_filed_date: string | null }[];
  comparable_candidates: { anchor_offering_id: string; peer_ticker: string; peer_name: string;
    peer_source_url: string; anchor_source_url: string; candidate_tier: string }[];
  offering_relationships: { from: string; to: string; source_quote: string; relationship: string }[];
  gaps: string[]; issue_count: number;
}
export interface InformationCoverageRow {
  ticker: string; company_name: string; subsector_code: string; status: string;
  named_offerings: number; revenue_facts: number; financial_facts: number;
  reconciled_partitions: number; cached_filings_checked: number; candidate_comparisons: number;
  selected_editorial_profile_available: boolean; latest_cached_filing_date: string | null;
  issue_count: number; gaps: string;
}
export interface InformationCoverageResponse {
  status: string; companies: InformationCoverageRow[];
  summary: { company_count: number; companies_with_named_offerings: number; companies_with_revenue_facts: number;
    companies_with_financial_highlights: number; companies_with_reconciled_partitions: number;
    named_offerings: number; as_of: string; required_fail: number } | null;
}
