"""Accuracy audit over product_intel.db.

Checks:
  1. revenue percent consistency (sum per listing, out-of-range values)
  2. peer ticker referential validity (peer exists in universe?)
  3. product_match peer ticker validity
  4. classifier vs pipeline granularity disagreement
  5. extraction artifacts (needs_review names)
  6. evidence URL coverage (public vs local-only)
  7. spot checks for well-known companies

Outputs: reports/audit_accuracy.md + reports/revenue_percent_anomalies.csv
Run: python3 -m etl.audit_accuracy
"""

import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
KNOWN_PRODUCTS = {
    "NVDA": ["GeForce", "CUDA", "Blackwell"],
    "AMD": ["Ryzen", "EPYC", "Instinct"],
    "INTC": ["Xeon", "Core"],
    "MSFT": ["Azure", "Windows", "LinkedIn"],
    "CRM": ["Salesforce", "Tableau", "Slack"],
    "ADBE": ["Photoshop", "Acrobat"],
    "ORCL": ["Oracle", "Java"],
    "QCOM": ["Snapdragon"],
}


def audit(db_path: Path, out_dir: Path):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    lines = ["# Accuracy Audit — product_intel.db", ""]
    out_dir.mkdir(exist_ok=True)

    # 1. revenue percent consistency
    rows = con.execute("""
        SELECT listing_id, ticker, SUM(percent) AS pct_sum,
               COUNT(percent) AS n_pct, COUNT(*) AS n_src,
               MAX(percent) AS pct_max, MIN(percent) AS pct_min
        FROM revenue_sources GROUP BY listing_id""").fetchall()
    full = [r for r in rows if r["n_pct"] == r["n_src"] and r["n_pct"] >= 2]
    over = [r for r in rows if (r["pct_sum"] or 0) > 110]
    neg = [r for r in rows if r["pct_min"] is not None and r["pct_min"] < 0]
    big = [r for r in rows if (r["pct_max"] or 0) > 100]
    lines += [
        "## 1. Revenue percent consistency",
        f"- listings with revenue sources: {len(rows)}",
        f"- listings where every source has a percent: {len(full)}",
        f"- percent sum > 110 (impossible top-3): **{len(over)}**",
        f"- single source > 100%: **{len(big)}**",
        f"- negative percents: **{len(neg)}**", ""]
    anomalies = over + big + neg
    with open(out_dir / "revenue_percent_anomalies.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["listing_id", "ticker", "pct_sum", "pct_max", "pct_min"])
        for r in anomalies:
            w.writerow([r["listing_id"], r["ticker"], r["pct_sum"],
                        r["pct_max"], r["pct_min"]])

    # 2/3. referential validity
    ext_peers = con.execute("""
        SELECT COUNT(*) FROM peers p
        WHERE NOT EXISTS (SELECT 1 FROM companies c WHERE c.ticker = p.peer_ticker)
        """).fetchone()[0]
    total_peers = con.execute("SELECT COUNT(*) FROM peers").fetchone()[0]
    ext_matches = con.execute("""
        SELECT COUNT(*) FROM product_matches m
        WHERE m.peer_ticker IS NOT NULL AND NOT EXISTS
              (SELECT 1 FROM companies c WHERE c.ticker = m.peer_ticker)
        """).fetchone()[0]
    null_match_ticker = con.execute(
        "SELECT COUNT(*) FROM product_matches WHERE peer_ticker IS NULL").fetchone()[0]
    total_matches = con.execute("SELECT COUNT(*) FROM product_matches").fetchone()[0]
    lines += [
        "## 2-3. Referential validity",
        f"- peers pointing outside the 768-company universe: **{ext_peers}** / {total_peers}",
        f"- product matches w/ peer ticker outside universe: **{ext_matches}** / {total_matches}",
        f"- product matches w/o parseable peer ticker: {null_match_ticker}", ""]

    # 4. classifier vs pipeline disagreement
    dis = con.execute("""
        SELECT granularity, name_class, COUNT(*) AS n FROM products
        WHERE is_entity=1 GROUP BY 1,2 ORDER BY n DESC""").fetchall()
    overcredited = sum(r["n"] for r in dis
                       if r["granularity"] in ("named_product_or_platform", "model_or_sku")
                       and r["name_class"] == "product_category")
    n_entities = con.execute(
        "SELECT COUNT(*) FROM products WHERE is_entity=1").fetchone()[0]
    lines += [
        "## 4. Pipeline granularity vs corrected name_class",
        f"- entities the pipeline called named-product/SKU but are generic categories: "
        f"**{overcredited}** ({overcredited / n_entities:.1%} of {n_entities})",
        "", "| pipeline granularity | corrected class | n |", "| --- | --- | --- |"]
    lines += [f"| {r['granularity']} | {r['name_class']} | {r['n']} |" for r in dis]
    lines.append("")

    # 5. extraction artifacts
    artifacts = con.execute("""
        SELECT COUNT(*) FROM products
        WHERE is_entity=1 AND name_class='needs_review'""").fetchone()[0]
    sample = con.execute("""
        SELECT ticker, name FROM products
        WHERE is_entity=1 AND name_class='needs_review'
        ORDER BY LENGTH(name) DESC LIMIT 5""").fetchall()
    lines += ["## 5. Extraction artifacts (needs_review)",
              f"- flagged names: **{artifacts}**", "- worst offenders:"]
    lines += [f"  - {r['ticker']}: {r['name'][:100]}" for r in sample]
    lines.append("")

    # 6. evidence coverage
    cov = con.execute("""
        SELECT
          (SELECT COUNT(DISTINCT ticker) FROM evidence WHERE kind='url') AS with_url,
          (SELECT COUNT(DISTINCT ticker) FROM evidence) AS with_any,
          (SELECT COUNT(*) FROM companies WHERE sec_filing_url IS NOT NULL) AS with_sec
        """).fetchone()
    n_companies = con.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    lines += [
        "## 6. Evidence coverage",
        f"- companies with >=1 public URL evidence: {cov['with_url']} / {n_companies}",
        f"- companies with any evidence row: {cov['with_any']} / {n_companies}",
        f"- companies with derived SEC EDGAR link: {cov['with_sec']} / {n_companies}", ""]

    # 7. spot checks
    lines += ["## 7. Known-product spot checks",
              "| ticker | expected | found |", "| --- | --- | --- |"]
    hits = misses = 0
    for t, prods in KNOWN_PRODUCTS.items():
        for p in prods:
            n = con.execute(
                "SELECT COUNT(*) FROM products WHERE ticker=? AND name LIKE ?",
                (t, f"%{p}%")).fetchone()[0]
            ok = "yes" if n else "**MISSING**"
            hits += bool(n)
            misses += not n
            lines.append(f"| {t} | {p} | {ok} |")
    lines += ["", f"Spot-check hit rate: {hits}/{hits + misses}", ""]

    report = "\n".join(lines)
    (out_dir / "audit_accuracy.md").write_text(report)
    con.close()
    print(report)


if __name__ == "__main__":
    audit(BASE / "product_intel.db", BASE / "reports")
