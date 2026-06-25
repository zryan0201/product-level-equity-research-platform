"""Subsector endpoints: universe browsing for the Company Explorer."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db, rows_to_dicts

router = APIRouter(prefix="/subsectors", tags=["subsectors"])


@router.get("")
def list_subsectors(db: sqlite3.Connection = Depends(get_db)):
    rows = rows_to_dicts(db.execute(
        """SELECT s.*, COUNT(c.ticker) AS company_count
           FROM subsectors s
           LEFT JOIN companies c ON c.primary_subsector_code = s.code
           GROUP BY s.code ORDER BY s.code""").fetchall())
    return {"count": len(rows), "subsectors": rows}


@router.get("/{code}/companies")
def subsector_companies(
    code: str,
    sort: str = Query("market_cap", pattern="^(market_cap|quality|name)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
):
    sub = db.execute("SELECT * FROM subsectors WHERE code = ?", (code,)).fetchone()
    if not sub:
        raise HTTPException(404, f"unknown subsector: {code}")
    order = {"market_cap": "c.market_cap_usd DESC NULLS LAST",
             "quality": "c.quality_score DESC",
             "name": "c.name ASC"}[sort]
    rows = rows_to_dicts(db.execute(
        f"""SELECT c.ticker, c.name, c.market_cap_usd, c.quality_score,
                   c.fit_status, c.revenue_disclosure_level, c.product_detail_level
            FROM companies c
            JOIN listings l ON l.ticker = c.ticker AND l.subsector_code = ?
            GROUP BY c.ticker ORDER BY {order} LIMIT ? OFFSET ?""",
        (code, limit, offset)).fetchall())
    return {"subsector": dict(sub), "count": len(rows), "companies": rows}
