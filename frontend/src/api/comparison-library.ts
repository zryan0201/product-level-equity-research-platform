export interface ComparisonRecord {
  id: string; origin: string; level: string; anchor: string; peer_ticker: string | null;
  peer_company: string; peer_product: string | null; offering_ids: string[];
  status: string; recorded_review: string; tier: string; note: string; difference: string;
  score: number | null; confidence: string | null; restriction: string;
  sources: {id?: string; title: string; url: string; evidence_quote?: string; filed_at?: string | null; retrieved_at?: string | null}[];
  provenance: Record<string, unknown>;
}
export interface ComparisonGroup {
  id: string; origin: string; level: string; anchor: string;
  peer_ticker: string | null; peer_company: string; peer_product: string | null;
  peer_in_universe: boolean; offering_ids: string[]; statuses: string[]; tiers: string[];
  mixed_judgments: boolean; audit_only: boolean; records: ComparisonRecord[]; record_count: number;
}
export interface ComparisonLibraryResponse {
  ticker: string; schema_version: number; status: string; unavailable: string[];
  releases: Record<string, unknown>; groups: ComparisonGroup[];
  summary: {legacy_company_records: number; legacy_product_records: number; all_records: number;
    relationship_groups: number; audit_only_groups: number; mixed_judgment_groups: number;
    status_records: Record<string, number>};
  policy: {legacy_quarantined: boolean; company_review_inherited_by_products: boolean;
    scores_are_probabilities: boolean; revenue_allocation: boolean; legacy_evidence_freshness: string; grouping: string};
}
