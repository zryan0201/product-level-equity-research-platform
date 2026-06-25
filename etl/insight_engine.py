"""Deterministic AI-insight engine.

Composes an investor-oriented insight for every company purely from the
structured serving DB — no LLM call, zero cost, fully reproducible, and every
statement is traceable to a DB field (consistent with the project's
"no black-box chatbot" principle). An optional LLM pass
(etl.llm_enrich_insights) can rewrite the same facts more fluently; the
deterministic output is always kept as fallback.

Run: python3 -m etl.insight_engine          # builds `insights` for all companies
"""

import json
import sqlite3
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"

INSIGHTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS insights (
    ticker TEXT PRIMARY KEY REFERENCES companies(ticker),
    headline TEXT,
    summary TEXT,
    bullets TEXT,               -- JSON array of {point, basis}
    caveats TEXT,               -- JSON array of strings
    revenue_concentration REAL, -- top source % (disclosed or share-of-disclosed)
    method TEXT,                -- deterministic_v1 / llm_enriched:<model>
    generated_at TEXT
);
"""


def _fmt_cap(v):
    if not v:
        return None
    if v >= 1e12:
        return f"${v / 1e12:.1f}T"
    if v >= 1e9:
        return f"${v / 1e9:.1f}B"
    return f"${v / 1e6:.0f}M"


def _facts_for(con, ticker: str) -> dict | None:
    c = con.execute(
        """SELECT c.*, s.label AS subsector_label FROM companies c
           LEFT JOIN subsectors s ON s.code = c.primary_subsector_code
           WHERE c.ticker = ?""", (ticker,)).fetchone()
    if not c:
        return None
    rev = con.execute(
        """SELECT name, percent, share_of_disclosed_pct, confidence
           FROM revenue_sources WHERE ticker = ? AND name != ''
           GROUP BY name ORDER BY MIN(source_rank)""", (ticker,)).fetchall()
    prods = con.execute(
        """SELECT name, name_class, source FROM products
           WHERE ticker = ? AND is_entity = 1
             AND name_class IN ('specific_product','named_product_line')
           GROUP BY name ORDER BY
             CASE name_class WHEN 'specific_product' THEN 0 ELSE 1 END
           LIMIT 8""", (ticker,)).fetchall()
    n_categories = con.execute(
        """SELECT COUNT(DISTINCT name) FROM products
           WHERE ticker = ? AND is_entity = 1 AND name_class = 'product_category'""",
        (ticker,)).fetchone()[0]
    peers = con.execute(
        """SELECT peer_ticker, tier, note FROM peers
           WHERE ticker = ? AND source = 'human' AND tier IN ('core_peer','partial_peer')
           ORDER BY CASE tier WHEN 'core_peer' THEN 0 ELSE 1 END LIMIT 6""",
        (ticker,)).fetchall()
    nlp_peers = con.execute(
        """SELECT peer_ticker, tier FROM peers
           WHERE ticker = ? AND source = 'nlp' AND tier IN ('core_peer','partial_peer')
           ORDER BY score DESC LIMIT 6""", (ticker,)).fetchall()
    top_match = con.execute(
        """SELECT anchor_product, peer_ticker, peer_product, score
           FROM product_matches WHERE ticker = ? AND level = 'entity'
           ORDER BY score DESC LIMIT 3""", (ticker,)).fetchall()
    flags = con.execute(
        """SELECT COUNT(*) FROM listings
           WHERE ticker = ? AND revenue_percent_flag IS NOT NULL""",
        (ticker,)).fetchone()[0]
    return {"c": c, "rev": rev, "prods": prods, "n_categories": n_categories,
            "peers": peers, "nlp_peers": nlp_peers, "top_match": top_match,
            "pct_flagged": flags}


def compose_insight(f: dict) -> dict:
    c = f["c"]
    name, ticker = c["name"], c["ticker"]
    bullets, caveats = [], []

    # --- revenue structure
    top_pct, top_name = None, None
    for r in f["rev"]:
        pct = r["percent"] if r["percent"] is not None else r["share_of_disclosed_pct"]
        if pct is not None and (top_pct is None or pct > top_pct):
            top_pct, top_name = pct, r["name"]
    if top_pct is not None and top_name:
        basis = ("disclosed segment revenue" if any(r["percent"] is not None for r in f["rev"])
                 else "share of disclosed top-3 revenue (derived)")
        if top_pct >= 70:
            point = (f"Revenue is highly concentrated: {top_name} represents "
                     f"about {top_pct:.0f}% — performance hinges on this line.")
        elif top_pct >= 45:
            point = (f"{top_name} is the dominant revenue driver at about "
                     f"{top_pct:.0f}%, with meaningful secondary lines.")
        else:
            point = (f"Revenue is diversified; the largest source ({top_name}) "
                     f"is about {top_pct:.0f}%.")
        bullets.append({"point": point, "basis": basis})
    elif f["rev"]:
        names = ", ".join(r["name"] for r in f["rev"][:3])
        bullets.append({
            "point": f"Reported revenue sources: {names}; the company does not "
                     f"disclose a numeric split at this granularity.",
            "basis": "revenue_sources (no numeric percent disclosed)"})
        caveats.append("No numeric revenue split available — concentration unknown.")

    # --- product franchise
    branded = [p["name"] for p in f["prods"]]
    if branded:
        shown = ", ".join(branded[:5])
        bullets.append({
            "point": f"Identifiable product franchises: {shown}"
                     + (" and others." if len(branded) > 5 else "."),
            "basis": "products (specific_product / named_product_line)"})
        if any(p["source"] == "manual_backfill" for p in f["prods"]):
            caveats.append("Some flagship products were manually curated "
                           "(medium confidence) rather than filing-extracted.")
    elif f["n_categories"]:
        bullets.append({
            "point": "The business is category-driven (components/services) "
                     "rather than branded-product-driven; compare on cost, "
                     "scale and customer relationships instead of product features.",
            "basis": f"products: 0 branded vs {f['n_categories']} categories"})

    # --- competitive set
    if f["peers"]:
        core = [p["peer_ticker"] for p in f["peers"] if p["tier"] == "core_peer"]
        partial = [p["peer_ticker"] for p in f["peers"] if p["tier"] == "partial_peer"]
        seg = []
        if core:
            seg.append(f"core peers (human-validated): {', '.join(core)}")
        if partial:
            seg.append(f"partial overlaps: {', '.join(partial)}")
        bullets.append({"point": "Comparable set — " + "; ".join(seg) + ".",
                        "basis": "peers (human-validated)"})
    elif f["nlp_peers"]:
        bullets.append({
            "point": "Model-suggested comparables (not yet human-validated): "
                     + ", ".join(p["peer_ticker"] for p in f["nlp_peers"][:4]) + ".",
            "basis": "peers (nlp retrieval)"})
        caveats.append("Peer set is model-inferred only; treat as preliminary.")

    if f["top_match"]:
        m = f["top_match"][0]
        bullets.append({
            "point": f"Closest product-level matchup: {m['anchor_product']} vs "
                     f"{m['peer_ticker']} {m['peer_product']} "
                     f"(similarity {m['score']:.2f}).",
            "basis": "product_matches (entity level)"})

    # --- data quality caveats
    q = c["quality_score"]
    if q is not None and q < 60:
        caveats.append(f"Pipeline data quality score is low ({q:.0f}/100); "
                       "verify against the filing before relying on details.")
    if c["smart_review_priority"] in ("high", "critical"):
        caveats.append("This row is queued for analyst review "
                       f"(priority: {c['smart_review_priority']}).")
    if f["pct_flagged"]:
        caveats.append("Revenue percents for one of this company's listings "
                       "are internally inconsistent (sum > 110%).")

    # --- headline & summary
    cap = _fmt_cap(c["market_cap_usd"])
    sub = c["subsector_label"] or "Technology"
    if top_pct is not None and top_pct >= 70 and top_name:
        angle = f"a concentrated bet on {top_name.lower()}"
    elif branded:
        angle = f"anchored by {branded[0]}"
    elif f["n_categories"]:
        angle = "a category-scale business"
    else:
        angle = "limited product-level disclosure"
    headline = f"{name}: {sub} {'(' + cap + ')' if cap else ''} — {angle}"

    summary_bits = [b["point"] for b in bullets[:3]]
    summary = " ".join(summary_bits) if summary_bits else (
        f"{name} is covered in the {sub} universe but product-level "
        f"disclosure is limited.")

    return {
        "ticker": ticker,
        "headline": headline.strip(),
        "summary": summary,
        "bullets": json.dumps(bullets, ensure_ascii=False),
        "caveats": json.dumps(caveats, ensure_ascii=False),
        "revenue_concentration": top_pct,
        "method": "deterministic_v1",
        "generated_at": date.today().isoformat(),
    }


def generate_all(db_path: Path = DB) -> int:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.executescript(INSIGHTS_SCHEMA)
    tickers = [r[0] for r in con.execute("SELECT ticker FROM companies")]
    n = 0
    for t in tickers:
        f = _facts_for(con, t)
        if not f:
            continue
        ins = compose_insight(f)
        con.execute(
            """INSERT OR REPLACE INTO insights
               (ticker, headline, summary, bullets, caveats,
                revenue_concentration, method, generated_at)
               VALUES (:ticker,:headline,:summary,:bullets,:caveats,
                       :revenue_concentration,:method,:generated_at)""", ins)
        n += 1
    con.commit()
    con.close()
    return n


if __name__ == "__main__":
    print(f"Generated {generate_all()} insights")
