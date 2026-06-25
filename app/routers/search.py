"""Search endpoints: FTS5 full-text search over companies and products."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.db import get_db, rows_to_dicts

router = APIRouter(tags=["search"])


def _fts_query(q: str) -> str:
    """Escape user input into a prefix-match FTS5 query."""
    terms = [t.replace('"', "") for t in q.split() if t.strip()]
    return " ".join(f'"{t}"*' for t in terms)


@router.get("/search")
def search(
    q: str = Query(..., min_length=1, description="company, ticker, or product"),
    kind: str | None = Query(None, pattern="^(company|product)$"),
    exclude_categories: bool = Query(
        False, description="drop generic product_category results"),
    limit: int = Query(20, ge=1, le=100),
    db: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT m.kind, m.ticker, m.name, m.name_class, c.name AS company_name,
               c.primary_subsector_code, sub.label AS subsector_label,
               c.quality_score, MIN(m.rank) AS rank
        FROM (SELECT kind, ticker, name, name_class, rank
              FROM search_index WHERE search_index MATCH ? ORDER BY rank) m
        JOIN companies c ON c.ticker = m.ticker
        LEFT JOIN subsectors sub ON sub.code = c.primary_subsector_code
        WHERE 1=1
    """
    params: list = [_fts_query(q)]
    if kind:
        sql += " AND m.kind = ?"
        params.append(kind)
    if exclude_categories:
        sql += " AND m.name_class != 'product_category'"
    sql += " GROUP BY m.kind, m.ticker, m.name ORDER BY rank LIMIT ?"
    params.append(limit)

    try:
        results = rows_to_dicts(db.execute(sql, params).fetchall())
    except sqlite3.OperationalError:
        results = []

    # exact-ticker fallback/boost
    exact = db.execute(
        "SELECT 'company' AS kind, ticker, name, 'company' AS name_class, "
        "name AS company_name, primary_subsector_code, NULL AS subsector_label, "
        "quality_score, -100 AS rank "
        "FROM companies WHERE ticker = ?", (q.upper(),)).fetchone()
    if exact and not any(r["ticker"] == exact["ticker"] and r["kind"] == "company"
                         for r in results):
        results.insert(0, dict(exact))
    return {"query": q, "count": len(results), "results": results}
