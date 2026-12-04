"""Build nested frontend hierarchy data from completed subsector outputs."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR


SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
DEFAULT_PACKAGE_DIR = SECTOR_DIR / "outputs" / "frontend_standardized_current"

ACTIVE_DISPLAY_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_active_product_display_universe.csv"
PRODUCT_COMPARABLE_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_layer.csv"
ENTITY_COMPARABLE_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_layer.csv"

HIERARCHY_JSON_NAME = "frontend_company_hierarchy.json"
PREVIEW_CSV_NAME = "frontend_company_hierarchy_preview.csv"
SCHEMA_MD_NAME = "frontend_company_hierarchy_schema.md"

PREVIEW_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "revenue_source_rank",
    "revenue_source_name",
    "revenue_source_revenue",
    "revenue_source_percent",
    "product_name",
    "product_description",
    "product_mapping_source",
    "product_revenue_display",
    "product_revenue_basis",
    "peer_ticker",
    "peer_company_name",
    "peer_product_name",
    "peer_product_description",
    "peer_revenue_source_name",
    "peer_revenue_display",
    "similarity_score",
    "confidence_label",
    "relationship_tier",
    "comparison_type",
    "reasoning_decision",
    "reasoning_summary",
    "review_status",
]


def build_frontend_company_hierarchy(output_dir: Path = DEFAULT_PACKAGE_DIR) -> dict[str, Any]:
    """Build JSON, preview CSV, and schema for frontend hierarchy integration."""
    active_rows = load_csv(ACTIVE_DISPLAY_CSV)
    product_comparable_rows = load_csv(PRODUCT_COMPARABLE_CSV)
    entity_comparable_rows = load_csv(ENTITY_COMPARABLE_CSV)
    payload, preview_rows = build_company_hierarchy(
        active_rows,
        product_comparable_rows,
        entity_comparable_rows,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / HIERARCHY_JSON_NAME, payload)
    write_csv(output_dir / PREVIEW_CSV_NAME, preview_rows, PREVIEW_FIELDS)
    write_schema(output_dir / SCHEMA_MD_NAME)
    return {
        "status": "generated",
        "output_dir": str(output_dir),
        "company_count": payload["company_count"],
        "preview_row_count": len(preview_rows),
        "json_path": str(output_dir / HIERARCHY_JSON_NAME),
        "preview_csv_path": str(output_dir / PREVIEW_CSV_NAME),
        "schema_path": str(output_dir / SCHEMA_MD_NAME),
    }


def build_company_hierarchy(
    active_rows: list[dict[str, str]],
    product_comparable_rows: list[dict[str, str]],
    entity_comparable_rows: list[dict[str, str]],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Build nested company -> revenue source -> product -> comparable products data."""
    product_comparable_index = build_product_comparable_index(product_comparable_rows)
    entity_comparable_index = build_entity_comparable_index(entity_comparable_rows)
    product_comparable_source_index = build_source_index(product_comparable_index)
    companies = []
    preview_rows = []
    for row in sorted(active_rows, key=company_sort_key):
        company = build_company_node(
            row,
            product_comparable_index,
            entity_comparable_index,
            product_comparable_source_index,
        )
        companies.append(company)
        preview_rows.extend(build_preview_rows(company))

    payload = {
        "schema_version": "frontend_company_hierarchy_v1",
        "source": "completed_subsectors_active_product_display_universe.csv",
        "scope": "active_product_display_companies",
        "company_count": len(companies),
        "companies": companies,
    }
    return payload, preview_rows


def build_company_node(
    row: dict[str, str],
    product_comparable_index: dict[tuple[str, str, str], list[dict[str, str]]],
    entity_comparable_index: dict[tuple[str, str, str], list[dict[str, str]]],
    product_comparable_source_index: dict[tuple[str, str], list[tuple[str, list[dict[str, str]]]]],
) -> dict[str, Any]:
    """Build one company hierarchy node."""
    ticker = row.get("ticker", "").upper()
    company = {
        "ticker": ticker,
        "company_name": row.get("company_name", ""),
        "company_id": row.get("company_id", ""),
        "subsector_code": row.get("active_subsector_code", "") or row.get("subsector_code", ""),
        "subsector_label": row.get("active_subsector_label", "") or row.get("subsector_label", ""),
        "active_universe_role": row.get("active_universe_role", ""),
        "include_in_product_display": row.get("include_in_product_display", ""),
        "market_cap_usd_approx": row.get("market_cap_usd_approx", ""),
        "quality_score": row.get("quality_score", ""),
        "revenue_disclosure_level": row.get("revenue_disclosure_level", ""),
        "sku_revenue_disclosure_status": row.get("sku_revenue_disclosure_status", ""),
        "revenue_disclosure_note": row.get("revenue_disclosure_note", ""),
        "revenue_sources": [],
    }
    for source in revenue_sources_from_row(row):
        products = products_for_source(
            ticker,
            source,
            product_comparable_index,
            entity_comparable_index,
            product_comparable_source_index,
        )
        source["products"] = products
        source["product_count"] = len(products)
        source["comparable_product_count"] = sum(len(product["comparable_products"]) for product in products)
        company["revenue_sources"].append(source)
    company["summary"] = {
        "revenue_source_count": len(company["revenue_sources"]),
        "product_count": sum(source["product_count"] for source in company["revenue_sources"]),
        "comparable_product_count": sum(source["comparable_product_count"] for source in company["revenue_sources"]),
    }
    return company


def revenue_sources_from_row(row: dict[str, str]) -> list[dict[str, Any]]:
    """Extract top revenue source nodes from a final active-display row."""
    sources = []
    for rank in range(1, 4):
        prefix = f"source_{rank}"
        name = row.get(f"{prefix}_name", "")
        products = split_pipe(row.get(f"{prefix}_products", ""))
        if not name and not products:
            continue
        descriptions = split_pipe(row.get(f"{prefix}_product_descriptions", ""))
        source = {
            "rank": str(rank),
            "name": name,
            "revenue_display": row.get(f"{prefix}_revenue", ""),
            "revenue_percent": row.get(f"{prefix}_percent", ""),
            "revenue_percent_source": row.get(f"{prefix}_percent_source", ""),
            "extraction_method": row.get(f"{prefix}_extraction_method", ""),
            "confidence": row.get(f"{prefix}_confidence", ""),
            "evidence_paths": split_pipe(row.get(f"{prefix}_evidence_paths", "")),
            "products_from_revenue_source": [
                {
                    "name": product,
                    "description": descriptions[index] if index < len(descriptions) else "",
                    "product_mapping_source": "revenue_source_product",
                }
                for index, product in enumerate(products)
            ],
        }
        sources.append(source)
    return sources


def products_for_source(
    ticker: str,
    source: dict[str, Any],
    product_comparable_index: dict[tuple[str, str, str], list[dict[str, str]]],
    entity_comparable_index: dict[tuple[str, str, str], list[dict[str, str]]],
    product_comparable_source_index: dict[tuple[str, str], list[tuple[str, list[dict[str, str]]]]],
) -> list[dict[str, Any]]:
    """Build product nodes under one revenue source."""
    products_by_key: dict[str, dict[str, Any]] = {}
    rank = str(source["rank"])
    for product in source.get("products_from_revenue_source", []):
        add_product_seed(products_by_key, product["name"], product.get("description", ""), "revenue_source_product")

    for product_key, rows in product_comparable_source_index.get((ticker, rank), []):
        representative = rows[0]
        add_product_seed(
            products_by_key,
            representative.get("anchor_product_name", ""),
            representative.get("anchor_product_description", ""),
            "comparable_anchor_product",
        )

    products = []
    for product_key, product in sorted(products_by_key.items(), key=lambda item: product_sort_key(item[1])):
        comparable_rows = product_comparable_index.get((ticker, rank, product_key), [])
        entity_rows = entity_comparable_index.get((ticker, rank, product_key), [])
        product["product_revenue_display"] = product_revenue_display(source)
        product["product_revenue_basis"] = product_revenue_basis(source)
        product["parent_revenue_source_revenue_display"] = source.get("revenue_display", "")
        product["parent_revenue_source_percent"] = source.get("revenue_percent", "")
        product["comparable_products"] = [format_product_peer(row) for row in comparable_rows[:10]]
        product["comparable_entities"] = [format_entity_peer(row) for row in entity_rows[:8]]
        products.append(product)
    return products


def build_source_index(
    indexed_rows: dict[tuple[str, str, str], list[dict[str, str]]],
) -> dict[tuple[str, str], list[tuple[str, list[dict[str, str]]]]]:
    """Index comparable rows by ticker and revenue-source rank."""
    grouped: dict[tuple[str, str], list[tuple[str, list[dict[str, str]]]]] = {}
    for (ticker, rank, product_key), rows in indexed_rows.items():
        grouped.setdefault((ticker, rank), []).append((product_key, rows))
    return grouped


def add_product_seed(
    products_by_key: dict[str, dict[str, Any]],
    name: str,
    description: str,
    mapping_source: str,
) -> None:
    """Add or enrich a product node seed."""
    if not name:
        return
    key = normalize_product_key(name)
    if key not in products_by_key:
        products_by_key[key] = {
            "name": name,
            "description": description,
            "product_mapping_source": mapping_source,
        }
        return
    existing = products_by_key[key]
    if not existing.get("description") and description:
        existing["description"] = description
    if existing.get("product_mapping_source") != "revenue_source_product" and mapping_source == "revenue_source_product":
        existing["product_mapping_source"] = mapping_source


def build_product_comparable_index(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], list[dict[str, str]]]:
    """Index product comparable rows by anchor ticker, revenue rank, and product."""
    grouped: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for row in rows:
        ticker = row.get("anchor_ticker", "").upper()
        rank = row.get("anchor_revenue_source_rank", "")
        product_key = normalize_product_key(row.get("anchor_product_name", ""))
        if not ticker or not rank or not product_key or not row.get("peer_ticker"):
            continue
        grouped.setdefault((ticker, rank, product_key), []).append(row)
    return {key: sorted(items, key=product_peer_sort_key) for key, items in grouped.items()}


def build_entity_comparable_index(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], list[dict[str, str]]]:
    """Index entity comparable rows by anchor ticker, revenue rank, and parent product."""
    grouped: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for row in rows:
        ticker = row.get("anchor_ticker", "").upper()
        rank = row.get("anchor_revenue_source_rank", "")
        product_key = normalize_product_key(row.get("anchor_parent_product_name", ""))
        if not ticker or not rank or not product_key or not row.get("peer_ticker"):
            continue
        grouped.setdefault((ticker, rank, product_key), []).append(row)
    return {key: sorted(items, key=entity_peer_sort_key) for key, items in grouped.items()}


def format_product_peer(row: dict[str, str]) -> dict[str, str]:
    """Format one peer comparable product for frontend use."""
    return {
        "peer_ticker": row.get("peer_ticker", ""),
        "peer_company_name": row.get("peer_company_name", ""),
        "peer_product_name": row.get("peer_product_name", ""),
        "peer_product_description": row.get("peer_product_description", ""),
        "peer_revenue_source_name": row.get("peer_revenue_source_name", ""),
        "peer_revenue_display": row.get("peer_revenue_display", ""),
        "peer_revenue_percent": row.get("peer_revenue_percent", ""),
        "peer_is_external_reference": row.get("peer_is_external_reference", ""),
        "product_similarity_score": row.get("product_similarity_score", ""),
        "confidence_label": row.get("confidence_label", ""),
        "comparison_type": row.get("comparison_type", ""),
        "product_relationship_tier": row.get("product_relationship_tier", ""),
        "reasoning_decision": row.get("reasoning_decision", ""),
        "reasoning_confidence": row.get("reasoning_confidence", ""),
        "reasoning_summary": row.get("reasoning_summary", ""),
        "match_reason": row.get("match_reason", ""),
        "review_status": row.get("review_status", ""),
    }


def format_entity_peer(row: dict[str, str]) -> dict[str, str]:
    """Format one entity-level peer for optional drill-down."""
    return {
        "anchor_entity_name": row.get("anchor_cleaned_entity_name", "") or row.get("anchor_entity_name", ""),
        "peer_ticker": row.get("peer_ticker", ""),
        "peer_company_name": row.get("peer_company_name", ""),
        "peer_product_name": row.get("peer_parent_product_name", ""),
        "peer_entity_name": row.get("peer_cleaned_entity_name", "") or row.get("peer_entity_name", ""),
        "peer_subsector_code": row.get("peer_subsector_code", ""),
        "peer_subsector_label": row.get("peer_subsector_label", ""),
        "entity_similarity_score": row.get("entity_similarity_score", ""),
        "confidence_label": row.get("confidence_label", ""),
        "product_relationship_tier": row.get("product_relationship_tier", ""),
        "reasoning_summary": row.get("reasoning_summary", ""),
        "review_status": row.get("review_status", ""),
    }


def build_preview_rows(company: dict[str, Any]) -> list[dict[str, str]]:
    """Flatten hierarchy into company-source-product-peer preview rows."""
    rows = []
    for source in company["revenue_sources"]:
        for product in source["products"]:
            peers = product["comparable_products"] or [{}]
            for peer in peers:
                rows.append(
                    {
                        "subsector_code": company["subsector_code"],
                        "subsector_label": company["subsector_label"],
                        "ticker": company["ticker"],
                        "company_name": company["company_name"],
                        "revenue_source_rank": source["rank"],
                        "revenue_source_name": source["name"],
                        "revenue_source_revenue": source["revenue_display"],
                        "revenue_source_percent": source["revenue_percent"],
                        "product_name": product["name"],
                        "product_description": product.get("description", ""),
                        "product_mapping_source": product.get("product_mapping_source", ""),
                        "product_revenue_display": product.get("product_revenue_display", ""),
                        "product_revenue_basis": product.get("product_revenue_basis", ""),
                        "peer_ticker": peer.get("peer_ticker", ""),
                        "peer_company_name": peer.get("peer_company_name", ""),
                        "peer_product_name": peer.get("peer_product_name", ""),
                        "peer_product_description": peer.get("peer_product_description", ""),
                        "peer_revenue_source_name": peer.get("peer_revenue_source_name", ""),
                        "peer_revenue_display": peer.get("peer_revenue_display", ""),
                        "similarity_score": peer.get("product_similarity_score", ""),
                        "confidence_label": peer.get("confidence_label", ""),
                        "relationship_tier": peer.get("product_relationship_tier", ""),
                        "comparison_type": peer.get("comparison_type", ""),
                        "reasoning_decision": peer.get("reasoning_decision", ""),
                        "reasoning_summary": peer.get("reasoning_summary", ""),
                        "review_status": peer.get("review_status", ""),
                    }
                )
    return rows


def product_revenue_display(source: dict[str, Any]) -> str:
    """Return product-level revenue display without overstating disclosure."""
    if is_disclosed_revenue(source.get("revenue_display", "")):
        return "not separately disclosed"
    return source.get("revenue_display", "") or "not separately disclosed"


def product_revenue_basis(source: dict[str, Any]) -> str:
    """Return basis for product-level revenue display."""
    if is_disclosed_revenue(source.get("revenue_display", "")):
        return "not_separately_disclosed_parent_revenue_source_available"
    return "not_separately_disclosed"


def is_disclosed_revenue(value: str) -> bool:
    """Return whether a revenue string looks like a disclosed amount."""
    lowered = str(value or "").lower()
    if not lowered:
        return False
    if any(term in lowered for term in ["not separately disclosed", "not disclosed", "not applicable", "n/a"]):
        return False
    return any(char.isdigit() for char in lowered)


def product_peer_sort_key(row: dict[str, str]) -> tuple[int, int, float, str, str]:
    """Sort peer products by relationship strength and score."""
    status_rank = {
        "human_validated": 1,
        "model_supported": 2,
        "high_confidence_model_supported": 2,
        "human_review_recommended": 3,
        "human_review_required": 4,
    }.get(row.get("review_status", ""), 9)
    confidence_rank = {"high": 1, "medium": 2, "low": 3, "": 9}.get(row.get("confidence_label", ""), 9)
    return (
        status_rank,
        confidence_rank,
        -parse_float(row.get("product_similarity_score", "")),
        row.get("peer_ticker", ""),
        row.get("peer_product_name", ""),
    )


def entity_peer_sort_key(row: dict[str, str]) -> tuple[int, int, float, str, str]:
    """Sort entity peer products by relationship strength and score."""
    tier_rank = {
        "core_entity_peer": 1,
        "partial_entity_peer": 2,
        "adjacent_entity_reference": 3,
        "broad_reference_or_review": 4,
        "reject_or_manual_review": 5,
    }.get(row.get("product_relationship_tier", ""), 9)
    confidence_rank = {"high": 1, "medium": 2, "low": 3, "": 9}.get(row.get("confidence_label", ""), 9)
    return (
        tier_rank,
        confidence_rank,
        -parse_float(row.get("entity_similarity_score", "")),
        row.get("peer_ticker", ""),
        row.get("peer_cleaned_entity_name", "") or row.get("peer_entity_name", ""),
    )


def product_sort_key(product: dict[str, Any]) -> tuple[int, str]:
    """Sort revenue-source products with direct source products first."""
    source_rank = 0 if product.get("product_mapping_source") == "revenue_source_product" else 1
    return source_rank, product.get("name", "")


def company_sort_key(row: dict[str, str]) -> tuple[str, int, str]:
    """Sort active companies by subsector, rank, and ticker."""
    rank = parse_int(row.get("rank", "999999"))
    return row.get("active_subsector_code", "") or row.get("subsector_code", ""), rank, row.get("ticker", "")


def split_pipe(value: str) -> list[str]:
    """Split pipe-delimited fields with trimming and de-duplication."""
    output = []
    seen = set()
    for part in str(value or "").split("|"):
        item = re.sub(r"\s+", " ", part).strip()
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


def normalize_product_key(value: str) -> str:
    """Normalize product name for matching across layers."""
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def parse_float(value: Any) -> float:
    """Parse float safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def parse_int(value: Any) -> int:
    """Parse int safely."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 999999


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load a CSV into dictionaries."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write stable CSV output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write stable JSON output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_schema(path: Path) -> None:
    """Write frontend hierarchy schema notes."""
    path.write_text(
        """# Frontend Company Hierarchy Schema

Generated file: `frontend_company_hierarchy.json`

## Shape

```text
company
  -> revenue_sources[]
      -> products[]
          -> comparable_products[]
          -> comparable_entities[]
```

## Recommended UI Flow

1. Search/select a company by `ticker` or `company_name`.
2. Show each item in `revenue_sources` with `revenue_display`, `revenue_percent`, and disclosure fields inherited from the company.
3. Expand a revenue source to show `products`.
4. Expand a product to show `comparable_products`.
5. Use `comparable_entities` only for deeper drill-down.

## Revenue Caveat

`product_revenue_display` is usually `not separately disclosed`.

Use:

- `parent_revenue_source_revenue_display`
- `parent_revenue_source_percent`
- `product_revenue_basis`

to explain whether a product sits inside a disclosed revenue source. Do not present parent source revenue as standalone product revenue unless future data explicitly marks it as product-level revenue.

## Key Display Fields

Company:

- `ticker`
- `company_name`
- `subsector_label`
- `quality_score`
- `revenue_disclosure_level`
- `sku_revenue_disclosure_status`
- `revenue_disclosure_note`

Revenue source:

- `rank`
- `name`
- `revenue_display`
- `revenue_percent`
- `extraction_method`
- `confidence`

Product:

- `name`
- `description`
- `product_mapping_source`
- `product_revenue_display`
- `product_revenue_basis`
- `parent_revenue_source_revenue_display`

Comparable product:

- `peer_ticker`
- `peer_company_name`
- `peer_product_name`
- `peer_product_description`
- `peer_revenue_display`
- `product_similarity_score`
- `confidence_label`
- `product_relationship_tier`
- `reasoning_summary`
- `review_status`
""",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(DEFAULT_PACKAGE_DIR))
    args = parser.parse_args()
    result = build_frontend_company_hierarchy(Path(args.output_dir))
    print("Frontend company hierarchy written.")
    print(f"companies: {result['company_count']}")
    print(f"preview rows: {result['preview_row_count']}")
    print(f"json: {Path(result['json_path']).relative_to(BASE_DIR)}")
    print(f"preview: {Path(result['preview_csv_path']).relative_to(BASE_DIR)}")
    print(f"schema: {Path(result['schema_path']).relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
