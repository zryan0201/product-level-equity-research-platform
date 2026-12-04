"""Growth layer: load quarterly revenue + segment/product breakdown time series
from the forecasting side-task, compute growth metrics and a baseline forecast.

Data sources (Technology Hardware forecasting package, 2026-05-20):
  - technology_hardware_5y_quarterly_total_revenue.csv  (324 tickers, 7.8k rows)
  - technology_hardware_revenue_breakdown_standardized.csv (192 tickers, 8.6k rows,
    breakdown_type in {segment, product, customer, end_market, geography})

Honesty rules:
  - Forecasts are clearly labeled baselines (damped trend), NOT analyst guidance.
  - Every metric records n_periods and a quality tier.
  - Mixed-source totals (yfinance/stockanalysis backfill) are flagged.

Run standalone:  python3 -m etl.build_growth
Also invoked from etl.build_database when the source CSVs exist.
"""

import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"
FORECAST_RELEASE = Path("forecasting/technology_hardware_quarterly_revenue_424rows_20260520/data")
FORECAST_DIR = BASE.parent / "Technology Full Pipeline" / "technology" / FORECAST_RELEASE
TOTAL_CSV = FORECAST_DIR / "technology_hardware_5y_quarterly_total_revenue.csv"
BREAKDOWN_CSV = FORECAST_DIR / "technology_hardware_revenue_breakdown_standardized.csv"

SCHEMA = """
DROP TABLE IF EXISTS revenue_quarterly;
CREATE TABLE revenue_quarterly (
    id INTEGER PRIMARY KEY,
    ticker TEXT,
    period_end TEXT,
    fiscal_year INTEGER,
    fiscal_period TEXT,
    revenue REAL,               -- as reported (USD, source unit)
    source_status TEXT,         -- reported_quarter / derived_q4... / yfinance... etc
    UNIQUE(ticker, period_end)
);
CREATE INDEX idx_rq_ticker ON revenue_quarterly(ticker);

DROP TABLE IF EXISTS segment_revenue;
CREATE TABLE segment_revenue (
    id INTEGER PRIMARY KEY,
    ticker TEXT,
    name TEXT,                  -- cleaned segment/product line name
    breakdown_type TEXT,        -- segment / product / customer / end_market / geography
    period_end TEXT,
    period_scope TEXT,          -- quarterly / annual / semiannual
    fiscal_year INTEGER,
    amount REAL,
    percent REAL,
    unit TEXT,                  -- USD / EUR / CAD / TWD (currency of amount)
    UNIQUE(ticker, name, breakdown_type, period_end, period_scope)
);
CREATE INDEX idx_sr_ticker ON segment_revenue(ticker);

DROP TABLE IF EXISTS revenue_annual;
CREATE TABLE revenue_annual (
    id INTEGER PRIMARY KEY,
    ticker TEXT,
    period_end TEXT,
    fiscal_year INTEGER,
    revenue REAL,               -- annual revenue, as reported (currency = unit)
    unit TEXT,                  -- USD / EUR / INR / ... (reporting currency)
    source_status TEXT,
    UNIQUE(ticker, fiscal_year)
);
CREATE INDEX idx_ra_ticker ON revenue_annual(ticker);

DROP TABLE IF EXISTS growth_metrics;
CREATE TABLE growth_metrics (
    id INTEGER PRIMARY KEY,
    ticker TEXT,
    scope TEXT,                 -- company / segment / product / end_market ...
    name TEXT,                  -- 'TOTAL' for company scope
    latest_period TEXT,
    latest_value REAL,          -- TTM revenue (company) or latest annual (segment)
    yoy_pct REAL,
    cagr_3y_pct REAL,
    forecast_next_yoy_pct REAL, -- baseline forecast, damped trend
    forecast_method TEXT,
    n_periods INTEGER,
    quality TEXT,               -- good / fair / thin
    mixed_source INTEGER,       -- 1 if non-SEC backfill rows are in the series
    low_base_flag INTEGER,      -- 1 if growth is off a near-zero base (prior period
                                --   < 5% of latest): the % is a base effect, not scale
    unit TEXT,                  -- currency of latest_value
    generated_at TEXT,
    UNIQUE(ticker, scope, name)
);
CREATE INDEX idx_gm_ticker ON growth_metrics(ticker);
"""


def _pct(new, old):
    if old is None or new is None or old <= 0:
        return None
    return round(100.0 * (new / old - 1.0), 1)


def _quality(n):
    return "good" if n >= 12 else "fair" if n >= 6 else "thin"


def _damped_forecast(yoy, cagr):
    """Baseline: damp last YoY toward longer-run CAGR (or halve it)."""
    if yoy is None and cagr is None:
        return None
    if yoy is None:
        return round(cagr * 0.8, 1)
    anchor = cagr if cagr is not None else yoy / 2
    return round(0.6 * yoy + 0.4 * anchor, 1)


def _isolated_spike_mask(vals: list, factor: float = 20.0) -> list:
    """Flag points that exceed `factor`x BOTH immediate neighbors — i.e. a value
    that spikes up and falls right back. These are almost always non-recurring
    items mis-tagged under a revenue concept (e.g. a one-off litigation award) or
    a single-period unit typo. First/last points are never flagged (no right/left
    neighbor), so sustained hyper-growth and a large latest quarter are safe.
    Returns a boolean list; True = drop from the trend computation. The raw value
    stays in revenue_quarterly — only the metric ignores it."""
    n = len(vals)
    flag = [False] * n
    for i in range(1, n - 1):
        cur, lo, hi = vals[i], vals[i - 1], vals[i + 1]
        if cur and lo and hi and lo > 0 and hi > 0:
            if cur / lo > factor and cur / hi > factor:
                flag[i] = True
    return flag


def company_metrics(g: pd.DataFrame) -> dict | None:
    """TTM-based growth from quarterly totals (sorted by period_end)."""
    g = g.dropna(subset=["revenue_total"]).sort_values("period_end")
    if len(g) < 5:
        return None
    # drop isolated non-recurring spikes (mis-tagged one-offs / unit typos)
    mask = _isolated_spike_mask(g["revenue_total"].to_list())
    if any(mask):
        g = g[[not m for m in mask]]
        if len(g) < 5:
            return None
    rev = g["revenue_total"].to_list()
    ttm_now = sum(rev[-4:])
    ttm_prev = sum(rev[-8:-4]) if len(rev) >= 8 else None
    yoy = _pct(ttm_now, ttm_prev)
    cagr = None
    if len(rev) >= 16:
        ttm_3y = sum(rev[-16:-12])
        if ttm_3y and ttm_3y > 0:
            cagr = round(100.0 * ((ttm_now / ttm_3y) ** (1 / 3) - 1), 1)
    return {
        "latest_period": g["period_end"].iloc[-1],
        "latest_value": round(ttm_now, 1),
        "yoy_pct": yoy,
        "cagr_3y_pct": cagr,
        "forecast_next_yoy_pct": _damped_forecast(yoy, cagr),
        "n_periods": len(g),
        "mixed_source": int((~g["revenue_total_status"]
                             .str.startswith(("reported", "derived"))).any()),
        "low_base": int(bool(ttm_prev and ttm_prev > 0
                             and ttm_now / ttm_prev > 20)),
    }


def series_metrics(g: pd.DataFrame) -> dict | None:
    """Growth for one (ticker, name, breakdown_type) series.

    Prefers annual rows; falls back to summing quarterly rows into fiscal years.
    """
    # amounts without a currency unit are unreliable (often percents); drop them,
    # then keep only the series' modal currency so growth compares like-for-like
    g = g.dropna(subset=["revenue_amount"])
    g = g[g["unit"].notna()]
    if g.empty:
        return None
    modal_unit = g["unit"].mode().iloc[0]
    g = g[g["unit"] == modal_unit]
    annual = g[g["period_scope"] == "annual"].sort_values("period_end")
    if len(annual) >= 3:
        s = annual.groupby("fiscal_year", as_index=False).last().sort_values("fiscal_year")
    else:
        q = g[g["period_scope"] == "quarterly"]
        if q.empty:
            return None
        s = (q.groupby("fiscal_year", as_index=False)
               .agg(revenue_amount=("revenue_amount", "sum"),
                    period_end=("period_end", "max"),
                    n=("revenue_amount", "size")))
        s = s[s["n"] >= 4].sort_values("fiscal_year")  # only complete years
    if len(s) < 2:
        return None
    vals = s["revenue_amount"].to_list()
    years = s["fiscal_year"].to_list()
    # unit-switch artifact guard: a >10x or <0.1x jump between consecutive
    # years almost always means the source switched units mid-series
    for prev, nxt in zip(vals, vals[1:]):
        if prev and prev > 0 and nxt and (nxt / prev > 10 or nxt / prev < 0.1):
            return None
    yoy = _pct(vals[-1], vals[-2])
    cagr = None
    if len(vals) >= 4 and vals[-4] and vals[-4] > 0:
        span = years[-1] - years[-4]
        if span > 0:
            cagr = round(100.0 * ((vals[-1] / vals[-4]) ** (1 / span) - 1), 1)
    return {
        "latest_period": str(s["period_end"].iloc[-1]),
        "latest_value": round(vals[-1], 1),
        "yoy_pct": yoy,
        "cagr_3y_pct": cagr,
        "forecast_next_yoy_pct": _damped_forecast(yoy, cagr),
        "n_periods": int(len(g)),
        "mixed_source": 0,
        "unit": modal_unit,
    }


def load_sec_extension() -> pd.DataFrame:
    """Load data/sec_ext/extracted_*.csv (SEC companyconcept frames) into the
    same shape as the forecasting totals table.

    Rows: ticker, period_end, frame (CYyyyy[Qn]), value, unit, tag.
    - quarterly frames become quarterly revenue rows
    - Q4 is derived from the annual frame when Q1-Q3 exist but Q4 doesn't
    - extracted_local.csv (deterministic script) overrides agent extractions
    """
    sec_dir = BASE / "data" / "sec_ext"
    files = sorted(sec_dir.glob("extracted_*.csv"))
    if not files:
        return pd.DataFrame()
    frames = []
    for fp in files:
        try:
            df = pd.read_csv(fp)
        except Exception:
            continue
        if df.empty or "frame" not in df.columns:
            continue
        df["_src"] = ("local" if "local" in fp.name else "agent")
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    raw = pd.concat(frames, ignore_index=True)
    raw = raw.dropna(subset=["ticker", "period_end", "frame", "value"])
    # local wins per ticker
    local_tickers = set(raw.loc[raw["_src"] == "local", "ticker"])
    raw = raw[(raw["_src"] == "local") | (~raw["ticker"].isin(local_tickers))]
    # modal unit per ticker
    raw["unit"] = raw.get("unit", "USD").fillna("USD")
    modal = raw.groupby("ticker")["unit"].agg(lambda s: s.mode().iloc[0])
    raw = raw[raw["unit"] == raw["ticker"].map(modal)]
    raw = raw.drop_duplicates(subset=["ticker", "frame"], keep="last")

    out = []
    for ticker, g in raw.groupby("ticker"):
        q = g[g["frame"].str.match(r"^CY\d{4}Q[1-4]$")]
        y = g[g["frame"].str.match(r"^CY\d{4}$")]
        have = {}
        for _, r in q.iterrows():
            year, qq = int(r["frame"][2:6]), r["frame"][6:]
            have[(year, qq)] = (r["period_end"], float(r["value"]))
        # derive missing Q4 from annual frame
        for _, r in y.iterrows():
            year = int(r["frame"][2:6])
            q123 = [have.get((year, f"Q{i}")) for i in (1, 2, 3)]
            if all(q123) and (year, "Q4") not in have:
                q4 = float(r["value"]) - sum(v for _, v in q123)
                if q4 > 0:
                    have[(year, "Q4")] = (r["period_end"], q4)
        src = g["_src"].iloc[0]
        unit = g["unit"].iloc[0]
        for (year, qq), (end, val) in have.items():
            out.append({
                "ticker": ticker, "period_end": end, "fiscal_year": year,
                "fiscal_period": qq, "revenue_total": val,
                "revenue_total_status":
                    f"reported_sec_companyconcept_{src}_{unit}"})
    return pd.DataFrame(out)


def load_annual_series() -> pd.DataFrame:
    """Annual revenue series from data/sec_ext/extracted_*.csv.

    Many companies — chiefly foreign 20-F / IFRS filers (SAP, Infosys, Grab,
    ...) and a few recent IPOs — disclose only annual revenue frames (`CY####`),
    so they never qualify for the quarterly-TTM metric. This loader captures
    those annual `CY####` frames (in the filer's reporting currency, which may
    not be USD) so an annual-basis growth metric can still be computed.

    Rows out: ticker, fiscal_year, period_end, revenue, unit.
    """
    sec_dir = BASE / "data" / "sec_ext"
    files = sorted(sec_dir.glob("extracted_*.csv"))
    if not files:
        return pd.DataFrame()
    frames = []
    for fp in files:
        try:
            df = pd.read_csv(fp)
        except Exception:
            continue
        if df.empty or "frame" not in df.columns:
            continue
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    raw = pd.concat(frames, ignore_index=True)
    raw = raw.dropna(subset=["ticker", "period_end", "frame", "value"])
    raw["unit"] = raw.get("unit", "USD").fillna("USD")
    # annual frames only
    raw = raw[raw["frame"].astype(str).str.match(r"^CY\d{4}$")]
    if raw.empty:
        return pd.DataFrame()
    # one reporting currency per ticker (the modal annual currency)
    modal = raw.groupby("ticker")["unit"].agg(lambda s: s.mode().iloc[0])
    raw = raw[raw["unit"] == raw["ticker"].map(modal)]
    raw["fiscal_year"] = raw["frame"].str[2:6].astype(int)
    raw["value"] = pd.to_numeric(raw["value"], errors="coerce")
    raw = raw.dropna(subset=["value"])
    # dedup (ticker, year): keep the largest reported value (latest restatement
    # is generally the most complete; identical frames are idempotent anyway)
    raw = (raw.sort_values("value")
              .drop_duplicates(subset=["ticker", "fiscal_year"], keep="last"))
    return raw[["ticker", "fiscal_year", "period_end", "value", "unit"]]


def annual_company_metrics(g: pd.DataFrame) -> dict | None:
    """Annual-basis growth for one ticker (annual revenue rows).

    Used only for companies that lack a quarterly-TTM metric. Coarser than the
    TTM path, so quality is capped at 'fair'.
    """
    g = g.dropna(subset=["value"]).sort_values("fiscal_year")
    g = g.drop_duplicates(subset=["fiscal_year"], keep="last")
    if len(g) < 2:
        return None
    # drop isolated non-recurring spike years (mis-tagged one-offs / unit typos)
    mask = _isolated_spike_mask(g["value"].to_list())
    if any(mask):
        g = g[[not m for m in mask]]
        if len(g) < 2:
            return None
    vals = g["value"].to_list()
    years = g["fiscal_year"].to_list()
    # unit-switch / restatement artifact guard (persistent level shift)
    for prev, nxt in zip(vals, vals[1:]):
        if prev and prev > 0 and nxt and (nxt / prev > 10 or nxt / prev < 0.1):
            return None
    yoy = _pct(vals[-1], vals[-2])
    cagr = None
    if len(vals) >= 4 and vals[-4] and vals[-4] > 0:
        span = years[-1] - years[-4]
        if span > 0:
            cagr = round(100.0 * ((vals[-1] / vals[-4]) ** (1 / span) - 1), 1)
    return {
        "latest_period": str(g["period_end"].iloc[-1]),
        "latest_value": round(vals[-1], 1),
        "yoy_pct": yoy,
        "cagr_3y_pct": cagr,
        "forecast_next_yoy_pct": _damped_forecast(yoy, cagr),
        "n_periods": len(g),
        "quality": "fair" if len(g) >= 4 else "thin",
        "unit": g["unit"].iloc[0],
        "low_base": int(bool(vals[-2] and vals[-2] > 0
                             and vals[-1] / vals[-2] > 20)),
    }


def build(db_path: Path = DB, *, forecast_dir: Path = FORECAST_DIR) -> dict:
    total_csv = forecast_dir / TOTAL_CSV.name
    breakdown_csv = forecast_dir / BREAKDOWN_CSV.name
    for csv in (total_csv, breakdown_csv):
        if not csv.is_file():
            return {"status": "skipped", "reason": f"missing {csv}"}

    totals = pd.read_csv(total_csv, dtype={"fiscal_year": "Int64"})
    totals = totals.dropna(subset=["ticker"])
    ext = load_sec_extension()
    if not ext.empty:
        # extension only adds tickers the forecasting package doesn't cover
        ext = ext[~ext["ticker"].isin(set(totals["ticker"].dropna()))]
        totals = pd.concat([totals, ext], ignore_index=True)
        print(f"SEC extension: +{ext['ticker'].nunique()} tickers, "
              f"{len(ext)} quarterly rows")
    breakdown = pd.read_csv(breakdown_csv, dtype={"fiscal_year": "Int64"})

    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    cur = con.cursor()
    today = date.today().isoformat()

    # raw series tables
    for _, r in totals.dropna(subset=["revenue_total"]).iterrows():
        cur.execute("""INSERT OR IGNORE INTO revenue_quarterly
            (ticker,period_end,fiscal_year,fiscal_period,revenue,source_status)
            VALUES (?,?,?,?,?,?)""",
                    (r.ticker, r.period_end,
                     int(r.fiscal_year) if pd.notna(r.fiscal_year) else None,
                     r.fiscal_period, r.revenue_total, r.revenue_total_status))
    for _, r in breakdown.dropna(subset=["revenue_amount"]).iterrows():
        cur.execute("""INSERT OR IGNORE INTO segment_revenue
            (ticker,name,breakdown_type,period_end,period_scope,fiscal_year,
             amount,percent,unit)
            VALUES (?,?,?,?,?,?,?,?,?)""",
                    (r.ticker, r.revenue_source_name_clean, r.breakdown_type,
                     r.period_end, r.period_scope,
                     int(r.fiscal_year) if pd.notna(r.fiscal_year) else None,
                     r.revenue_amount, r.revenue_percent,
                     r.unit if pd.notna(r.unit) else None))

    # company-level metrics
    n_company = 0
    company_ttm = {}  # ticker -> latest TTM revenue, for segment scale validation
    for ticker, g in totals.groupby("ticker"):
        m = company_metrics(g)
        if not m:
            continue
        company_ttm[ticker] = m["latest_value"]
        cur.execute("""INSERT OR REPLACE INTO growth_metrics
            (ticker,scope,name,latest_period,latest_value,yoy_pct,cagr_3y_pct,
             forecast_next_yoy_pct,forecast_method,n_periods,quality,
             mixed_source,low_base_flag,unit,generated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (ticker, "company", "TOTAL", m["latest_period"],
                     m["latest_value"], m["yoy_pct"], m["cagr_3y_pct"],
                     m["forecast_next_yoy_pct"], "damped_trend_baseline_v1",
                     m["n_periods"], _quality(m["n_periods"]),
                     m["mixed_source"], m["low_base"], "USD", today))
        n_company += 1

    # segment/product-level metrics
    n_series = 0
    for (ticker, name, btype), g in breakdown.groupby(
            ["ticker", "revenue_source_name_clean", "breakdown_type"]):
        if btype in ("customer", "geography"):
            continue  # not products/segments; skip for growth feature
        m = series_metrics(g)
        if not m:
            continue
        # scale validation: segment must be a plausible share of company TTM
        # revenue at multiplier 1 / 1e3 / 1e6 (absolute, thousands, millions).
        # Series that fit no multiplier are extraction junk (e.g. percents or
        # misaligned table cells) and are dropped.
        comp = company_ttm.get(ticker)
        v = m["latest_value"]
        if comp and comp > 0:
            mult = next((c for c in (1, 1e3, 1e6)
                         if 0.02 <= (v * c) / comp <= 1.25), None)
            if mult is None:
                continue
            if mult > 1:
                m["latest_value"] = round(v * mult, 1)
                m["unit"] = f"{m['unit']} (scaled x{int(mult)})"
        elif v < 1e7:
            continue  # no company anchor and value too small to be absolute USD
        cur.execute("""INSERT OR REPLACE INTO growth_metrics
            (ticker,scope,name,latest_period,latest_value,yoy_pct,cagr_3y_pct,
             forecast_next_yoy_pct,forecast_method,n_periods,quality,
             mixed_source,low_base_flag,unit,generated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (ticker, btype, name, m["latest_period"], m["latest_value"],
                     m["yoy_pct"], m["cagr_3y_pct"], m["forecast_next_yoy_pct"],
                     "damped_trend_baseline_v1", m["n_periods"],
                     _quality(m["n_periods"]), m["mixed_source"],
                     int(bool(m.get("yoy_pct") and m["yoy_pct"] > 1900)),
                     m["unit"], today))
        n_series += 1

    # annual-fallback company metrics: for companies that disclose only annual
    # revenue (foreign IFRS 20-F filers + a few recent IPOs) and therefore have
    # no quarterly-TTM metric. Annual rows are kept in the filer's reporting
    # currency (may be non-USD); YoY/CAGR are ratios so currency-agnostic.
    n_annual = 0
    annual = load_annual_series()
    have_company = {t for (t,) in cur.execute(
        "SELECT DISTINCT ticker FROM growth_metrics WHERE scope='company'")}
    if not annual.empty:
        for ticker, g in annual.groupby("ticker"):
            # persist the annual series regardless (useful for history view)
            for _, r in g.sort_values("fiscal_year").iterrows():
                cur.execute("""INSERT OR IGNORE INTO revenue_annual
                    (ticker,period_end,fiscal_year,revenue,unit,source_status)
                    VALUES (?,?,?,?,?,?)""",
                            (ticker, r.period_end, int(r.fiscal_year),
                             float(r.value), r.unit,
                             "reported_sec_companyconcept_annual"))
            if ticker in have_company:
                continue  # quarterly metric already exists; don't override
            m = annual_company_metrics(g)
            if not m:
                continue
            cur.execute("""INSERT OR REPLACE INTO growth_metrics
                (ticker,scope,name,latest_period,latest_value,yoy_pct,cagr_3y_pct,
                 forecast_next_yoy_pct,forecast_method,n_periods,quality,
                 mixed_source,low_base_flag,unit,generated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (ticker, "company", "TOTAL", m["latest_period"],
                         m["latest_value"], m["yoy_pct"], m["cagr_3y_pct"],
                         m["forecast_next_yoy_pct"], "annual_yoy_cagr_baseline_v1",
                         m["n_periods"], m["quality"], 0, m["low_base"],
                         m["unit"], today))
            n_annual += 1

    con.commit()
    stats = {"status": "ok", "company_metrics": n_company,
             "annual_company_metrics": n_annual,
             "series_metrics": n_series,
             "quarterly_rows": cur.execute(
                 "SELECT COUNT(*) FROM revenue_quarterly").fetchone()[0],
             "annual_rows": cur.execute(
                 "SELECT COUNT(*) FROM revenue_annual").fetchone()[0],
             "segment_rows": cur.execute(
                 "SELECT COUNT(*) FROM segment_revenue").fetchone()[0]}
    con.close()
    return stats


if __name__ == "__main__":
    print(build())
