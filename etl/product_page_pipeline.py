"""Product-page extraction pipeline (scaffold) — closes the flagship-brand gap
for the remaining ~300 branded companies without hand-curating each one.

Three stages, human-in-the-loop in the middle:

  1. candidates  -> which companies need crawling, ranked by market cap
  2. extract     -> fetch product pages, mine candidate product names,
                    pre-classify with the same heuristics as the serving DB
  3. (review)    -> a human edits the generated review CSV (keep/drop rows)
     merge       -> approved rows are appended to the auto-backfill file and
                    applied to product_intel.db via apply_product_backfill

NOTE: run `extract` on your own machine (it makes outbound HTTP requests).
Be polite: it rate-limits to 1 request/2s and honors a page budget per site.

Usage:
    python3 -m etl.product_page_pipeline candidates --min-cap-b 5
    # fill the product_page_url column in the emitted CSV, then:
    python3 -m etl.product_page_pipeline extract --input data/crawl_candidates.csv
    # review data/product_extraction_review.csv (set keep=yes/no), then:
    python3 -m etl.product_page_pipeline merge
"""

import argparse
import csv
import re
import sqlite3
import time
from pathlib import Path

from etl.product_classifier import classify_name

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"
DATA = BASE / "data"

CANDIDATES_CSV = DATA / "crawl_candidates.csv"
REVIEW_CSV = DATA / "product_extraction_review.csv"
AUTO_BACKFILL_CSV = DATA / "auto_product_backfill.csv"

USER_AGENT = (
    "CapstoneResearchBot/0.1 (academic capstone project; contact: z.ryan0201@gmail.com)"
)
REQUEST_DELAY_S = 2.0
MAX_PAGES_PER_SITE = 5


# ----------------------------------------------------------------- candidates

def stage_candidates(min_cap_b: float):
    con = sqlite3.connect(DB)
    rows = con.execute(
        """SELECT c.ticker, c.name, c.market_cap_usd / 1e9 AS cap_b,
                  SUM(CASE WHEN p.name_class IN
                      ('specific_product','named_product_line') THEN 1 ELSE 0 END) AS branded
           FROM companies c
           LEFT JOIN products p ON p.ticker = c.ticker AND p.is_entity = 1
           WHERE c.branding_profile IS NULL  -- category-native / single-product resolved
           GROUP BY c.ticker
           HAVING branded < 3 AND c.market_cap_usd >= ? * 1e9
           ORDER BY c.market_cap_usd DESC""", (min_cap_b,)).fetchall()
    con.close()

    DATA.mkdir(exist_ok=True)
    with open(CANDIDATES_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "company_name", "market_cap_b", "branded_products",
                    "product_page_url"])  # last column: fill by hand or script
        for t, n, cap, b in rows:
            w.writerow([t, n, round(cap, 1), b, ""])
    print(f"{len(rows)} candidate companies -> {CANDIDATES_CSV}")
    print("Fill product_page_url (company products/solutions page), then run extract.")


# -------------------------------------------------------------------- extract

NAV_PRODUCT_HINT = re.compile(r"/(products?|platforms?|solutions?|hardware|software)\b", re.I)
# Capitalized multi-word phrases and CamelCase tokens in headings/links
PHRASE_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9]+(?:[ \-][A-Z0-9][A-Za-z0-9]*){0,3})\b")
BOILERPLATE = {
    "Home", "About", "About Us", "Contact", "Contact Us", "Careers", "Login",
    "Sign In", "Search", "Support", "Resources", "Blog", "News", "Events",
    "Privacy Policy", "Terms", "Cookie", "Investors", "Investor Relations",
    "Learn More", "Read More", "Get Started", "Free Trial", "Request Demo",
    "Documentation", "Partners", "Company", "Products", "Solutions",
    "Platform", "Services", "Pricing", "Customers", "Industries",
}


def _extract_candidates_from_html(html: str) -> set[str]:
    """Mine candidate product names from headings, nav links, and title text."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        raise SystemExit("pip install beautifulsoup4 requests --break-system-packages")

    soup = BeautifulSoup(html, "html.parser")
    texts = []
    for tag in soup.find_all(["h1", "h2", "h3", "h4"]):
        texts.append(tag.get_text(" ", strip=True))
    for a in soup.find_all("a", href=True):
        if NAV_PRODUCT_HINT.search(a["href"]):
            texts.append(a.get_text(" ", strip=True))

    found = set()
    for t in texts:
        if not t or len(t) > 120:
            continue
        for m in PHRASE_RE.finditer(t):
            phrase = m.group(1).strip()
            if 2 <= len(phrase) <= 60 and phrase not in BOILERPLATE:
                found.add(phrase)
    return found


def stage_extract(input_csv: Path):
    try:
        import requests
    except ImportError:
        raise SystemExit("pip install requests beautifulsoup4 --break-system-packages")

    with open(input_csv, newline="") as f:
        targets = [r for r in csv.DictReader(f) if r.get("product_page_url", "").strip()]
    if not targets:
        raise SystemExit("No rows with product_page_url filled in.")

    out_rows = []
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    for tgt in targets:
        ticker, url = tgt["ticker"], tgt["product_page_url"].strip()
        try:
            resp = session.get(url, timeout=20)
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001 - log and continue crawling
            print(f"  {ticker}: FETCH FAILED {url} ({exc})")
            continue
        names = _extract_candidates_from_html(resp.text)
        kept = 0
        for name in sorted(names):
            cls = classify_name(name, tgt["company_name"])
            if cls in ("specific_product", "named_product_line"):
                out_rows.append({
                    "keep": "",  # reviewer fills yes/no
                    "ticker": ticker,
                    "product_name": name,
                    "name_class": cls,
                    "description": "",  # reviewer may add one sentence
                    "lane_hint": "",
                    "source_url": url,
                    "confidence": "low_auto_extracted",
                    "method": "product_page_crawl",
                })
                kept += 1
        print(f"  {ticker}: {len(names)} phrases -> {kept} branded candidates")
        time.sleep(REQUEST_DELAY_S)

    with open(REVIEW_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()) if out_rows else
                           ["keep", "ticker", "product_name", "name_class",
                            "description", "lane_hint", "source_url",
                            "confidence", "method"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"{len(out_rows)} candidates -> {REVIEW_CSV}")
    print("Review (set keep=yes), then run: python3 -m etl.product_page_pipeline merge")


# ---------------------------------------------------------------------- merge

def stage_merge():
    from etl.apply_product_backfill import apply_backfill

    with open(REVIEW_CSV, newline="") as f:
        approved = [r for r in csv.DictReader(f)
                    if r.get("keep", "").strip().lower() in ("yes", "y", "1")]
    if not approved:
        raise SystemExit("No rows with keep=yes in the review CSV.")

    exists = AUTO_BACKFILL_CSV.exists()
    with open(AUTO_BACKFILL_CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticker", "product_name", "name_class",
                                          "description", "lane_hint", "source_url",
                                          "confidence", "method"])
        if not exists:
            w.writeheader()
        for r in approved:
            r.pop("keep", None)
            w.writerow(r)

    con = sqlite3.connect(DB)
    stats = apply_backfill(con.cursor(), AUTO_BACKFILL_CSV)
    con.commit()
    print(f"Merged into DB: {stats}")
    print("Re-run `python3 -m etl.build_database` for a clean rebuild "
          "(auto backfill file is applied automatically if added there).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--min-cap-b", type=float, default=5.0)
    e = sub.add_parser("extract")
    e.add_argument("--input", type=Path, default=CANDIDATES_CSV)
    sub.add_parser("merge")
    args = ap.parse_args()

    if args.cmd == "candidates":
        stage_candidates(args.min_cap_b)
    elif args.cmd == "extract":
        stage_extract(args.input)
    else:
        stage_merge()
