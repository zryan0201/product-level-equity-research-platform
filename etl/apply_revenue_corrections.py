"""Apply verified SEC XBRL corrections to revenue_quarterly totals.

Some revenue_quarterly rows carry known-bad totals inherited from upstream
sources (forecasting-package CSV or agent companyconcept extractions):
  - PLXS: Plexus's FY2025 restated filings tagged quarterly XBRL facts in USD
    thousands (e.g. 982607 for $982.607M); the source ingested them verbatim,
    and Q4 rows derived as (full-dollar annual - thousands 9M) became ~4x junk.
  - KOPN: from FY2023 Kopin's us-gaap:Revenues tag holds only a small
    non-contract "other revenue" fragment; totals live under
    RevenueFromContractWithCustomerExcludingAssessedTax.
  - WEX / PCTY / PGY: the extraction preferred
    RevenueFromContractWithCustomerExcludingAssessedTax over us-gaap:Revenues,
    capturing contract-only revenue and dropping finance fees / interest on
    client funds / interest & investment income.
  - VISN: the CY2025Q1 frame was overwritten by a 2026 continuing-ops recast
    (388.1M) inconsistent with the rest of the stored series (as-reported
    2025 basis, 1112.2M).

Corrections live in data/revenue_quarterly_corrections.csv (raw USD, one row
per ticker x period_end). Every figure comes verbatim from the SEC XBRL
companyconcept API (3-month duration facts; Q4 = FY - 9M from the same
filings) and reconciles with the verified segment_market_revenue sums within
2%. Only existing rows are updated — no new quarters are inserted.

Run standalone:  python3 -m etl.apply_revenue_corrections
Wired into build_database after build_growth (which rebuilds the table) and
before build_segment_market (which runs the sum-check).
"""

import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"
CORRECTIONS_CSV = BASE / "data" / "revenue_quarterly_corrections.csv"


def apply(db_path: Path = DB) -> dict:
    if not CORRECTIONS_CSV.exists():
        return {"status": "skipped", "reason": f"missing {CORRECTIONS_CSV}"}

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    applied, unchanged, missing = 0, 0, []
    with open(CORRECTIONS_CSV, newline="") as f:
        for r in csv.DictReader(f):
            ticker = r["ticker"].strip().upper()
            period_end = r["period_end"].strip()
            try:
                revenue = float(r["revenue"])
            except (TypeError, ValueError):
                continue
            row = cur.execute(
                """SELECT revenue FROM revenue_quarterly
                   WHERE ticker = ? AND period_end = ?""",
                (ticker, period_end)).fetchone()
            if row is None:
                # update existing rows only; never insert new quarters
                missing.append((ticker, period_end))
                continue
            if row[0] is not None and abs(row[0] - revenue) < 0.5:
                unchanged += 1
                continue
            cur.execute(
                """UPDATE revenue_quarterly
                   SET revenue = ?,
                       source_status = 'corrected_sec_companyconcept'
                   WHERE ticker = ? AND period_end = ?""",
                (revenue, ticker, period_end))
            applied += 1
    con.commit()
    con.close()
    stats = {"status": "ok", "applied": applied, "already_correct": unchanged}
    if missing:
        stats["skipped_missing_rows"] = missing
    return stats


if __name__ == "__main__":
    print(apply())
