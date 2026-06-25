"""Growth endpoints: revenue history and baseline growth forecasts.

Coverage: Technology Hardware universe (324 companies with quarterly totals,
134 with segment/product series). Forecasts are damped-trend baselines and are
labeled as such — not analyst estimates.
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db, rows_to_dicts

router = APIRouter(tags=["growth"])

DISCLAIMER = ("Baseline statistical trend (damped YoY/CAGR blend) derived from "
              "disclosed revenue history. Not investment advice, not analyst guidance.")


@router.get("/companies/{ticker}/growth")
def company_growth(
    ticker: str,
    include_history: bool = Query(False, description="attach quarterly revenue series"),
    db: sqlite3.Connection = Depends(get_db),
):
    t = ticker.upper()
    metrics = rows_to_dicts(db.execute(
        """SELECT scope, name, latest_period, latest_value, unit, yoy_pct,
                  cagr_3y_pct, forecast_next_yoy_pct, forecast_method,
                  n_periods, quality, mixed_source, low_base_flag
           FROM growth_metrics WHERE ticker = ?
           ORDER BY scope = 'company' DESC, latest_value DESC""", (t,)).fetchall())
    if not metrics:
        exists = db.execute("SELECT 1 FROM companies WHERE ticker = ?", (t,)).fetchone()
        if not exists:
            raise HTTPException(404, f"unknown ticker: {ticker}")
        return {"ticker": t, "covered": False,
                "reason": "no SEC XBRL revenue concept (us-gaap or ifrs-full) is "
                          "available for this company, so no growth metric can be "
                          "computed without fabricating data",
                "metrics": [], "disclaimer": DISCLAIMER}

    out = {"ticker": t, "covered": True, "metrics": metrics,
           "disclaimer": DISCLAIMER}
    if include_history:
        out["quarterly_revenue"] = rows_to_dicts(db.execute(
            """SELECT period_end, fiscal_year, fiscal_period, revenue, source_status
               FROM revenue_quarterly WHERE ticker = ? ORDER BY period_end""",
            (t,)).fetchall())
        out["segment_revenue"] = rows_to_dicts(db.execute(
            """SELECT name, breakdown_type, period_end, period_scope,
                      fiscal_year, amount, percent, unit
               FROM segment_revenue WHERE ticker = ? ORDER BY name, period_end""",
            (t,)).fetchall())
        # annual series for companies that disclose only annual revenue
        # (foreign IFRS 20-F filers + some recent IPOs)
        out["annual_revenue"] = rows_to_dicts(db.execute(
            """SELECT period_end, fiscal_year, revenue, unit, source_status
               FROM revenue_annual WHERE ticker = ? ORDER BY fiscal_year""",
            (t,)).fetchall())
    return out


@router.get("/growth/leaders")
def growth_leaders(
    scope: str = Query("company", pattern="^(company|segment|product|end_market)$"),
    metric: str = Query("yoy_pct", pattern="^(yoy_pct|cagr_3y_pct|forecast_next_yoy_pct)$"),
    min_quality: str = Query("fair", pattern="^(good|fair|thin)$"),
    include_low_base: bool = Query(
        False, description="include companies whose growth is a near-zero-base "
                           "effect (off by default so the ranking isn't dominated "
                           "by micro-caps going from ~$0 to a small number)"),
    limit: int = Query(20, ge=1, le=100),
    db: sqlite3.Connection = Depends(get_db),
):
    """Ranked growth screen for the explorer/galaxy view."""
    quality_in = {"good": "('good')", "fair": "('good','fair')",
                  "thin": "('good','fair','thin')"}[min_quality]
    low_base_clause = "" if include_low_base else "AND g.low_base_flag = 0"
    rows = rows_to_dicts(db.execute(
        f"""SELECT g.ticker, c.name AS company_name, g.scope, g.name,
                   g.latest_value, g.unit, g.yoy_pct, g.cagr_3y_pct,
                   g.forecast_next_yoy_pct, g.quality, g.low_base_flag
            FROM growth_metrics g
            LEFT JOIN companies c ON c.ticker = g.ticker
            WHERE g.scope = ? AND g.{metric} IS NOT NULL
              AND g.quality IN {quality_in}
              {low_base_clause}
            ORDER BY g.{metric} DESC LIMIT ?""", (scope, limit)).fetchall())
    return {"scope": scope, "metric": metric, "count": len(rows),
            "low_base_excluded": not include_low_base,
            "leaders": rows, "disclaimer": DISCLAIMER}
