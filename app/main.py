"""Product-Level Equity Intelligence API.

Run (from the repository root):
    uvicorn app.main:app --reload --port 8000

Interactive docs: http://127.0.0.1:8000/docs
"""

import sqlite3

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import DB_PATH, get_db
from app import quarterly_store
from app.routers import companies, graph, growth, search, subsectors, product_revenue, company_information

app = FastAPI(
    title="Product-Level Equity Intelligence API",
    version="0.1.0",
    description=(
        "Serving layer for the ICB Technology product-intelligence pipeline: "
        "768 companies, 8 subsectors, product entities, revenue sources, "
        "peer relationships, and product-to-product comparables with evidence."
    ),
)

# CORS: production frontend + local dev servers only.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://product-intel-297.netlify.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    # Netlify per-deploy preview URLs like https://<hash>--product-intel-297.netlify.app
    allow_origin_regex=r"https://[a-z0-9-]+--product-intel-297\.netlify\.app|http://(?:localhost|127\.0\.0\.1):51\d\d",
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(search.router)
app.include_router(companies.router)
app.include_router(subsectors.router)
app.include_router(graph.router)
app.include_router(growth.router)
app.include_router(product_revenue.router)
app.include_router(company_information.router)


@app.get("/quarterly-updates", tags=["meta"])
def quarterly_updates():
    header, companies, counts = quarterly_store.require_snapshot()
    return {**header, "companies": len(companies), "counts": counts, "scope": quarterly_store.SCOPE}


@app.get("/health", tags=["meta"])
def health(db: sqlite3.Connection = Depends(get_db)):
    counts = {
        t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("companies", "listings", "products", "revenue_sources",
                  "peers", "product_matches", "evidence")
    }
    return {"status": "ok", "db": str(DB_PATH), "counts": counts}
