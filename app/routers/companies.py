"""Company endpoints: profile, products, revenue, peers, comparables, evidence."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db, rows_to_dicts
from app import offering_store

router = APIRouter(prefix="/companies", tags=["companies"])


def _canonical_listing_id(listings: list[dict], revenue: list[dict]) -> int | None:
    """Pick the single listing whose revenue segments represent the company.

    A company can appear in several listings (a primary subsector lane plus
    "adjacent" review lanes); each carries its own revenue-source set, which
    otherwise shows up as duplicated / conflicting segments. We keep exactly one:
      1. prefer comparison_scope == 'primary_subsector'
      2. prefer a set whose disclosed percentages sum closest to 100%
      3. then higher quality_score, then higher pipeline_consistency, then id
    """
    if not listings:
        return None
    sums: dict[int, float] = {}
    for r in revenue:
        if r.get("percent") is not None:
            sums[r["listing_id"]] = sums.get(r["listing_id"], 0.0) + r["percent"]

    def key(l: dict):
        lid = l["id"]
        has_pct = lid in sums
        return (
            0 if l.get("comparison_scope") == "primary_subsector" else 1,
            0 if has_pct else 1,
            abs(100.0 - sums[lid]) if has_pct else 1e9,
            -(l.get("quality_score") or 0),
            -(l.get("pipeline_consistency_score") or 0),
            lid,
        )

    return sorted(listings, key=key)[0]["id"]


def _company_or_404(db, ticker: str) -> dict:
    row = db.execute(
        """SELECT c.*, s.label AS subsector_label, s.sector_code, s.sector_label
           FROM companies c
           LEFT JOIN subsectors s ON s.code = c.primary_subsector_code
           WHERE c.ticker = ?""", (ticker.upper(),)).fetchone()
    if not row:
        raise HTTPException(404, f"unknown ticker: {ticker}")
    return dict(row)


@router.get("/{ticker}/comparison-library")
def company_comparison_library(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    from app import company_information_store
    from app.comparison_library import build_library

    company = _company_or_404(db, ticker)
    try:
        profiles, release = offering_store.snapshot()
        if not release:
            raise ValueError("Missing comparison serving policy")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Comparison policy unavailable; legacy status cannot be safely resolved") from exc
    information, info_release = company_information_store.optional_snapshot()
    return build_library(db, company["ticker"], profiles.get(company["ticker"]),
        information["companies"].get(company["ticker"]) if information else None,
        {"offering_profiles": release, "company_information": info_release},
        [] if information else ["machine_identity_evidence"])


@router.get("/{ticker}")
def company_profile(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    """Full profile: company + lanes + revenue sources + tags. Backs the company page."""
    company = _company_or_404(db, ticker)
    t = company["ticker"]
    listings = rows_to_dicts(db.execute(
        """SELECT l.*, s.label AS subsector_label
           FROM listings l LEFT JOIN subsectors s ON s.code = l.subsector_code
           WHERE l.ticker = ? ORDER BY l.comparison_scope = 'primary_subsector' DESC""",
        (t,)).fetchall())
    revenue = rows_to_dicts(db.execute(
        """SELECT * FROM revenue_sources WHERE ticker = ?
           ORDER BY listing_id, source_rank""", (t,)).fetchall())
    # collapse to one canonical listing so revenue segments aren't duplicated
    # across a company's primary + adjacent lanes, then drop any repeated names.
    canonical = _canonical_listing_id(listings, revenue)
    if canonical is not None:
        revenue = [r for r in revenue if r["listing_id"] == canonical]
    _seen: set = set()
    revenue = [r for r in revenue
               if not (r["name"] in _seen or _seen.add(r["name"]))]
    # Prefer the finer SEC market-platform breakdown when we've extracted it
    # (e.g. NVDA -> Data Center / Gaming / Pro Viz / Automotive / OEM). TTM of the
    # latest 4 quarters per segment. Falls back to the segment-reporting revenue.
    market, market_basis, market_currency = _market_breakdown(db, t)
    breakdown_source = "segment_reporting"
    breakdown_currency = "USD"
    if market and len(market) >= 2:
        revenue = market
        breakdown_source = ("market_platform" if market_basis == "ttm"
                            else "market_platform_latest_quarter")
        breakdown_currency = market_currency or "USD"
    tags = rows_to_dicts(db.execute(
        "SELECT kind, tag FROM tags WHERE ticker = ?", (t,)).fetchall())
    counts = db.execute(
        """SELECT
             (SELECT COUNT(*) FROM products WHERE ticker = ?) AS products,
             (SELECT COUNT(*) FROM peers WHERE ticker = ?) AS peers,
             (SELECT COUNT(*) FROM product_matches WHERE ticker = ?) AS product_matches""",
        (t, t, t)).fetchone()
    counts=dict(counts)
    curated=offering_store.profile_for(t)
    if offering_store.replace_catalog(curated):
        counts.update(products=len(curated["offerings"]),peers=0,product_matches=0)
    elif curated:
        existing=rows_to_dicts(db.execute("SELECT name FROM products WHERE ticker = ?", (t,)).fetchall())
        counts["products"]+=len(offering_store.merge_products(existing, offering_store.product_rows(curated), curated))-len(existing)
    return {"company": company, "listings": listings, "revenue_sources": revenue,
            "canonical_listing_id": canonical, "revenue_breakdown_source": breakdown_source,
            "revenue_breakdown_currency": breakdown_currency,
            "tags": tags, "counts": counts}


def _market_breakdown(db, ticker: str) -> tuple[list[dict] | None, str | None]:
    """Finer revenue breakdown from segment_market_revenue, shaped like
    revenue_sources so the company page renders it as-is.

    Basis: TTM (latest 4 quarters) when we have them; otherwise the latest
    disclosed quarter alone (honestly labeled) — sparse filers (new issuers,
    Q1/Q4-only disclosures) shouldn't lose their SEC breakdown entirely."""
    rows = db.execute(
        """SELECT segment_name, period_end, revenue_usd_m, currency
           FROM segment_market_revenue WHERE ticker = ?""", (ticker,)).fetchall()
    if not rows:
        return None, None, None
    currency = next((r[3] for r in rows if r[3]), "USD")
    periods = sorted({r[1] for r in rows}, reverse=True)[:4]
    if len(periods) == 4:
        basis, pset = "ttm", set(periods)
    else:
        basis, pset = "latest_quarter", {periods[0]}
    seg: dict[str, float] = {}
    for name, pe, amt, _cur in rows:
        nl = (name or "").lower()
        if "elimin" in nl or "intersegment" in nl or "reconcil" in nl:
            continue  # reconciling lines aren't displayable revenue segments
        if pe in pset and amt is not None and amt > 0:
            seg[name] = seg.get(name, 0.0) + amt
    total = sum(seg.values())
    if total <= 0 or len(seg) < 2:
        return None, None, None
    out = []
    fx = currency != "USD"
    conf = ("sec_disclosed_fx_converted" if fx else
            "sec_disclosed_ttm" if basis == "ttm" else "sec_disclosed_latest_quarter")
    for i, (name, amt) in enumerate(sorted(seg.items(), key=lambda x: -x[1])):
        out.append({"id": -(i + 1), "listing_id": None, "name": name,
                    "revenue_text": None, "revenue_usd_millions": round(amt, 1),
                    "percent": round(100.0 * amt / total, 1), "products": None,
                    "confidence": conf, "share_of_disclosed_pct": None})
    return out, basis, currency


@router.get("/{ticker}/products")
def company_products(
    ticker: str,
    granularity: str | None = None,
    name_class: str | None = Query(
        None, pattern="^(specific_product|named_product_line|product_category|needs_review)$",
        description="corrected classification; use specific_product|named_product_line "
                    "to exclude generic categories"),
    entities_only: bool = Query(True),
    db: sqlite3.Connection = Depends(get_db),
):
    """Product list for the product map / product detail pages.

    Deduplicated by product name across cross-lane listings.
    """
    company = _company_or_404(db, ticker)
    curated = offering_store.profile_for(company["ticker"])
    if offering_store.replace_catalog(curated):
        products = offering_store.product_rows(curated)
        if not entities_only:
            products = list(products)
        if granularity:
            products = [p for p in products if p["granularity"] == granularity]
        if name_class:
            products = [p for p in products if p["name_class"] == name_class]
        return {"ticker":company["ticker"],"count":len(products),"products":products}
    sql = """SELECT p.name, p.name_class, p.granularity, p.is_entity, p.source,
                    MAX(p.description) AS description,
                    GROUP_CONCAT(DISTINCT l.product_lane_label) AS lanes
             FROM products p JOIN listings l ON l.id = p.listing_id
             WHERE p.ticker = ?"""
    params: list = [company["ticker"]]
    if entities_only:
        sql += " AND p.is_entity = 1"
    if granularity:
        sql += " AND p.granularity = ?"
        params.append(granularity)
    if name_class:
        sql += " AND p.name_class = ?"
        params.append(name_class)
    sql += """ GROUP BY p.name, p.name_class, p.granularity, p.is_entity, p.source
               ORDER BY CASE p.name_class
                 WHEN 'specific_product' THEN 0
                 WHEN 'named_product_line' THEN 1
                 WHEN 'product_category' THEN 2 ELSE 3 END, p.name"""
    products = rows_to_dicts(db.execute(sql, params).fetchall())
    if curated:
        additions = [p for p in offering_store.product_rows(curated)
                     if (not granularity or p["granularity"] == granularity)
                     and (not name_class or p["name_class"] == name_class)]
        products = offering_store.merge_products(products, additions, curated)
    return {"ticker": company["ticker"], "count": len(products), "products": products}


@router.get("/{ticker}/peers")
def company_peers(
    ticker: str,
    source: str | None = Query(None, pattern="^(nlp|human)$"),
    db: sqlite3.Connection = Depends(get_db),
):
    """Peer companies; human-validated rows carry analyst notes."""
    company = _company_or_404(db, ticker)
    if offering_store.quarantine_legacy(offering_store.profile_for(company["ticker"])):
        return {"ticker":company["ticker"],"count":0,"peers":[],
                "status":"legacy_candidates_quarantined_use_offering_functional_comparables"}
    sql = """SELECT p.peer_ticker, p.tier, p.score, p.method, p.source, p.note,
                    c.name AS peer_name, c.market_cap_usd, c.quality_score
             FROM peers p LEFT JOIN companies c ON c.ticker = p.peer_ticker
             WHERE p.ticker = ? AND p.tier != 'reject'"""
    params: list = [company["ticker"]]
    if source:
        sql += " AND p.source = ?"
        params.append(source)
    sql += """ ORDER BY CASE p.tier WHEN 'core_peer' THEN 0 WHEN 'partial_peer' THEN 1
               WHEN 'adjacent_ecosystem' THEN 2 ELSE 3 END,
               p.source = 'human' DESC, p.score DESC"""
    peers = rows_to_dicts(db.execute(sql, params).fetchall())
    return {"ticker": company["ticker"], "count": len(peers), "peers": peers}


@router.get("/{ticker}/comparables")
def company_comparables(
    ticker: str,
    level: str | None = Query(None, pattern="^(lane|entity)$"),
    min_score: float = Query(0.0, ge=0, le=1),
    db: sqlite3.Connection = Depends(get_db),
):
    """Product-to-product comparable matches across companies."""
    company = _company_or_404(db, ticker)
    if offering_store.quarantine_legacy(offering_store.profile_for(company["ticker"])):
        return {"ticker":company["ticker"],"count":0,"matches":[],
                "status":"legacy_candidates_quarantined_use_offering_functional_comparables"}
    sql = """SELECT m.level, m.anchor_product, m.peer_ticker, m.peer_product,
                    m.score, m.confidence, m.tier, m.description, c.name AS peer_name,
                    c.market_cap_usd AS peer_market_cap,
                    c.primary_subsector_code AS peer_subsector_code,
                    s.label AS peer_subsector_label
             FROM product_matches m
             LEFT JOIN companies c ON c.ticker = m.peer_ticker
             LEFT JOIN subsectors s ON s.code = c.primary_subsector_code
             WHERE m.ticker = ? AND m.score >= ?
               AND m.anchor_product NOT LIKE '%General Review%'
               AND m.peer_product NOT LIKE '%General Review%'"""
    params: list = [company["ticker"], min_score]
    if level:
        sql += " AND m.level = ?"
        params.append(level)
    sql += " ORDER BY m.score DESC"
    matches = rows_to_dicts(db.execute(sql, params).fetchall())
    return {"ticker": company["ticker"], "count": len(matches), "matches": matches}


@router.get("/{ticker}/segments")
def company_segments(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    """Per-segment quarterly revenue series (from segment_quarterly).

    Powers the per-segment forecast chart. Series are revenue-share allocations
    of the company's disclosed quarterly total (method='allocated') unless the
    filing disclosed the segment quarterly directly.
    """
    company = _company_or_404(db, ticker)
    rows = rows_to_dicts(db.execute(
        """SELECT segment_name, breakdown_type, period_end, fiscal_year, amount, unit, method
           FROM segment_quarterly WHERE ticker = ? ORDER BY segment_name, period_end""",
        (company["ticker"],)).fetchall())
    segs: dict = {}
    for r in rows:
        s = segs.setdefault(r["segment_name"], {
            "name": r["segment_name"], "breakdown_type": r["breakdown_type"],
            "unit": r["unit"], "method": r["method"], "quarterly": []})
        s["quarterly"].append({"period_end": r["period_end"], "revenue": r["amount"]})
    if not segs:
        # Fall back to the SEC-extracted market/segment quarterly series
        # (segment_market_revenue, USD millions, disclosed or Q4-derived).
        for r in rows_to_dicts(db.execute(
                """SELECT segment_name, period_end, revenue_usd_m, method,
                          source_accession, currency, revenue_native_m, fx_rate
                   FROM segment_market_revenue WHERE ticker = ?
                   ORDER BY segment_name, period_end""",
                (company["ticker"],)).fetchall()):
            nl = (r["segment_name"] or "").lower()
            if "elimin" in nl or "intersegment" in nl or "reconcil" in nl:
                continue
            s = segs.setdefault(r["segment_name"], {
                "name": r["segment_name"], "breakdown_type": "market_platform",
                "unit": "usd_millions", "method": r["method"],
                "currency": r["currency"] or "USD", "quarterly": []})
            pt = {"period_end": r["period_end"], "revenue": r["revenue_usd_m"],
                  "method": r["method"], "source_accession": r["source_accession"]}
            if (r["currency"] or "USD") != "USD":
                pt["revenue_native_m"] = r["revenue_native_m"]
                pt["currency"] = r["currency"]
                pt["fx_rate"] = r["fx_rate"]
            s["quarterly"].append(pt)
    return {"ticker": company["ticker"], "count": len(segs),
            "segments": list(segs.values())}


@router.get("/{ticker}/insight")
def company_insight(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    """AI insight card: deterministic by default, LLM-enriched when available.

    Every bullet carries a `basis` pointing at the DB field it derives from.
    """
    import json as _json

    company = _company_or_404(db, ticker)
    curated = offering_store.profile_for(company["ticker"])
    if curated:
        return offering_store.insight(curated)
    row = db.execute("SELECT * FROM insights WHERE ticker = ?",
                     (company["ticker"],)).fetchone()
    if not row:
        raise HTTPException(404, f"no insight generated for {ticker}")
    r = dict(row)
    r["bullets"] = _json.loads(r["bullets"] or "[]")
    r["caveats"] = _json.loads(r["caveats"] or "[]")
    return r


@router.get("/{ticker}/offerings")
def company_offerings(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    company = _company_or_404(db,ticker)
    try:
        profiles,release=offering_store.snapshot()
    except (OSError,ValueError,KeyError,TypeError):
        raise HTTPException(503,"Offering evidence is temporarily unavailable") from None
    profile=profiles.get(company["ticker"])
    if profile is None:return {"ticker":company["ticker"],"status":"not_curated","offerings":[]}
    return {**profile,"status":"available","release":release}


@router.get("/{ticker}/filing-highlights")
def company_filing_highlights(ticker: str, db: sqlite3.Connection = Depends(get_db)):
    from app import filing_highlights, revenue_store
    company = _company_or_404(db, ticker)
    try:
        body, release = revenue_store.snapshot()
        profiles, offering_release = offering_store.snapshot()
        source = body["companies"].get(company["ticker"])
        if source is None:
            source = {"ticker": company["ticker"], "company_name": company["name"],
                      "named_scopes": [], "reported_context": [], "verified_product_count": 0}
        return filing_highlights.build(source, profiles.get(company["ticker"]),
                                       release={"revenue": release, "offerings": offering_release})
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Filing highlight evidence is temporarily unavailable") from None


@router.get("/{ticker}/evidence")
def company_evidence(
    ticker: str,
    context: str | None = None,
    db: sqlite3.Connection = Depends(get_db),
):
    """Evidence items (urls / cached filing paths / snippets) for the evidence viewer."""
    company = _company_or_404(db, ticker)
    sql = """SELECT e.listing_id, e.context, e.kind, e.value, l.product_lane_label
             FROM evidence e JOIN listings l ON l.id = e.listing_id
             WHERE e.ticker = ?"""
    params: list = [company["ticker"]]
    if context:
        sql += " AND e.context = ?"
        params.append(context)
    sql += " ORDER BY e.listing_id, e.context, e.kind"
    items = rows_to_dicts(db.execute(sql, params).fetchall())
    return {"ticker": company["ticker"], "count": len(items),
            "sec_filing_url": company.get("sec_filing_url"), "evidence": items}
