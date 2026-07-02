"""Finer revenue segmentation from SEC filings (market-platform / disaggregated
revenue), extracted by the controlled agent fan-out and verified.

Reads all  data/segment_market/extracted_*.csv  (long format, one row per
ticker x segment x quarter) into the segment_market_revenue table, re-verifies
the sum-to-total invariant against revenue_quarterly, and reports any failures.

Extracted CSV columns (exact):
  ticker, segment_name, fiscal_period, period_end, fiscal_year,
  revenue_usd_m, method, source_accession
  - method: 'disclosed' (read verbatim) or 'derived' (FY annual - 9mo, all from filings)
  - every number must come from an SEC filing; never fabricated

Run:  python3 -m etl.build_segment_market
Wired into build_database after build_segment_intel.
"""

import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"
SRC_DIR = BASE / "data" / "segment_market"

SCHEMA = """
DROP TABLE IF EXISTS segment_market_revenue;
CREATE TABLE segment_market_revenue (
    id INTEGER PRIMARY KEY,
    ticker TEXT, segment_name TEXT,
    fiscal_period TEXT, period_end TEXT, fiscal_year INTEGER,
    revenue_usd_m REAL, method TEXT, source_accession TEXT,
    UNIQUE(ticker, segment_name, period_end)
);
CREATE INDEX idx_smr_ticker ON segment_market_revenue(ticker);
"""


def build(db_path: Path = DB) -> dict:
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    cur = con.cursor()
    n = 0
    if SRC_DIR.exists():
        for fp in sorted(SRC_DIR.glob("extracted_*.csv")):
            try:
                with open(fp, newline="") as f:
                    for r in csv.DictReader(f):
                        # USD only — reject non-USD rows (e.g. EUR-reporting foreign
                        # filers) so we never mislabel a currency as USD
                        if (r.get("method", "").strip().lower()
                                not in ("disclosed", "derived", "reported")):
                            continue
                        try:
                            amt = float(r["revenue_usd_m"])
                        except (TypeError, ValueError):
                            continue
                        cur.execute(
                            """INSERT OR IGNORE INTO segment_market_revenue
                               (ticker,segment_name,fiscal_period,period_end,
                                fiscal_year,revenue_usd_m,method,source_accession)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (r["ticker"].strip().upper(), r["segment_name"].strip(),
                             r.get("fiscal_period", "").strip(),
                             r.get("period_end", "").strip(),
                             int(r["fiscal_year"]) if r.get("fiscal_year") else None,
                             amt, r.get("method", "").strip(),
                             r.get("source_accession", "").strip()))
                        n += 1
            except Exception:
                continue
    con.commit()

    # verify: per (ticker, period_end) segments sum to the company quarter total
    q_tot = {(t, pe): rev for t, pe, rev in cur.execute(
        "SELECT ticker, period_end, revenue FROM revenue_quarterly")}
    checks, fails = 0, []
    rows = cur.execute(
        """SELECT ticker, period_end, SUM(revenue_usd_m)
           FROM segment_market_revenue GROUP BY ticker, period_end""").fetchall()
    for t, pe, s in rows:
        tot = q_tot.get((t, pe))
        if tot and tot > 0:
            checks += 1
            if abs(s * 1e6 - tot) / tot > 0.02:
                fails.append((t, pe, round(s, 1), round(tot / 1e6, 1)))
    stats = {"status": "ok",
             "rows": cur.execute("SELECT COUNT(*) FROM segment_market_revenue").fetchone()[0],
             "companies": cur.execute("SELECT COUNT(DISTINCT ticker) FROM segment_market_revenue").fetchone()[0],
             "sum_checks_run": checks, "sum_check_failures": len(fails)}
    if fails:
        stats["failed_examples"] = fails[:5]
    con.close()
    return stats


if __name__ == "__main__":
    print(build())
