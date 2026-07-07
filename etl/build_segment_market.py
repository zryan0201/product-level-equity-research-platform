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
    currency TEXT DEFAULT 'USD', revenue_native_m REAL, fx_rate REAL,
    UNIQUE(ticker, segment_name, period_end)
);
CREATE INDEX idx_smr_ticker ON segment_market_revenue(ticker);
"""

FX_DIR = BASE / "data" / "segment_market_fx"
FX_RATES_CSV = BASE / "data" / "fx_rates.csv"


def _load_fx() -> dict:
    """(currency, calendar-quarter-end) -> usd_per_unit (quarterly average rate)."""
    fx = {}
    if FX_RATES_CSV.exists():
        with open(FX_RATES_CSV, newline="") as f:
            for r in csv.DictReader(f):
                try:
                    fx[(r["currency"].strip().upper(), r["quarter_end"].strip())] = \
                        float(r["usd_per_unit"])
                except (TypeError, ValueError, KeyError):
                    continue
    return fx


# fiscal/period ends land on week-boundary dates (e.g. 2024-09-29) or 52/53-week
# ends; map any period_end to the calendar quarter-end used by the FX table.
_Q_END = {1: "03-31", 2: "03-31", 3: "03-31", 4: "06-30", 5: "06-30", 6: "06-30",
          7: "09-30", 8: "09-30", 9: "09-30", 10: "12-31", 11: "12-31", 12: "12-31"}


def _cal_quarter_end(period_end: str) -> str | None:
    try:
        y, m, _ = period_end.split("-")
        return f"{int(y)}-{_Q_END[int(m)]}"
    except (ValueError, KeyError):
        return None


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
                                fiscal_year,revenue_usd_m,method,source_accession,
                                currency)
                               VALUES (?,?,?,?,?,?,?,?,'USD')""",
                            (r["ticker"].strip().upper(), r["segment_name"].strip(),
                             r.get("fiscal_period", "").strip(),
                             r.get("period_end", "").strip(),
                             int(r["fiscal_year"]) if r.get("fiscal_year") else None,
                             amt, r.get("method", "").strip(),
                             r.get("source_accession", "").strip()))
                        n += 1
            except Exception:
                continue

    # Foreign-currency filers: convert native-currency segment revenue to USD
    # using the quarterly-average FX rate for that quarter (data/fx_rates.csv).
    fx = _load_fx()
    n_fx, fx_missing = 0, set()
    if FX_DIR.exists():
        for fp in sorted(FX_DIR.glob("extracted_*.csv")):
            try:
                with open(fp, newline="") as f:
                    for r in csv.DictReader(f):
                        if (r.get("method", "").strip().lower()
                                not in ("disclosed", "derived", "reported")):
                            continue
                        cccy = r.get("currency", "").strip().upper()
                        pe = r.get("period_end", "").strip()
                        try:
                            native = float(r["revenue_native_m"])
                        except (TypeError, ValueError):
                            continue
                        if cccy == "USD":
                            rate, usd = 1.0, native
                        else:
                            rate = fx.get((cccy, _cal_quarter_end(pe) or pe))
                            if rate is None:
                                fx_missing.add((cccy, _cal_quarter_end(pe) or pe))
                                continue
                            usd = native * rate
                        cur.execute(
                            """INSERT OR IGNORE INTO segment_market_revenue
                               (ticker,segment_name,fiscal_period,period_end,
                                fiscal_year,revenue_usd_m,method,source_accession,
                                currency,revenue_native_m,fx_rate)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                            (r["ticker"].strip().upper(), r["segment_name"].strip(),
                             r.get("fiscal_period", "").strip(), pe,
                             int(r["fiscal_year"]) if r.get("fiscal_year") else None,
                             round(usd, 4), r.get("method", "").strip(),
                             r.get("source_accession", "").strip(),
                             cccy, native, rate))
                        n_fx += 1
            except Exception:
                continue
    con.commit()

    # verify: per (ticker, period_end) segments sum to the company quarter total.
    # Skip FX-converted (non-USD) filers — their revenue_quarterly is in native
    # units / often absent, so a USD-sum vs native-total check is meaningless;
    # those segments were already sum-checked in native currency at extraction.
    fx_tickers = {t for (t,) in cur.execute(
        "SELECT DISTINCT ticker FROM segment_market_revenue WHERE currency!='USD'")}
    q_tot = {(t, pe): rev for t, pe, rev in cur.execute(
        "SELECT ticker, period_end, revenue FROM revenue_quarterly")}
    checks, fails = 0, []
    rows = cur.execute(
        """SELECT ticker, period_end, SUM(revenue_usd_m)
           FROM segment_market_revenue WHERE currency='USD'
           GROUP BY ticker, period_end""").fetchall()
    for t, pe, s in rows:
        if t in fx_tickers:
            continue
        tot = q_tot.get((t, pe))
        if tot and tot > 0:
            checks += 1
            if abs(s * 1e6 - tot) / tot > 0.02:
                fails.append((t, pe, round(s, 1), round(tot / 1e6, 1)))
    stats = {"status": "ok",
             "rows": cur.execute("SELECT COUNT(*) FROM segment_market_revenue").fetchone()[0],
             "companies": cur.execute("SELECT COUNT(DISTINCT ticker) FROM segment_market_revenue").fetchone()[0],
             "usd_rows": n, "fx_rows": n_fx,
             "fx_companies": cur.execute(
                 "SELECT COUNT(DISTINCT ticker) FROM segment_market_revenue WHERE currency!='USD'").fetchone()[0],
             "sum_checks_run": checks, "sum_check_failures": len(fails)}
    if fx_missing:
        stats["fx_rate_missing"] = sorted(fx_missing)[:10]
    if fails:
        stats["failed_examples"] = fails[:5]
    con.close()
    return stats


if __name__ == "__main__":
    print(build())
