"""Product-Level Equity Intelligence API.

Run (from app_backend/):
    uvicorn app.main:app --reload --port 8000

Interactive docs: http://127.0.0.1:8000/docs
"""

import sqlite3

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import DB_PATH, get_db
from app.routers import companies, graph, growth, search, subsectors

app = FastAPI(
    title="Product-Level Equity Intelligence API",
    version="0.1.0",
    description=(
        "Serving layer for the ICB Technology product-intelligence pipeline: "
        "768 companies, 8 subsectors, product entities, revenue sources, "
        "peer relationships, and product-to-product comparables with evidence."
    ),
)

# Dev CORS: allow the Flutter web/dev client. Tighten before real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(search.router)
app.include_router(companies.router)
app.include_router(subsectors.router)
app.include_router(graph.router)
app.include_router(growth.router)


@app.get("/health", tags=["meta"])
def health(db: sqlite3.Connection = Depends(get_db)):
    counts = {
        t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("companies", "listings", "products", "revenue_sources",
                  "peers", "product_matches", "evidence")
    }
    return {"status": "ok", "db": str(DB_PATH), "counts": counts}
