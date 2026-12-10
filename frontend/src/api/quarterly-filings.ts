export interface QuarterlyRelease {
  quarter: string;
  as_of: string;
  window_start: string;
  window_end: string;
  scope: "consolidated_company_revenue";
}

export interface QuarterlyCoverage extends QuarterlyRelease {
  companies: number;
  counts: Record<string, number>;
}

export interface QuarterlyFact {
  start: string;
  end: string;
  filed: string;
  form: string;
  currency: string;
  value: number;
  source_url: string;
  accession: string;
  method?: "reviewed_sec_exhibit";
}

export type QuarterlyUpdate = QuarterlyRelease & { ticker: string } & (
  { status: "verified"; fact: QuarterlyFact } |
  { status: "no_cik" | "no_sec_facts" | "no_eligible_quarter" | "conflicting_facts" |
    "source_error" | "issuer_mismatch" | "not_in_snapshot"; fact?: undefined }
);
