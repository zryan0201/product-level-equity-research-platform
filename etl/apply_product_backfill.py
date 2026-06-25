"""Apply data/manual_product_backfill.csv into product_intel.db.

Adds curated flagship products (with official source URLs as evidence) for
companies where the pipeline only extracted generic categories. Idempotent:
skips products that already exist for the ticker (case-insensitive).

Called automatically by etl.build_database; can also run standalone:
    python3 -m etl.apply_product_backfill
"""

import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
BACKFILL_CSV = BASE / "data" / "manual_product_backfill.csv"

NAME_CLASS_TO_GRANULARITY = {
    "specific_product": "model_or_sku",
    "named_product_line": "named_product_or_platform",
    "product_category": "product_family",
}


def apply_backfill(cur, csv_path: Path = BACKFILL_CSV) -> dict:
    """Insert backfill products + evidence. Returns stats dict."""
    stats = {"inserted": 0, "skipped_existing": 0, "skipped_no_company": 0}
    if not csv_path.exists():
        return stats

    with open(csv_path, newline="") as f:
        rows = list(csv.DictReader(f))

    for r in rows:
        ticker = r["ticker"].strip()
        name = r["product_name"].strip()

        listing = cur.execute(
            """SELECT id FROM listings WHERE ticker = ?
               ORDER BY comparison_scope = 'primary_subsector' DESC LIMIT 1""",
            (ticker,)).fetchone()
        if not listing:
            stats["skipped_no_company"] += 1
            continue

        exists = cur.execute(
            "SELECT 1 FROM products WHERE ticker = ? AND LOWER(name) = LOWER(?)",
            (ticker, name)).fetchone()
        if exists:
            stats["skipped_existing"] += 1
            continue

        cur.execute(
            """INSERT INTO products
               (listing_id, ticker, name, description, granularity,
                is_entity, name_class, source)
               VALUES (?,?,?,?,?,1,?,'manual_backfill')""",
            (listing[0], ticker, name, r["description"].strip(),
             NAME_CLASS_TO_GRANULARITY.get(r["name_class"], "unclassified"),
             r["name_class"].strip()))
        cur.execute(
            """INSERT OR IGNORE INTO evidence
               (listing_id, ticker, context, kind, value)
               VALUES (?,?,'manual_product_backfill','url',?)""",
            (listing[0], ticker, r["source_url"].strip()))
        stats["inserted"] += 1
    return stats


if __name__ == "__main__":
    con = sqlite3.connect(BASE / "product_intel.db")
    cols = [c[1] for c in con.execute("PRAGMA table_info(products)")]
    if "source" not in cols:
        con.execute("ALTER TABLE products ADD COLUMN source TEXT DEFAULT 'pipeline'")
    print(apply_backfill(con.cursor()))
    con.commit()
