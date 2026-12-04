"""Build product_intel.db from the current release wide table + frontend JSONs.

Usage (from app_backend/):
    python3 -m etl.build_database [--release-dir PATH] [--out product_intel.db]
"""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from etl.parsers import (
    parse_entity_descriptions,
    parse_float,
    parse_matches,
    parse_nlp_candidates,
    parse_revenue_millions,
    sec_edgar_url,
    split_pipe,
    strip_usd_suffix,
)

BASE = Path(__file__).resolve().parent.parent
DEFAULT_RELEASE = BASE.parent / (
    "Technology Full Pipeline/technology/outputs/current_release_20260609"
)
WIDE_CSV = "02_final_all_data_by_subsector/all_8_technology_subsectors_final_all_data_888_rows.csv"

FTS_SCHEMA = """
DROP TABLE IF EXISTS search_index;
CREATE VIRTUAL TABLE search_index USING fts5(kind, ticker, name, body, name_class);
"""

PEER_TIER_COLS = {
    "nlp": {
        "core_peer": "nlp_core_peer_tickers",
        "partial_peer": "nlp_partial_peer_tickers",
        "adjacent_ecosystem": "nlp_adjacent_ecosystem_tickers",
        "broad_reference": "nlp_broad_reference_tickers",
        "reject": "nlp_reject_tickers",
    },
    "human": {
        "core_peer": "human_core_peer_tickers",
        "partial_peer": "human_partial_peer_tickers",
        "adjacent_ecosystem": "human_adjacent_ecosystem_tickers",
        "broad_reference": "human_broad_reference_tickers",
        "reject": "human_reject_tickers",
    },
}

TAG_COLS = {
    "technology": "technology_tags",
    "deployment": "deployment_context",
    "use_case": "customer_use_cases",
}


def load_display_flags(release_dir: Path) -> dict:
    """ticker -> (active_universe_role, include_in_product_display)"""
    display = {}
    for fp in (release_dir / "03_frontend_ready_outputs").glob("*hierarchy_primary.json"):
        data = json.loads(fp.read_text())
        for c in data.get("companies", []):
            display[c["ticker"]] = (
                c.get("active_universe_role"),
                1 if str(c.get("include_in_product_display")).lower() == "true" else 0,
            )
    return display


def insert_subsectors(cur, df):
    subs = df[["effective_subsector_code", "effective_subsector_label",
               "icb_sector_code", "icb_sector_label"]].drop_duplicates()
    for _, r in subs.iterrows():
        cur.execute("INSERT OR IGNORE INTO subsectors VALUES (?,?,?,?)",
                    (r.effective_subsector_code, r.effective_subsector_label,
                     r.icb_sector_code, r.icb_sector_label))


def insert_companies(cur, df, display):
    """One row per ticker: prefer primary_subsector row, then highest quality."""
    df = df.copy()
    df["_q"] = pd.to_numeric(df["quality_score"], errors="coerce").fillna(0)
    df["_p"] = (df["comparison_scope"] == "primary_subsector").astype(int)
    primary = df.sort_values(["_p", "_q"], ascending=False).drop_duplicates("ticker")

    for _, r in primary.iterrows():
        acc, url = sec_edgar_url(parse_float(r.sec_cik), r.annual_filing_source_id)
        role, incl = display.get(r.ticker, (None, None))
        cur.execute(
            "INSERT INTO companies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (r.ticker, r.company_id, r.company_name,
             parse_float(r.market_cap_usd_approx), parse_float(r["rank"]),
             r.effective_subsector_code, r.effective_fit_status,
             parse_float(r.quality_score), r.smart_review_priority,
             r.revenue_disclosure_level, r.product_detail_level,
             parse_float(r.sec_cik), parse_float(r.sec_sic), r.sec_sic_description,
             r.annual_filing_form_type, r.annual_filing_date, acc, url,
             r.business_change_risk, r.qa_flags, role, incl))

        for kind, col in TAG_COLS.items():
            for tag in split_pipe(r[col]):
                cur.execute("INSERT OR IGNORE INTO tags (ticker,kind,tag) VALUES (?,?,?)",
                            (r.ticker, kind, tag.lower()))

        insert_peers(cur, r)


def insert_peers(cur, r):
    for source, tier_cols in PEER_TIER_COLS.items():
        for tier, col in tier_cols.items():
            for pt in split_pipe(r[col]):
                cur.execute(
                    """INSERT OR IGNORE INTO peers
                       (ticker,peer_ticker,tier,score,method,source,note)
                       VALUES (?,?,?,?,?,?,?)""",
                    (r.ticker, pt, tier, None, None, source, None))
    for t, _tier, score, method in parse_nlp_candidates(r.nlp_top_candidates):
        cur.execute("UPDATE peers SET score=?, method=? "
                    "WHERE ticker=? AND peer_ticker=? AND source='nlp'",
                    (score, method, r.ticker, t))
    for chunk in split_pipe(r.human_top_peer_notes):
        if ":" in chunk:
            t, note = chunk.split(":", 1)
            cur.execute("UPDATE peers SET note=? "
                        "WHERE ticker=? AND peer_ticker=? AND source='human'",
                        (note.strip(), r.ticker, t.strip()))


def insert_listing_row(cur, lid, r):
    cur.execute(
        """INSERT INTO listings
           (id,ticker,subsector_code,comparison_scope,product_lane,product_lane_label,
            lane_title,lane_description,quality_score,pipeline_consistency_score,
            smart_review_priority,revenue_disclosure_level,sku_revenue_disclosure_status,
            revenue_disclosure_note,llm_reasoning_status,llm_reasoning_confidence,
            llm_reasoning_summary,source_file)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (lid, r.ticker, r.effective_subsector_code, r.comparison_scope,
         r.product_lane, r.product_lane_label, r.product_name, r.product_description,
         parse_float(r.quality_score), parse_float(r.pipeline_consistency_score),
         r.smart_review_priority, r.revenue_disclosure_level,
         r.sku_revenue_disclosure_status, r.revenue_disclosure_note,
         r.llm_revenue_reasoning_result_status,
         parse_float(r.llm_revenue_reasoning_result_confidence),
         r.llm_revenue_reasoning_result_summary, r.release_source_file))


def insert_products(cur, lid, r):
    entities = split_pipe(r.product_entities)
    skus = set(split_pipe(r.product_entity_model_or_sku_names))
    platforms = set(split_pipe(r.product_entity_named_product_or_platform_names))
    families = set(split_pipe(r.product_entity_family_names))
    descs = parse_entity_descriptions(r.product_entity_one_sentence_descriptions, entities)

    seen = set()
    for e in entities:
        if e.lower() in seen:
            continue
        seen.add(e.lower())
        gran = ("model_or_sku" if e in skus
                else "named_product_or_platform" if e in platforms
                else "product_family" if e in families
                else "unclassified")
        cur.execute("""INSERT OR IGNORE INTO products
                       (listing_id,ticker,name,description,granularity,is_entity)
                       VALUES (?,?,?,?,?,1)""",
                    (lid, r.ticker, e, descs.get(e), gran))
    for np_ in split_pipe(r.named_products):
        if np_.lower() not in seen:
            seen.add(np_.lower())
            cur.execute("""INSERT OR IGNORE INTO products
                           (listing_id,ticker,name,description,granularity,is_entity)
                           VALUES (?,?,?,NULL,'business_line',0)""",
                        (lid, r.ticker, np_))


def insert_revenue_and_evidence(cur, lid, r):
    for i in (1, 2, 3):
        name = r.get(f"source_{i}_name")
        if name is None or str(name) == "nan":
            continue
        rev_text = r.get(f"source_{i}_revenue")
        cur.execute(
            """INSERT INTO revenue_sources
               (listing_id,ticker,source_rank,name,revenue_text,revenue_usd_millions,
                percent,percent_source,products,confidence,extraction_method)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (lid, r.ticker, i, strip_usd_suffix(name), rev_text,
             parse_revenue_millions(rev_text) or parse_revenue_millions(name),
             parse_float(r.get(f"source_{i}_percent")),
             r.get(f"source_{i}_percent_source"),
             r.get(f"source_{i}_products"), r.get(f"source_{i}_confidence"),
             r.get(f"source_{i}_extraction_method")))
        for p in split_pipe(r.get(f"source_{i}_evidence_paths")):
            kind = "url" if p.startswith("http") else "local_path"
            cur.execute("""INSERT OR IGNORE INTO evidence
                           (listing_id,ticker,context,kind,value) VALUES (?,?,?,?,?)""",
                        (lid, r.ticker, f"revenue_source_{i}", kind, p))
        snip = r.get(f"source_{i}_evidence_snippets")
        if snip is not None and str(snip) != "nan":
            cur.execute("""INSERT OR IGNORE INTO evidence
                           (listing_id,ticker,context,kind,value) VALUES (?,?,?,?,?)""",
                        (lid, r.ticker, f"revenue_source_{i}", "snippet", str(snip)))

    url_cols = (("manual_accuracy_source_urls", "manual_review"),
                ("manual_revenue_override_source_urls", "manual_revenue_override"),
                ("manual_fourth_audit_source_url", "fourth_audit"))
    for col, ctx in url_cols:
        for u in split_pipe(r.get(col)):
            if u.startswith("http"):
                cur.execute("""INSERT OR IGNORE INTO evidence
                               (listing_id,ticker,context,kind,value) VALUES (?,?,?,?,?)""",
                            (lid, r.ticker, ctx, "url", u))
    for p in split_pipe(r.named_product_evidence_paths):
        kind = "url" if p.startswith("http") else "local_path"
        cur.execute("""INSERT OR IGNORE INTO evidence
                       (listing_id,ticker,context,kind,value) VALUES (?,?,?,?,?)""",
                    (lid, r.ticker, "named_products", kind, p))


def insert_product_matches(cur, lid, r):
    for level, col in (("lane", "product_comparable_top_matches"),
                       ("entity", "product_entity_comparable_top_matches")):
        for anchor, pt, pp, score, conf, tier in parse_matches(r.get(col)):
            cur.execute(
                """INSERT OR IGNORE INTO product_matches
                   (listing_id,ticker,level,anchor_product,peer_ticker,peer_product,
                    score,confidence,tier) VALUES (?,?,?,?,?,?,?,?,?)""",
                (lid, r.ticker, level, anchor, pt, pp, score, conf, tier))


def classify_products(cur):
    """Assign corrected name_class to every product (see etl/product_classifier)."""
    from etl.product_classifier import classify_name

    cur.execute("ALTER TABLE products ADD COLUMN name_class TEXT")
    rows = cur.execute(
        """SELECT p.id, p.name, COALESCE(c.name,'') FROM products p
           LEFT JOIN companies c ON c.ticker = p.ticker""").fetchall()
    cur.executemany("UPDATE products SET name_class=? WHERE id=?",
                    [(classify_name(n, cn), pid) for pid, n, cn in rows])


def compute_disclosed_shares(cur):
    """Derive share_of_disclosed_pct where >=2 sources have numeric USD revenue.

    Honest derivation only: this is each source's share of the *disclosed top-3
    sum*, not of total company revenue, and is stored separately from the
    disclosed `percent`.
    """
    cur.execute("""
        WITH sums AS (
            SELECT listing_id, SUM(revenue_usd_millions) AS total,
                   COUNT(revenue_usd_millions) AS n_usd
            FROM revenue_sources
            WHERE adjudication IS NULL
            GROUP BY listing_id
            HAVING n_usd >= 2 AND total > 0
        )
        UPDATE revenue_sources AS r
        SET share_of_disclosed_pct = ROUND(100.0 * r.revenue_usd_millions /
            (SELECT total FROM sums WHERE sums.listing_id = r.listing_id), 1)
        WHERE r.revenue_usd_millions IS NOT NULL
          AND r.adjudication IS NULL
          AND r.listing_id IN (SELECT listing_id FROM sums)""")


def map_sec_evidence_urls(cur):
    """Add public EDGAR URLs for evidence rows whose local cached-filing path
    embeds an SEC accession number. Local Downloads/*.csv review files have no
    public equivalent and stay local_path."""
    import re

    rows = cur.execute("""
        SELECT e.listing_id, e.ticker, e.context, e.value, c.sec_cik
        FROM evidence e JOIN companies c ON c.ticker = e.ticker
        WHERE e.kind = 'local_path' AND c.sec_cik IS NOT NULL""").fetchall()
    acc_re = re.compile(r"(\d{18})")
    added = 0
    for listing_id, ticker, context, path, cik in rows:
        m = acc_re.search(path)
        if not m:
            continue
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{m.group(1)}"
        cur.execute("""INSERT OR IGNORE INTO evidence
                       (listing_id,ticker,context,kind,value) VALUES (?,?,?,?,?)""",
                    (listing_id, ticker, context, "url", url))
        added += cur.rowcount
    print(f"SEC evidence URLs added: {added}")


def flag_revenue_anomalies(cur):
    """Mark listings whose top-3 revenue percents sum past 110 (double counting)."""
    cur.execute("""
        UPDATE listings SET revenue_percent_flag = 'percent_sum_gt_110'
        WHERE id IN (SELECT listing_id FROM revenue_sources
                     GROUP BY listing_id HAVING SUM(percent) > 110)""")


def build_search_index(cur):
    cur.execute("""INSERT INTO search_index (kind,ticker,name,body,name_class)
        SELECT 'company', ticker, name,
               ticker || ' ' || name || ' ' || COALESCE(sec_sic_description,''),
               'company'
        FROM companies""")
    # needs_review names are extraction artifacts — keep them out of search
    cur.execute("""INSERT INTO search_index (kind,ticker,name,body,name_class)
        SELECT DISTINCT 'product', ticker, name,
               name || ' ' || COALESCE(description,''),
               COALESCE(name_class,'needs_review')
        FROM products
        WHERE is_entity=1 AND COALESCE(name_class,'') != 'needs_review'""")


def build(release_dir: Path, out_path: Path):
    """Publish a new serving database only after the entire rebuild succeeds."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".product-intel-build-", dir=out_path.parent) as staging:
        candidate = Path(staging) / out_path.name
        build_snapshot(release_dir, candidate)
        with closing(sqlite3.connect(candidate)) as con:
            integrity = con.execute("PRAGMA integrity_check").fetchone()
            if integrity != ("ok",):
                raise ValueError(f"Invalid serving snapshot: {integrity}")
        candidate.replace(out_path)
    print(f"\nPublished -> {out_path}")


def build_snapshot(release_dir: Path, out_path: Path):
    # keep_default_na=False: Nano Labs' ticker 'NA' must not become NaN
    df = pd.read_csv(release_dir / WIDE_CSV, dtype=str, keep_default_na=False)
    df = df.replace("", float("nan"))  # NaN binds as NULL in sqlite
    print(f"Loaded {len(df)} rows x {len(df.columns)} cols")

    con = sqlite3.connect(out_path)
    con.executescript((Path(__file__).parent / "schema.sql").read_text())
    try:
        con.executescript(FTS_SCHEMA)
        has_fts = True
    except sqlite3.OperationalError:
        has_fts = False
        print("WARNING: FTS5 unavailable; search_index skipped")

    cur = con.cursor()
    insert_subsectors(cur, df)
    insert_companies(cur, df, load_display_flags(release_dir))

    for idx, r in df.iterrows():
        lid = idx + 1
        insert_listing_row(cur, lid, r)
        insert_products(cur, lid, r)
        insert_revenue_and_evidence(cur, lid, r)
        insert_product_matches(cur, lid, r)

    classify_products(cur)

    from etl.apply_product_backfill import apply_backfill
    stats = apply_backfill(cur)
    print(f"Backfill (manual): {stats}")
    auto_csv = BASE / "data" / "auto_product_backfill.csv"
    if auto_csv.exists():
        print(f"Backfill (auto-crawled): {apply_backfill(cur, auto_csv)}")

    from etl.apply_adjudications import (
        apply_branding_profiles,
        apply_revenue_adjudication,
        reflag_revenue_anomalies,
    )
    print(f"Revenue adjudication: {apply_revenue_adjudication(cur)}")
    print(f"Branding profiles applied: {apply_branding_profiles(cur)}")
    compute_disclosed_shares(cur)
    map_sec_evidence_urls(cur)
    reflag_revenue_anomalies(cur)
    if has_fts:
        build_search_index(cur)
    con.commit()

    print("\nTable counts:")
    tables = ("subsectors", "companies", "listings", "products", "revenue_sources",
              "peers", "product_matches", "evidence", "tags")
    for t in tables:
        n = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:18s} {n:>8,}")
    con.close()

    from etl.insight_engine import generate_all
    print(f"Insights generated: {generate_all(out_path)}")

    from etl.build_growth import FORECAST_DIR, FORECAST_RELEASE, build as build_growth
    technology_dir = release_dir.parent.parent
    forecast_dir = (
        technology_dir / FORECAST_RELEASE
        if release_dir.parent.name == "outputs" and technology_dir.name == "technology"
        else FORECAST_DIR
    )
    growth_result = build_growth(out_path, forecast_dir=forecast_dir)
    if growth_result.get("status") == "skipped":
        raise FileNotFoundError(f"Cannot publish a complete database: {growth_result['reason']}")
    print(f"Growth layer: {growth_result}")

    from etl.apply_revenue_corrections import apply as apply_revenue_corrections
    print(f"Revenue corrections: {apply_revenue_corrections(out_path)}")

    from etl.apply_subsector_fixes import apply as apply_subsector_fixes
    print(f"Subsector fixes: {apply_subsector_fixes(out_path)}")

    from etl.build_segment_intel import build as build_segment_intel
    print(f"Segment intel: {build_segment_intel(out_path)}")

    from etl.build_segment_market import build as build_segment_market
    print(f"Segment market: {build_segment_market(out_path)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--release-dir", type=Path, default=DEFAULT_RELEASE)
    ap.add_argument("--out", type=Path, default=BASE / "product_intel.db")
    args = ap.parse_args()
    build(args.release_dir, args.out)
