"""Company galaxy graph endpoint.

Returns nodes + weighted edges for force-directed visualization:
  - nodes: companies (size = market cap, color = subsector, halo = growth)
  - edges: relationship strength combining
      * peer relationships (human-validated > nlp; tier-weighted)
      * product-to-product comparable matches (count + score aggregated)

Modes:
  GET /graph?ticker=NVDA&depth=1     ego galaxy around one company
  GET /graph?subsector=10102010      one subsector's cluster
  GET /graph?top=50                  the N largest companies by market cap
  GET /graph                         whole-universe top edges (capped)
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db
from app.comparison_library import require_comparison_policy
from app.offering_store import quarantine_legacy

router = APIRouter(tags=["graph"])

TIER_WEIGHT = {"core_peer": 1.0, "partial_peer": 0.65,
               "adjacent_ecosystem": 0.35, "broad_reference": 0.15}
SOURCE_FACTOR = {"human": 1.0, "nlp": 0.8}

EDGE_SQL = """
WITH peer_edges AS (
    SELECT CASE WHEN ticker < peer_ticker THEN ticker ELSE peer_ticker END AS a,
           CASE WHEN ticker < peer_ticker THEN peer_ticker ELSE ticker END AS b,
           MAX(CASE tier WHEN 'core_peer' THEN 1.0 WHEN 'partial_peer' THEN 0.65
                         WHEN 'adjacent_ecosystem' THEN 0.35 ELSE 0.15 END *
               CASE source WHEN 'human' THEN 1.0 ELSE 0.8 END) AS peer_strength,
           MAX(CASE WHEN source = 'human' THEN 1 ELSE 0 END) AS human_validated
    FROM peers WHERE tier != 'reject'
    GROUP BY a, b
),
match_edges AS (
    SELECT CASE WHEN ticker < peer_ticker THEN ticker ELSE peer_ticker END AS a,
           CASE WHEN ticker < peer_ticker THEN peer_ticker ELSE ticker END AS b,
           COUNT(*) AS match_count,
           MAX(score) AS top_match_score
    FROM product_matches
    WHERE level = 'entity' AND score >= 0.8 AND peer_ticker IS NOT NULL
    GROUP BY a, b
)
SELECT COALESCE(p.a, m.a) AS a, COALESCE(p.b, m.b) AS b,
       COALESCE(p.peer_strength, 0) AS peer_strength,
       COALESCE(p.human_validated, 0) AS human_validated,
       COALESCE(m.match_count, 0) AS match_count,
       COALESCE(m.top_match_score, 0) AS top_match_score,
       ROUND(MIN(1.0,
           MAX(COALESCE(p.peer_strength, 0),
               COALESCE(m.top_match_score, 0) * 0.6)
           + MIN(COALESCE(m.match_count, 0), 10) * 0.04), 3) AS strength
FROM peer_edges p
FULL OUTER JOIN match_edges m ON m.a = p.a AND m.b = p.b
"""

NODE_SQL = """
SELECT c.ticker, c.name, c.market_cap_usd, c.primary_subsector_code,
       s.label AS subsector_label, c.quality_score, c.branding_profile,
       g.yoy_pct AS revenue_yoy_pct, g.forecast_next_yoy_pct
FROM companies c
LEFT JOIN subsectors s ON s.code = c.primary_subsector_code
LEFT JOIN growth_metrics g ON g.ticker = c.ticker AND g.scope = 'company'
WHERE c.ticker IN ({placeholders})
"""


def _all_edges(db) -> list[dict]:
    try:
        rows = db.execute(EDGE_SQL).fetchall()
    except sqlite3.OperationalError:
        # SQLite < 3.39 lacks FULL OUTER JOIN; emulate with UNION of LEFT JOINs
        left = EDGE_SQL.replace("FULL OUTER JOIN", "LEFT JOIN")
        right = """
        SELECT m.a, m.b, 0, 0, m.match_count, m.top_match_score,
               ROUND(MIN(1.0, m.top_match_score * 0.6
                     + MIN(m.match_count, 10) * 0.04), 3)
        FROM (SELECT CASE WHEN ticker < peer_ticker THEN ticker ELSE peer_ticker END AS a,
                     CASE WHEN ticker < peer_ticker THEN peer_ticker ELSE ticker END AS b,
                     COUNT(*) AS match_count, MAX(score) AS top_match_score
              FROM product_matches
              WHERE level = 'entity' AND score >= 0.8 AND peer_ticker IS NOT NULL
              GROUP BY a, b) m
        WHERE NOT EXISTS (
            SELECT 1 FROM peers p WHERE p.tier != 'reject' AND
              ((p.ticker = m.a AND p.peer_ticker = m.b) OR
               (p.ticker = m.b AND p.peer_ticker = m.a)))
        """
        rows = db.execute(left + " UNION ALL " + right).fetchall()
    return [{"source": r[0], "target": r[1], "peer_strength": r[2],
             "human_validated": bool(r[3]), "match_count": r[4],
             "top_match_score": r[5], "strength": r[6]} for r in rows]


def _nodes_for(db, tickers: set[str]) -> list[dict]:
    if not tickers:
        return []
    ph = ",".join("?" * len(tickers))
    rows = db.execute(NODE_SQL.format(placeholders=ph), list(tickers)).fetchall()
    return [dict(r) for r in rows]


@router.get("/graph")
def galaxy_graph(
    ticker: str | None = Query(None, description="ego graph around this company"),
    depth: int = Query(1, ge=1, le=2),
    subsector: str | None = Query(None, description="ICB subsector code cluster"),
    top: int | None = Query(None, ge=5, le=300,
                            description="the N largest companies by market cap"),
    min_strength: float = Query(0.3, ge=0, le=1),
    max_edges: int = Query(400, ge=10, le=2000),
    db: sqlite3.Connection = Depends(get_db),
):
    profiles, _ = require_comparison_policy()
    curated = {ticker for ticker, profile in profiles.items() if quarantine_legacy(profile)}
    # Reviewed function-level relationships have no calibrated graph strength.
    edges = [e for e in _all_edges(db) if e["strength"] >= min_strength
             and e["source"] not in curated and e["target"] not in curated]
    force_nodes: set[str] = set()  # nodes to include even if they have no kept edge

    if ticker:
        t = ticker.upper()
        if not db.execute("SELECT 1 FROM companies WHERE ticker = ?", (t,)).fetchone():
            raise HTTPException(404, f"unknown ticker: {ticker}")
        keep = {t}
        for _ in range(depth):
            frontier = {e["target"] for e in edges if e["source"] in keep} | \
                       {e["source"] for e in edges if e["target"] in keep}
            keep |= frontier
        edges = [e for e in edges if e["source"] in keep and e["target"] in keep]
        center = t
    elif subsector:
        tickers = {r[0] for r in db.execute(
            "SELECT ticker FROM listings WHERE subsector_code = ?", (subsector,))}
        if not tickers:
            raise HTTPException(404, f"unknown subsector: {subsector}")
        edges = [e for e in edges
                 if e["source"] in tickers and e["target"] in tickers]
        center = None
    elif top:
        rows = db.execute(
            """SELECT ticker FROM companies WHERE market_cap_usd IS NOT NULL
               ORDER BY market_cap_usd DESC LIMIT ?""", (top,)).fetchall()
        tickers = {r[0] for r in rows}
        edges = [e for e in edges
                 if e["source"] in tickers and e["target"] in tickers]
        force_nodes = tickers  # show all N largest, even unconnected ones
        center = None
    else:
        center = None

    edges.sort(key=lambda e: e["strength"], reverse=True)
    edges = edges[:max_edges]
    nodes = _nodes_for(db, {e["source"] for e in edges} |
                           {e["target"] for e in edges} |
                           force_nodes |
                           ({center} if center else set()))
    return {"center": center, "node_count": len(nodes),
            "edge_count": len(edges), "nodes": nodes, "edges": edges,
            "legend": {
                "edge_strength": "max(peer tier weight, 0.6*top product-match "
                                 "score) + 0.04*min(match_count,10), capped at 1",
                "node_size_hint": "market_cap_usd",
                "node_color_hint": "primary_subsector_code",
                "node_halo_hint": "revenue_yoy_pct (growth layer, where covered)",
                "offering_profile_policy": "Legacy scored edges for curated offering profiles are quarantined; function-level comparisons remain on company pages.",
            }}
