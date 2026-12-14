"""Search endpoints: FTS5 full-text search over companies and products."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.company_information_store import optional_snapshot
from app.db import get_db, rows_to_dicts
from app.offering_store import optional_profiles, replace_catalog

router = APIRouter(tags=["search"])


def _fts_query(q: str) -> str:
    """Escape user input into a prefix-match FTS5 query."""
    terms = [t.replace('"', "") for t in q.split() if t.strip()]
    return " ".join(f'"{t}"*' for t in terms)


def _merge_offerings(results: list[dict], profiles: dict, query: str) -> None:
    # Mirror buildOfferings: reviewed profiles supersede machine identities.
    # A label is never a cross-company join key or evidence of equivalence.
    information, _ = optional_snapshot()
    companies = (information or {}).get("companies", {})
    terms = query.casefold().split()
    indexed = {(r["ticker"], r["name"].casefold()): r
               for r in results if r["kind"] == "product"}
    matches = {}
    for ticker in sorted(companies.keys() | profiles.keys()):
        catalog = profiles.get(ticker) or companies[ticker]
        for product in catalog["offerings"]:
            name = product["name"].casefold()
            key = (ticker, name)
            aliases = [a.casefold() for a in product.get("aliases", [])]
            title = catalog.get("company_name", "")
            names = " ".join([name, *aliases])
            haystack = f"{ticker.casefold()} {title.casefold()} {names}"
            if key not in indexed and not all(term in haystack for term in terms):
                continue
            if key in matches:
                matches[key] = None  # ambiguous within this issuer
            else:
                matches[key] = product["id"]
            exact = query.casefold() in (name, *aliases)
            if key not in indexed:
                if ticker not in profiles and not any(term in names for term in terms):
                    continue
                row = {"kind": "product", "ticker": ticker, "name": product["name"],
                       "name_class": "named_product_line", "company_name": title,
                       "primary_subsector_code": catalog.get("subsector_code"),
                       "subsector_label": catalog.get("subsector_label"),
                       "quality_score": None, "rank": -1}
                results.append(row)
                indexed[key] = row
            if exact:
                indexed[key]["rank"] = -90
            elif name.startswith(query.casefold()):
                indexed[key]["rank"] = min(indexed[key]["rank"], -50)
    for key, row in indexed.items():
        if matches.get(key):
            row["offering_id"] = matches[key]


@router.get("/search")
def search(
    q: str = Query(..., min_length=1, description="company, ticker, or product"),
    kind: str | None = Query(None, pattern="^(company|product)$"),
    exclude_categories: bool = Query(
        False, description="drop generic product_category results"),
    limit: int = Query(20, ge=1, le=100),
    db: sqlite3.Connection = Depends(get_db),
):
    query = " ".join(q.split())
    if not query:
        return {"query": q, "count": 0, "results": []}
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
    params: list = [_fts_query(query)]
    if kind:
        sql += " AND m.kind = ?"
        params.append(kind)
    if exclude_categories:
        sql += " AND m.name_class != 'product_category'"
    sql += " GROUP BY m.kind, m.ticker, m.name ORDER BY rank LIMIT ?"
    params.append(min(300, limit + 40))

    try:
        results = rows_to_dicts(db.execute(sql, params).fetchall())
    except sqlite3.OperationalError:
        results = []

    profiles = optional_profiles()
    results = [r for r in results if not (
        r["kind"] == "product" and replace_catalog(profiles.get(r["ticker"]))
    )]
    if kind != "company":
        _merge_offerings(results, profiles, query)
    for row in results:
        if row["kind"] == "company" and row["name"].casefold().startswith(query.casefold()):
            row["rank"] = -70
    if kind != "product":
        exact = db.execute(
            "SELECT 'company' AS kind, ticker, name, 'company' AS name_class, "
            "name AS company_name, primary_subsector_code, NULL AS subsector_label, "
            "quality_score, -100 AS rank FROM companies WHERE ticker = ?",
            (query.upper(),),
        ).fetchone()
        if exact:
            results = [r for r in results if not (
                r["ticker"] == exact["ticker"] and r["kind"] == "company"
            )]
            results.insert(0, dict(exact))
    results.sort(key=lambda r: r["rank"])
    results = results[:limit]
    return {"query": q, "count": len(results), "results": results}
