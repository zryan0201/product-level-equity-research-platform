"""Apply analyst adjudications to the serving DB.

1. data/revenue_percent_adjudication.csv — resolves the 22 listings whose
   top-3 revenue percents summed past 110%. Causes found: mixed disclosure
   axes (segment vs product/service vs customer-share), parent/child double
   counting, and non-revenue metrics (EBIT %, unit volume, cost items) parsed
   as revenue shares. Excluded rows keep their original value in
   `percent_original`; `percent` becomes NULL and `adjudication` records why.

2. data/company_branding_profile.csv — marks companies whose product coverage
   is *correctly* category-level (connectors, foundry, EMS, distributors,
   IT services, data centers, licensing) or single-product platforms, so they
   stop appearing in the flagship-product gap list.

Both files are matched on stable keys (ticker + rank + name prefix), never on
auto-increment listing ids.
"""

import csv
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ADJUDICATION_CSV = BASE / "data" / "revenue_percent_adjudication.csv"
BRANDING_CSV = BASE / "data" / "company_branding_profile.csv"


def _ensure_columns(cur, table: str, columns: dict):
    have = {c[1] for c in cur.execute(f"PRAGMA table_info({table})")}
    for name, decl in columns.items():
        if name not in have:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")


def apply_revenue_adjudication(cur) -> dict:
    _ensure_columns(cur, "revenue_sources",
                    {"percent_original": "REAL", "adjudication": "TEXT"})
    stats = {"excluded_rows": 0, "unmatched": 0}
    if not ADJUDICATION_CSV.exists():
        return stats

    with open(ADJUDICATION_CSV, newline="") as f:
        for r in csv.DictReader(f):
            if r["decision"] != "exclude":
                continue
            cur.execute(
                """UPDATE revenue_sources
                   SET percent_original = COALESCE(percent_original, percent),
                       percent = NULL,
                       adjudication = ?
                   WHERE ticker = ? AND source_rank = ? AND name LIKE ?
                     AND adjudication IS NULL""",
                (f"excluded:{r['reason']}", r["ticker"],
                 int(r["source_rank"]), r["name_prefix"] + "%"))
            if cur.rowcount:
                stats["excluded_rows"] += cur.rowcount
            else:
                stats["unmatched"] += 1
                print(f"  WARN adjudication unmatched: {r['ticker']} "
                      f"rank {r['source_rank']} '{r['name_prefix']}'")
    return stats


def apply_branding_profiles(cur) -> int:
    _ensure_columns(cur, "companies",
                    {"branding_profile": "TEXT", "branding_rationale": "TEXT"})
    if not BRANDING_CSV.exists():
        return 0
    n = 0
    with open(BRANDING_CSV, newline="") as f:
        for r in csv.DictReader(f):
            cur.execute(
                """UPDATE companies SET branding_profile=?, branding_rationale=?
                   WHERE ticker = ?""",
                (r["profile"], r["rationale"], r["ticker"]))
            n += cur.rowcount
    return n


def reflag_revenue_anomalies(cur):
    """Re-derive listing flags after adjudication.

    - percent_sum_gt_110: still inconsistent (should be ~0 after adjudication)
    - percent_excluded_unreliable: every percent on the listing was excluded
    """
    cur.execute("UPDATE listings SET revenue_percent_flag = NULL")
    cur.execute("""
        UPDATE listings SET revenue_percent_flag = 'percent_sum_gt_110'
        WHERE id IN (SELECT listing_id FROM revenue_sources
                     GROUP BY listing_id HAVING SUM(percent) > 110)""")
    cur.execute("""
        UPDATE listings SET revenue_percent_flag = 'percent_excluded_unreliable'
        WHERE id IN (
            SELECT listing_id FROM revenue_sources
            GROUP BY listing_id
            HAVING COUNT(percent) = 0 AND COUNT(adjudication) > 0)""")
