"""Build a company-level manual review queue for the Consumer Digital Services subsector."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_software_scope_review_queue as shared_scope_review
from build_consumer_digital_services_subsector_pipeline import CONSUMER_DIGITAL_SERVICES_DIR
from icb_technology_taxonomy import BASE_DIR

TODAY = date.today().strftime("%Y%m%d")
OUTPUT_DIR = CONSUMER_DIGITAL_SERVICES_DIR / "review" / f"scope_review_{TODAY}"
OUTPUT_CSV = OUTPUT_DIR / f"consumer_digital_services_scope_manual_review_queue_{TODAY}.csv"
HIGH_PRIORITY_CSV = OUTPUT_DIR / f"consumer_digital_services_high_priority_manual_review_queue_{TODAY}.csv"
BOUNDARY_REVIEW_CSV = OUTPUT_DIR / f"consumer_digital_services_scope_boundary_manual_review_queue_{TODAY}.csv"
SUMMARY_JSON = OUTPUT_DIR / f"consumer_digital_services_scope_manual_review_summary_{TODAY}.json"

BOUNDARY_RISK_TICKERS = {
    "APPF": "enterprise_property_management_software_boundary",
    "SPT": "enterprise_social_media_management_software_boundary",
    "LPSN": "enterprise_customer_engagement_ai_boundary",
    "API": "communications_paas_boundary",
    "SRAD": "b2b_sports_data_and_betting_services_boundary",
    "NAVN": "business_travel_platform_boundary",
    "VRRM": "tolling_violation_processing_boundary",
    "YMM": "commercial_freight_marketplace_boundary",
    "XNET": "cloud_acceleration_and_digital_media_boundary",
    "GMM": "ai_media_services_boundary",
    "YB": "consumer_fintech_or_insurance_boundary",
    "VTIX": "virtual_experience_platform_boundary",
}


def build_scope_review_queue() -> dict:
    """Build the company-level Consumer Digital Services manual review queue."""
    configure_shared_scope_review()
    summary = shared_scope_review.build_scope_review_queue()
    summary = enhance_scope_review_outputs(summary)
    summary["queue_id"] = "consumer_digital_services_scope_manual_review_queue_v1"
    summary["output_csv"] = str(OUTPUT_CSV.relative_to(BASE_DIR))
    summary["high_priority_csv"] = str(HIGH_PRIORITY_CSV.relative_to(BASE_DIR))
    summary["boundary_review_csv"] = str(BOUNDARY_REVIEW_CSV.relative_to(BASE_DIR))
    write_json(SUMMARY_JSON, summary)
    return summary


def configure_shared_scope_review() -> None:
    """Point shared Software scope review builder at Consumer Digital Services files."""
    shared_scope_review.OUTPUT_DIR = OUTPUT_DIR
    shared_scope_review.FULL_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "source_backed_full_pipeline.json"
    shared_scope_review.REVENUE_MAP_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "revenue_product_map.json"
    shared_scope_review.NLP_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "nlp_comparable_discovery.json"
    shared_scope_review.MANUAL_ACCURACY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.json"
    shared_scope_review.OUTPUT_CSV = OUTPUT_CSV
    shared_scope_review.HIGH_PRIORITY_CSV = HIGH_PRIORITY_CSV
    shared_scope_review.SUMMARY_JSON = SUMMARY_JSON


def enhance_scope_review_outputs(summary: dict) -> dict:
    """Add Consumer Digital Services-specific scope-boundary review flags."""
    rows, fields = load_csv_with_fields(OUTPUT_CSV)
    updated_rows = []
    for row in rows:
        ticker = row.get("ticker", "").upper()
        risk_flag = BOUNDARY_RISK_TICKERS.get(ticker, "")
        if risk_flag:
            row = dict(row)
            row["risk_flags"] = append_flag(row.get("risk_flags", ""), risk_flag)
            if not row.get("review_priority", "").startswith("high"):
                row["review_priority"] = "medium_verify_scope_boundary"
                row["review_bucket"] = "scope_boundary_needs_review"
            row["suggested_manual_question"] = (
                "Confirm whether this company is primarily a 10101020 Consumer Digital Services platform, "
                "or should be reclassified to Software, Computer Services, or another non-technology lane."
            )
            row["suggested_next_action"] = (
                "Verify primary monetization source, primary customer/user type, and whether platform revenue is consumer-facing."
            )
        updated_rows.append(row)

    high_rows = [row for row in updated_rows if row.get("review_priority", "").startswith("high")]
    boundary_rows = [
        row
        for row in updated_rows
        if row.get("review_priority") == "medium_verify_scope_boundary"
        or any(flag in row.get("risk_flags", "") for flag in BOUNDARY_RISK_TICKERS.values())
    ]
    write_csv(OUTPUT_CSV, updated_rows, fields)
    write_csv(HIGH_PRIORITY_CSV, high_rows, fields)
    write_csv(BOUNDARY_REVIEW_CSV, boundary_rows, fields)

    summary = dict(summary)
    summary["row_count"] = len(updated_rows)
    summary["high_priority_row_count"] = len(high_rows)
    summary["boundary_review_row_count"] = len(boundary_rows)
    summary["priority_counts"] = dict(Counter(row.get("review_priority", "") for row in updated_rows))
    summary["bucket_counts"] = dict(Counter(row.get("review_bucket", "") for row in updated_rows))
    return summary


def append_flag(existing: str, flag: str) -> str:
    """Append one pipe-separated risk flag if missing."""
    flags = [item.strip() for item in str(existing or "").split("|") if item.strip()]
    if flag not in flags:
        flags.append(flag)
    return " | ".join(flags)


def load_csv_with_fields(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Load CSV rows and field order."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fields} for row in rows])


def write_json(path: Path, data: dict) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    summary = build_scope_review_queue()
    print("Consumer Digital Services scope review queue written.")
    print("Rows:", summary["row_count"])
    print("High priority rows:", summary["high_priority_row_count"])
    print("Boundary review rows:", summary["boundary_review_row_count"])
    print("Output:", summary["output_csv"])
    print("High priority:", summary["high_priority_csv"])
    print("Boundary review:", summary["boundary_review_csv"])


if __name__ == "__main__":
    main()
