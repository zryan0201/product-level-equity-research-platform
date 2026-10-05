"""Source-checked company evidence, separate from editorial profiles and revenue estimates."""
import sqlite3
from fastapi import APIRouter, Depends
from app.db import get_db
from app import company_information_store as store
from app.revenue_store import snapshot as revenue_snapshot
from app.routers.companies import _company_or_404

router = APIRouter(tags=["company information"])


@router.get("/company-information/coverage")
def coverage():
    body, release = store.optional_snapshot()
    if body is None:return {"status":"unavailable", "companies":[], "summary":None, "release":None}
    summary = {k:v for k,v in body["summary"].items() if k != "protected_input_sha256"}
    return {"status":"available", "companies":body["coverage"], "summary":summary, "release":release}


@router.get("/companies/{ticker}/information")
def information(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    company = _company_or_404(db, ticker)
    body, release = store.optional_snapshot()
    profile = body["companies"].get(company["ticker"]) if body else None
    if profile is None:return {"status":"unavailable", "ticker":company["ticker"], "release":release}
    try:
        revenue, _ = revenue_snapshot()
        scopes = {s["scope_id"]:s for s in revenue["companies"][company["ticker"]]["named_scopes"]}
        references_available = True
    except (OSError, ValueError, KeyError, TypeError):
        scopes = {}; references_available = False
    offerings = [{**o, "reported_revenue_references":[scopes[i] for i in o["revenue_scope_ids"] if i in scopes]}
                 for o in profile["offerings"]]
    return {**profile, "offerings":offerings, "revenue_reference_release_available":references_available, "release":release}
