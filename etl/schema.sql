-- Product-Level Equity Intelligence: normalized serving schema
-- Source: Technology Full Pipeline current_release_20260609 (888 rows x 210 cols)

PRAGMA journal_mode=WAL;

DROP TABLE IF EXISTS subsectors;
CREATE TABLE subsectors (
    code TEXT PRIMARY KEY,              -- ICB subsector code, e.g. 10102010
    label TEXT,                         -- e.g. Semiconductors
    sector_code TEXT,                   -- ICB sector, e.g. 101020
    sector_label TEXT
);

-- One row per ticker. Primary-subsector row wins when a company is cross-lane.
DROP TABLE IF EXISTS companies;
CREATE TABLE companies (
    ticker TEXT PRIMARY KEY,
    company_id TEXT,
    name TEXT,
    market_cap_usd REAL,
    rank INTEGER,
    primary_subsector_code TEXT REFERENCES subsectors(code),
    fit_status TEXT,                    -- core / partial ...
    quality_score REAL,                 -- 0-100 pipeline quality score
    smart_review_priority TEXT,         -- low / medium / high / critical
    revenue_disclosure_level TEXT,
    product_detail_level TEXT,
    sec_cik INTEGER,
    sec_sic INTEGER,
    sec_sic_description TEXT,
    annual_filing_form_type TEXT,
    annual_filing_date TEXT,
    annual_filing_accession TEXT,
    sec_filing_url TEXT,                -- derived EDGAR archive URL
    business_change_risk TEXT,
    qa_flags TEXT,
    active_universe_role TEXT,          -- from frontend hierarchy JSON
    include_in_product_display INTEGER  -- from frontend hierarchy JSON
);

-- One row per source CSV row = ticker x subsector product lane.
DROP TABLE IF EXISTS listings;
CREATE TABLE listings (
    id INTEGER PRIMARY KEY,
    ticker TEXT REFERENCES companies(ticker),
    subsector_code TEXT REFERENCES subsectors(code),
    comparison_scope TEXT,              -- primary_subsector / cross-lane membership
    product_lane TEXT,
    product_lane_label TEXT,
    lane_title TEXT,
    lane_description TEXT,
    quality_score REAL,
    pipeline_consistency_score REAL,
    smart_review_priority TEXT,
    revenue_disclosure_level TEXT,
    sku_revenue_disclosure_status TEXT,
    revenue_disclosure_note TEXT,
    llm_reasoning_status TEXT,
    llm_reasoning_confidence REAL,
    llm_reasoning_summary TEXT,
    source_file TEXT,
    revenue_percent_flag TEXT           -- percent_sum_gt_110 when top-3 % is inconsistent
);

-- Product entities (is_entity=1) and residual named-product strings (is_entity=0).
DROP TABLE IF EXISTS products;
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER REFERENCES listings(id),
    ticker TEXT REFERENCES companies(ticker),
    name TEXT,
    description TEXT,
    granularity TEXT,                   -- model_or_sku / named_product_or_platform /
                                        -- product_family / business_line / unclassified
    is_entity INTEGER,
    source TEXT DEFAULT 'pipeline',     -- pipeline / manual_backfill
    UNIQUE(listing_id, name)
);

-- Top-3 revenue sources per listing.
DROP TABLE IF EXISTS revenue_sources;
CREATE TABLE revenue_sources (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER REFERENCES listings(id),
    ticker TEXT REFERENCES companies(ticker),
    source_rank INTEGER,                -- 1..3
    name TEXT,                          -- segment / product line name (USD suffix stripped)
    revenue_text TEXT,                  -- raw disclosure text
    revenue_usd_millions REAL,          -- parsed numeric when disclosed
    percent REAL,                       -- share of total revenue when available
    percent_source TEXT,
    products TEXT,                      -- pipe-separated product names tied to source
    confidence TEXT,
    extraction_method TEXT,
    share_of_disclosed_pct REAL         -- computed: revenue / sum(disclosed top-3) * 100
                                        -- NOT share of total revenue; derived, not disclosed
);

-- Evidence: URLs, local cache paths, and text snippets, keyed by context.
DROP TABLE IF EXISTS evidence;
CREATE TABLE evidence (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER REFERENCES listings(id),
    ticker TEXT REFERENCES companies(ticker),
    context TEXT,                       -- revenue_source_N / manual_review / named_products ...
    kind TEXT,                          -- url / local_path / snippet
    value TEXT,
    UNIQUE(listing_id, context, kind, value)
);

-- Company-level peer relationships from NLP retrieval and human validation.
DROP TABLE IF EXISTS peers;
CREATE TABLE peers (
    id INTEGER PRIMARY KEY,
    ticker TEXT REFERENCES companies(ticker),
    peer_ticker TEXT,
    tier TEXT,                          -- core_peer / partial_peer / adjacent_ecosystem /
                                        -- broad_reference / reject
    score REAL,
    method TEXT,                        -- human_judgment / model_inferred ...
    source TEXT,                        -- nlp / human
    note TEXT,
    UNIQUE(ticker, peer_ticker, source, tier)
);

-- Product-to-product comparable matches (lane level and entity level).
DROP TABLE IF EXISTS product_matches;
CREATE TABLE product_matches (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER REFERENCES listings(id),
    ticker TEXT REFERENCES companies(ticker),
    level TEXT,                         -- lane / entity
    anchor_product TEXT,
    peer_ticker TEXT,
    peer_product TEXT,
    score REAL,
    confidence TEXT,
    tier TEXT,                          -- core_entity_peer / partial_product_peer ...
    UNIQUE(listing_id, level, anchor_product, peer_ticker, peer_product)
);

-- Company tags: technology / deployment context / customer use cases.
DROP TABLE IF EXISTS tags;
CREATE TABLE tags (
    id INTEGER PRIMARY KEY,
    ticker TEXT REFERENCES companies(ticker),
    kind TEXT,                          -- technology / deployment / use_case
    tag TEXT,
    UNIQUE(ticker, kind, tag)
);

CREATE INDEX idx_listings_ticker  ON listings(ticker);
CREATE INDEX idx_products_ticker  ON products(ticker);
CREATE INDEX idx_products_name    ON products(name);
CREATE INDEX idx_rev_ticker       ON revenue_sources(ticker);
CREATE INDEX idx_peers_ticker     ON peers(ticker);
CREATE INDEX idx_matches_ticker   ON product_matches(ticker);
CREATE INDEX idx_evidence_listing ON evidence(listing_id);
