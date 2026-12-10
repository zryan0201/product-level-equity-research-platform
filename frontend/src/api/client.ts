import type {
  SearchResponse,
  CompanyProfile,
  GrowthResponse,
  ProductsResponse,
  PeersResponse,
  InsightResponse,
  EvidenceResponse,
  GraphResponse,
  SubsectorsResponse,
  ComparablesResponse,
  SegmentsResponse,
  ProductRevenueResponse,
  RevenueCoverageResponse,
} from "./types";

const BASE =
  (import.meta.env.VITE_API_BASE as string)?.replace(/\/$/, "") ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "https://product-intel-api.onrender.com");

export const API_BASE = BASE;

// Wake the free-tier backend (Render sleeps when idle, ~30s cold start).
// Fired once at module load so it warms while the user reads the page.
let warm = false;
export const warmupPromise: Promise<void> = fetch(BASE + "/health")
  .then((response) => { warm = response.ok; })
  .catch(() => { /* The app reports failures from individual requests. */ });
export const isWarm = () => warm;

async function get<T>(path: string, params?: Record<string, any>, signal?: AbortSignal): Promise<T> {
  const url = new URL(BASE + path);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
    }
  }
  const res = await fetch(url.toString(), { signal });
  if (!res.ok) {
    let detail = "";
    try {
      detail = JSON.stringify(await res.json());
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, `${path} → ${res.status} ${detail}`);
  }
  return res.json() as Promise<T>;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const api = {
  quarterlyCoverage: (signal?: AbortSignal) =>
    get<import("./quarterly-filings").QuarterlyCoverage>("/quarterly-updates", undefined, signal),
  quarterlyUpdate: (ticker: string, signal?: AbortSignal) =>
    get<import("./quarterly-filings").QuarterlyUpdate>(`/companies/${encodeURIComponent(ticker)}/quarterly-update`, undefined, signal),
  comparisonLibrary: (ticker: string, signal?: AbortSignal) =>
    get<import("./comparison-library").ComparisonLibraryResponse>(`/companies/${encodeURIComponent(ticker)}/comparison-library`, undefined, signal),
  companyInformation: (ticker: string, signal?: AbortSignal) =>
    get<import("./company-information").CompanyInformationResponse>(`/companies/${encodeURIComponent(ticker)}/information`, undefined, signal),
  informationCoverage: (signal?: AbortSignal) =>
    get<import("./company-information").InformationCoverageResponse>("/company-information/coverage", undefined, signal),
  filingHighlights: (ticker: string, signal?: AbortSignal) =>
    get<import("./types").FilingHighlightsResponse>(`/companies/${encodeURIComponent(ticker)}/filing-highlights`, undefined, signal),
  offerings: (ticker: string, signal?: AbortSignal) =>
    get<import("./types").OfferingProfile>(`/companies/${encodeURIComponent(ticker)}/offerings`, undefined, signal),
  productRevenue: (ticker: string, signal?: AbortSignal) =>
    get<ProductRevenueResponse>(`/companies/${encodeURIComponent(ticker)}/product-revenue`, undefined, signal),
  revenueCoverage: (signal?: AbortSignal) => get<RevenueCoverageResponse>("/product-revenue/coverage", undefined, signal),
  search: (q: string, opts?: { kind?: string; exclude_categories?: boolean; limit?: number }, signal?: AbortSignal) =>
    get<SearchResponse>("/search", { q, ...opts }, signal),
  company: (ticker: string, signal?: AbortSignal) => get<CompanyProfile>(`/companies/${encodeURIComponent(ticker)}`, undefined, signal),
  growth: (ticker: string, include_history = false) =>
    get<GrowthResponse>(`/companies/${ticker}/growth`, { include_history }),
  products: (ticker: string, opts?: { name_class?: string; entities_only?: boolean }) =>
    get<ProductsResponse>(`/companies/${ticker}/products`, opts),
  peers: (ticker: string, source?: string) =>
    get<PeersResponse>(`/companies/${ticker}/peers`, { source }),
  comparables: (ticker: string, level = "entity", min_score = 0.8) =>
    get<ComparablesResponse>(`/companies/${ticker}/comparables`, { level, min_score }),
  insight: (ticker: string) => get<InsightResponse>(`/companies/${ticker}/insight`),
  segments: (ticker: string) => get<SegmentsResponse>(`/companies/${ticker}/segments`),
  evidence: (ticker: string, context?: string) =>
    get<EvidenceResponse>(`/companies/${ticker}/evidence`, { context }),
  graph: (opts: {
    ticker?: string;
    depth?: number;
    subsector?: string;
    top?: number;
    min_strength?: number;
    max_edges?: number;
  }) => get<GraphResponse>("/graph", opts),
  subsectors: () => get<SubsectorsResponse>("/subsectors"),
  leaders: (opts?: { scope?: string; metric?: string; limit?: number; include_low_base?: boolean }) =>
    get<{ leaders: any[]; low_base_excluded: boolean }>("/growth/leaders", opts),
};
