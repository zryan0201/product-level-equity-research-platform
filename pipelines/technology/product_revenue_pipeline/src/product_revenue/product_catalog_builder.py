from __future__ import annotations

from collections import defaultdict
from typing import Any

from .utils import average, normalize_name


EVIDENCE_SCORES = {
    "high": 1.0,
    "medium": 0.6,
    "low": 0.3,
}


CATALOG_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "product_category",
    "product_family",
    "product_name",
    "reported_segment_guess",
    "subsector_code",
    "subsector",
    "evidence_count",
    "high_quality_evidence_count",
    "evidence_strength_score",
    "first_seen_year",
    "active_status",
    "source_1_name",
    "source_1_type",
    "source_1_note",
    "source_2_name",
    "source_2_type",
    "source_2_note",
    "source_3_name",
    "source_3_type",
    "source_3_note",
]


def build_product_catalog(product_evidence_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in product_evidence_rows:
        key = (
            row.get("universe_row_id", ""),
            row.get("ticker", ""),
            normalize_name(row.get("product_category", "")),
            normalize_name(row.get("product_family", "")),
            normalize_name(row.get("product_name", "")),
        )
        grouped[key].append(row)

    catalog = []
    for rows in grouped.values():
        first = rows[0]
        scores = [EVIDENCE_SCORES.get((row.get("evidence_strength") or "").lower(), 0.3) for row in rows]
        source_rows = rows[:3]
        output = {
            "universe_row_id": first.get("universe_row_id", ""),
            "source_row_number": first.get("source_row_number", ""),
            "ticker": first.get("ticker", ""),
            "company_name": first.get("company_name", ""),
            "product_category": first.get("product_category", ""),
            "product_family": first.get("product_family", ""),
            "product_name": first.get("product_name", ""),
            "reported_segment_guess": first.get("reported_segment_guess", ""),
            "subsector_code": first.get("subsector_code", ""),
            "subsector": first.get("subsector", ""),
            "evidence_count": len(rows),
            "high_quality_evidence_count": sum(1 for score in scores if score >= 1.0),
            "evidence_strength_score": round(average(scores), 4),
            "first_seen_year": first.get("first_seen_year", ""),
            "active_status": first.get("active_status", "active") or "active",
        }
        for index in range(3):
            source = source_rows[index] if index < len(source_rows) else {}
            output[f"source_{index + 1}_name"] = source.get("evidence_source_name", "")
            output[f"source_{index + 1}_type"] = source.get("evidence_type", "")
            output[f"source_{index + 1}_note"] = source.get("evidence_note", "")
        catalog.append(output)
    return sorted(catalog, key=lambda row: (row["universe_row_id"], row["ticker"], row["reported_segment_guess"], row["product_name"]))
