"""Create or refresh the Semiconductor source-backed review decisions template."""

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

from build_semiconductor_source_backed_full import FULL_OUTPUT_PATH, FULL_REVIEW_QUEUE_PATH
from icb_technology_taxonomy import BASE_DIR

DECISIONS_CSV_PATH = FULL_REVIEW_QUEUE_PATH.parent / "source_backed_full_review_decisions.csv"
DECISIONS_JSON_PATH = FULL_REVIEW_QUEUE_PATH.parent / "source_backed_full_review_decisions.json"

DECISION_FIELDS = [
    "review_id",
    "review_type",
    "priority",
    "ticker",
    "target_id",
    "related_company_ids",
    "related_company_names",
    "taxonomy_distance",
    "source_backed_status",
    "risk_tags",
    "suggested_next_step",
    "decision",
    "corrected_product_lane",
    "confidence_override",
    "notes",
    "reviewer",
    "reviewed_at",
    "reason",
]

NON_TECH_SIC_HINTS = {
    "3714",
    "3949",
    "3990",
    "4100",
    "5700",
    "6199",
    "7340",
    "8742",
}

TECH_SIC_DESCRIPTION_PATTERN = re.compile(
    r"semiconductor|computer|software|electronic|electrical|communications|instrument|equipment|"
    r"machinery|measuring|testing|optical|prepackaged|data processing|systems design",
    re.IGNORECASE,
)


def build_review_decisions() -> dict[str, Any]:
    """Build a review-decisions table, preserving existing human decisions."""
    full = load_json(FULL_OUTPUT_PATH)
    existing = load_existing_decisions()

    profiles_by_company = {
        profile["company_id"]: profile
        for profile in full.get("company_profiles", [])
    }
    products_by_id = {
        product["product_id"]: product
        for product in full.get("products", [])
    }
    comparisons_by_id = {
        comparison["comparison_id"]: comparison
        for comparison in full.get("comparison_records", [])
    }

    decisions = []
    for item in full.get("review_queue", []):
        review_id = item["review_id"]
        row = build_decision_row(
            item=item,
            profiles_by_company=profiles_by_company,
            products_by_id=products_by_id,
            comparisons_by_id=comparisons_by_id,
        )
        if review_id in existing:
            row.update(preserved_human_fields(existing[review_id]))
        decisions.append(row)

    payload = {
        "decision_schema": {
            "decision_values": ["pending", "keep", "exclude", "reclassify", "adjust_confidence"],
            "notes": "Generated review template. Human-entered decision fields are preserved on refresh by review_id.",
        },
        "review_count": len(decisions),
        "pending_count": sum(1 for row in decisions if row["decision"] == "pending"),
        "items": decisions,
    }

    write_json(DECISIONS_JSON_PATH, payload)
    write_csv(DECISIONS_CSV_PATH, decisions)
    return payload


def build_decision_row(
    *,
    item: dict[str, Any],
    profiles_by_company: dict[str, dict[str, Any]],
    products_by_id: dict[str, dict[str, Any]],
    comparisons_by_id: dict[str, dict[str, Any]],
) -> dict[str, str]:
    """Build one enriched decision row from a review item."""
    review_type = item.get("review_type", "")
    target_id = item.get("target_id", "")
    ticker = item.get("ticker", "")
    related_company_ids: list[str] = []
    related_company_names: list[str] = []
    taxonomy_distance = ""
    source_backed_status = ""
    risk_tags: list[str] = []
    suggested_next_step = "review_business_fit"

    if review_type == "source_backed_comparison_review":
        comparison = comparisons_by_id.get(target_id, {})
        related_company_ids = [
            comparison.get("anchor_company_id", ""),
            comparison.get("peer_company_id", ""),
        ]
        related_company_names = [
            comparison.get("anchor_company_name", ""),
            comparison.get("peer_company_name", ""),
        ]
        taxonomy_distance = comparison.get("taxonomy_distance", "")
        source_backed_status = comparison.get("source_backed_status", "")
        if taxonomy_distance != "same_subsector":
            risk_tags.append("cross_taxonomy")
        if source_backed_status != "both_products_lane_keyword_supported":
            risk_tags.append("generic_or_incomplete_evidence")
        suggested_next_step = "review_comparable_pair"
    elif review_type == "generic_source_evidence":
        product = products_by_id.get(target_id, {})
        related_company_ids = [product.get("company_id", "")]
        related_company_names = [product.get("company_name", "")]
        source_backed_status = product.get("source_backed_status", "")
        risk_tags.append("generic_product_evidence")
        suggested_next_step = "verify_or_reclassify_company"
    else:
        company_id = target_id
        profile = profiles_by_company.get(company_id, {})
        related_company_ids = [company_id]
        related_company_names = [profile.get("company_name", "")]
        source_backed_status = profile.get("source_backed_status", "")
        suggested_next_step = "review_adjacent_candidate"

    for company_id in related_company_ids:
        profile = profiles_by_company.get(company_id, {})
        if profile and has_non_technology_sic_hint(profile):
            risk_tags.append("sec_sic_outside_typical_technology")
        if profile and profile.get("comparison_scope") == "adjacent_product_service_candidate":
            risk_tags.append("adjacent_not_semiconductor_subsector")

    risk_tags = sorted(set(tag for tag in risk_tags if tag))
    if "sec_sic_outside_typical_technology" in risk_tags:
        suggested_next_step = "verify_industry_classification"

    return {
        "review_id": item.get("review_id", ""),
        "review_type": review_type,
        "priority": item.get("priority", ""),
        "ticker": ticker,
        "target_id": target_id,
        "related_company_ids": join_values(related_company_ids),
        "related_company_names": join_values(related_company_names),
        "taxonomy_distance": taxonomy_distance,
        "source_backed_status": source_backed_status,
        "risk_tags": join_values(risk_tags),
        "suggested_next_step": suggested_next_step,
        "decision": "pending",
        "corrected_product_lane": "",
        "confidence_override": "",
        "notes": "",
        "reviewer": "",
        "reviewed_at": "",
        "reason": item.get("reason", ""),
    }


def has_non_technology_sic_hint(profile: dict[str, Any]) -> bool:
    """Flag SEC SIC descriptions that warrant industry-classification review."""
    sec = profile.get("sec", {})
    sic = str(sec.get("sic", ""))
    sic_description = sec.get("sic_description", "")
    if sic in NON_TECH_SIC_HINTS:
        return True
    return bool(sic_description and not TECH_SIC_DESCRIPTION_PATTERN.search(sic_description))


def load_existing_decisions() -> dict[str, dict[str, str]]:
    """Load existing CSV decisions so refreshes do not erase human work."""
    if not DECISIONS_CSV_PATH.exists():
        return {}
    with DECISIONS_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return {
            row["review_id"]: row
            for row in reader
            if row.get("review_id")
        }


def preserved_human_fields(row: dict[str, str]) -> dict[str, str]:
    """Return fields that humans may edit."""
    return {
        "decision": row.get("decision") or "pending",
        "corrected_product_lane": row.get("corrected_product_lane", ""),
        "confidence_override": row.get("confidence_override", ""),
        "notes": row.get("notes", ""),
        "reviewer": row.get("reviewer", ""),
        "reviewed_at": row.get("reviewed_at", ""),
    }


def join_values(values: list[str]) -> str:
    """Join non-empty values for CSV readability."""
    return " | ".join(value for value in values if value)


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON."""
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    """Write review decisions CSV."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DECISION_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_review_decisions()
    print("Semiconductor review decisions template written.")
    print("Review count:", payload["review_count"])
    print("Pending count:", payload["pending_count"])
    print("CSV:", str(DECISIONS_CSV_PATH.relative_to(BASE_DIR)))
    print("JSON:", str(DECISIONS_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
