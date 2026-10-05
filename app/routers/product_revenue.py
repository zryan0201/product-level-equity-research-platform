"""Source-backed product revenue and explicit missingness for the full universe."""

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.revenue_store import snapshot
from app.offering_store import enrich_revenue
from app.routers.companies import _company_or_404

router = APIRouter(tags=["product-revenue"])


def available_snapshot():
    try:
        return enrich_revenue(*snapshot())
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(503, "Verified product revenue snapshot unavailable; existing company data remains available") from None


@router.get("/product-revenue/coverage")
def product_revenue_coverage():
    body, metadata = available_snapshot()
    rows = body["coverage"]
    return {"release": metadata, "count": len(rows), "companies": rows,
            "summary": {"named_revenue_companies": sum(r["status"] == "named_revenue_available" for r in rows),
                        "broader_revenue_only_companies": sum(r["status"] == "broader_revenue_only" for r in rows),
                        "unresolved_companies": sum(r["status"] == "no_verified_revenue_evidence" for r in rows)}}


@router.get("/companies/{ticker}/product-revenue")
def company_product_revenue(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    company = _company_or_404(db, ticker)
    body, metadata = available_snapshot()
    row = body["companies"].get(company["ticker"])
    if row is None:
        raise HTTPException(503, "Company is not included in the current revenue snapshot")
    return {**row, "release": metadata}
