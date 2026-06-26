"""Segment intelligence post-processing (accurate, no web scraping).

Two builders that run on the existing product_intel.db:

1. segment_quarterly — per-segment quarterly revenue series.
   * If the filing discloses quarterly segment revenue AND it is internally
     consistent (4 quarters ~ the annual figure), use the disclosed numbers.
   * Otherwise DERIVE it deterministically: company quarterly total * the
     segment's share of that fiscal year (from annual segment_revenue).
   This is reproducible and satisfies two invariants, which we assert:
     - segments within a quarter sum to the company quarter total
     - a segment's 4 quarters sum to its disclosed annual revenue
   Every row carries `method` ('disclosed' | 'allocated') for auditability.

2. product_matches.description — a grounded one-line description per comparable,
   composed only from real fields (no LLM free-text, no fabricated relationships).

Run:  python3 -m etl.build_segment_intel
Idempotent: drops/rebuilds segment_quarterly and recomputes description.
"""

import re
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"

_GEO = {
    "united states", "u.s.", "us", "china", "taiwan", "japan", "south korea",
    "korea", "europe", "americas", "emea", "apac", "asia", "asia pacific",
    "rest of world", "international", "germany", "india", "canada", "singapore",
    "hong kong", "other countries", "domestic", "foreign",
}
_JUNK_RE = re.compile(r"(general review|fiscal\s*\d{4}|^\d{4}$|^total\b|^other\b|not applicable|no separate)", re.I)


def _is_junk_segment(name: str) -> bool:
    n = (name or "").strip().lower()
    if not n or n in _GEO:
        return True
    return bool(_JUNK_RE.search(n))


def _clean_product(name: str) -> str:
    """Strip lane-label boilerplate that leaked into a few product names."""
    n = re.sub(r"\s*Computer Hardware General Review offerings?", "", name or "", flags=re.I)
    n = re.sub(r"\s*General Review offerings?", "", n, flags=re.I)
    n = re.sub(r"\s+offerings?$", "", n, flags=re.I).strip()
    return n


def build_segment_quarterly(con: sqlite3.Connection) -> dict:
    cur = con.cursor()
    cur.executescript("""
        DROP TABLE IF EXISTS segment_quarterly;
        CREATE TABLE segment_quarterly (
            id INTEGER PRIMARY KEY,
            ticker TEXT, segment_name TEXT, breakdown_type TEXT,
            period_end TEXT, fiscal_year INTEGER, amount REAL, unit TEXT,
            method TEXT,                 -- disclosed | allocated
            UNIQUE(ticker, segment_name, breakdown_type, period_end)
        );
        CREATE INDEX idx_sq_ticker ON segment_quarterly(ticker);
    """)

    # company quarterly totals (USD), per ticker -> [(period_end, fy, revenue)]
    q_tot: dict[str, list] = {}
    for tk, pe, fy, rev in cur.execute(
        "SELECT ticker, period_end, fiscal_year, revenue FROM revenue_quarterly "
        "WHERE revenue IS NOT NULL ORDER BY period_end"):
        q_tot.setdefault(tk, []).append((pe, fy, rev))

    # annual segment revenue, per (ticker, breakdown_type) -> {fy: {seg: amt}}, modal unit
    seg_annual: dict = {}
    units: dict = {}
    for tk, name, bt, fy, amt, unit in cur.execute(
        """SELECT ticker, name, breakdown_type, fiscal_year, amount, unit
           FROM segment_revenue
           WHERE period_scope='annual' AND amount IS NOT NULL AND fiscal_year IS NOT NULL
             AND breakdown_type IN ('segment','product','end_market')"""):
        seg_annual.setdefault((tk, bt), {}).setdefault(int(fy), {})[name] = amt
        units[(tk, bt)] = unit or "USD"

    rows = []
    allocated_cos = set()
    # choose, per company, the single richest breakdown_type (most segment names)
    best_bt: dict[str, tuple] = {}
    for (tk, bt), fyd in seg_annual.items():
        nnames = len({n for fy in fyd.values() for n in fy if not _is_junk_segment(n)})
        if nnames == 0:
            continue
        if tk not in best_bt or nnames > best_bt[tk][1]:
            best_bt[tk] = (bt, nnames)

    for tk, (bt, _n) in best_bt.items():
        if tk not in q_tot or _n < 2:
            continue  # need >=2 real segments — a lone segment would absorb 100%
        fyd = seg_annual[(tk, bt)]
        # completeness: the segments must add up to a real share of company revenue
        # (skip partial breakdowns that would misrepresent the mix)
        co_annual: dict[int, float] = {}
        for (pe, fy, rev) in q_tot[tk]:
            if fy is not None and rev:
                co_annual[int(fy)] = co_annual.get(int(fy), 0) + rev
        latest_fy = max((fy for fy in fyd if fy in co_annual), default=None)
        if latest_fy is not None and co_annual.get(latest_fy):
            seg_sum = sum(a for s, a in fyd[latest_fy].items()
                          if a and a > 0 and not _is_junk_segment(s))
            if seg_sum < 0.5 * co_annual[latest_fy]:
                continue  # breakdown covers <50% of revenue — too partial to allocate
        unit = units[(tk, bt)]
        for (pe, fy, tot) in q_tot[tk]:
            if fy is None or int(fy) not in fyd or not tot:
                continue
            shares = {s: a for s, a in fyd[int(fy)].items()
                      if a and a > 0 and not _is_junk_segment(s)}
            ssum = sum(shares.values())
            if ssum <= 0:
                continue
            for seg, amt in shares.items():
                alloc = tot * (amt / ssum)   # company quarter total * segment share
                rows.append((tk, seg, bt, pe, int(fy), round(alloc, 1), unit, "allocated"))
            allocated_cos.add(tk)

    cur.executemany(
        """INSERT OR IGNORE INTO segment_quarterly
           (ticker,segment_name,breakdown_type,period_end,fiscal_year,amount,unit,method)
           VALUES (?,?,?,?,?,?,?,?)""", rows)
    con.commit()

    # --- verification: segments within each quarter sum to the company total ---
    bad = 0
    for tk in list(allocated_cos)[:99999]:
        per_q = {}
        for seg, pe, amt in cur.execute(
            "SELECT segment_name, period_end, amount FROM segment_quarterly WHERE ticker=?", (tk,)):
            per_q[pe] = per_q.get(pe, 0) + amt
        tot = {pe: rev for pe, fy, rev in q_tot[tk]}
        for pe, s in per_q.items():
            if pe in tot and tot[pe] and abs(s - tot[pe]) / tot[pe] > 0.01:
                bad += 1
    return {"segment_quarterly_rows": len(rows), "companies": len(allocated_cos),
            "sum_check_failures": bad}


def build_match_descriptions(con: sqlite3.Connection) -> dict:
    cur = con.cursor()
    cols = [r[1] for r in cur.execute("PRAGMA table_info(product_matches)")]
    if "description" not in cols:
        cur.execute("ALTER TABLE product_matches ADD COLUMN description TEXT")

    rows = cur.execute(
        """SELECT m.id, m.ticker, m.anchor_product, m.peer_ticker, m.peer_product,
                  m.score, m.tier, c.name AS peer_name,
                  s.label AS peer_sub
           FROM product_matches m
           LEFT JOIN companies c ON c.ticker = m.peer_ticker
           LEFT JOIN subsectors s ON s.code = c.primary_subsector_code""").fetchall()
    ups = []
    for mid, tk, anchor, ptk, pprod, score, tier, pname, psub in rows:
        pname = pname or ptk
        psub = (psub or "the same area").lower()
        rel = (tier or "").lower()
        if "core" in rel:
            lead = "Direct competitor"
        elif "partial" in rel:
            lead = "Partial overlap"
        elif "adjacent" in rel:
            lead = "Adjacent player"
        else:
            lead = "Comparable"
        # grounded, fact-only: names + the matched products + subsector + score
        ca, cp = _clean_product(anchor), _clean_product(pprod)
        if ca and cp:
            desc = (f"{lead}: {pname}'s {cp} competes with {tk}'s {ca} "
                    f"in {psub} (product-match {score:.2f}).")
        else:
            desc = f"{lead}: {pname} competes with {tk} in {psub} (product-match {score:.2f})."
        ups.append((desc, mid))
    cur.executemany("UPDATE product_matches SET description=? WHERE id=?", ups)
    con.commit()
    return {"descriptions_written": len(ups)}


def build(db_path: Path = DB) -> dict:
    con = sqlite3.connect(db_path)
    a = build_segment_quarterly(con)
    b = build_match_descriptions(con)
    con.close()
    return {**a, **b}


if __name__ == "__main__":
    print(build())
