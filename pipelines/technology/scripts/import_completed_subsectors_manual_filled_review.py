"""Import filled active-review and revenue-gap workbooks into completed subsector pipeline."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import (
    CSV_FIELDS as MANUAL_ACCURACY_FIELDS,
    MANUAL_ACCURACY_JSON_PATH,
    build_manual_accuracy_registry,
    clean,
    clean_code,
)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)

DEFAULT_ACTIVE_REVIEW_CSV = SECTOR_DIR / "inputs" / "manual_active_unreviewed_filled_review.csv"
DEFAULT_REVENUE_REVIEW_CSV = SECTOR_DIR / "inputs" / "manual_revenue_top3_gap_filled_review.csv"
MERGED_MANUAL_ACCURACY_CSV = SECTOR_DIR / "inputs" / "manual_accuracy_completed_filled_merged_review.csv"
MANUAL_REVENUE_OVERRIDE_JSON = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_REVENUE_OVERRIDE_CSV = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.csv"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
    },
]

REVENUE_OVERRIDE_FIELDS = [
    "ticker",
    "company_name",
    "active_subsector_code",
    "active_subsector_label",
    "gap_priority",
    "gap_reasons",
    "existing_revenue_granularity",
    "manual_revenue_granularity",
    "manual_source_1_revenue",
    "manual_source_2_revenue",
    "manual_source_3_revenue",
    "manual_source_urls",
    "manual_notes",
    "top_revenue_sources",
    "llm_revenue_reasoning_result_status",
    "llm_revenue_reasoning_result_confidence",
    "llm_revenue_reasoning_result_summary",
    "llm_revenue_reasoning_result_flags",
    "manual_revenue_override_status",
    "source_file",
    "reviewed_at",
]


def import_filled_manual_review(active_review_csv: Path, revenue_review_csv: Path) -> dict[str, Any]:
    """Import filled review CSVs and refresh manual registry/overrides."""
    active_review_csv = active_review_csv.expanduser().resolve()
    revenue_review_csv = revenue_review_csv.expanduser().resolve()

    existing_records = load_existing_manual_records()
    active_records = [active_review_to_manual_record(row, active_review_csv) for row in load_csv(active_review_csv)]
    active_records = [record for record in active_records if record.get("ticker") and record.get("manual_accuracy_decision")]

    merged_records = dedupe_manual_records(existing_records + active_records)
    write_csv(MERGED_MANUAL_ACCURACY_CSV, merged_records, MANUAL_ACCURACY_FIELDS)
    manual_payload = build_manual_accuracy_registry(MERGED_MANUAL_ACCURACY_CSV)

    revenue_records = [revenue_review_to_override(row, revenue_review_csv) for row in load_csv(revenue_review_csv)]
    revenue_records = [record for record in revenue_records if record.get("ticker")]
    write_json(
        MANUAL_REVENUE_OVERRIDE_JSON,
        {
            "override_id": "technology_hardware_completed_subsectors_manual_revenue_top3_overrides_v1",
            "status": "generated_from_filled_manual_review",
            "source_file": str(revenue_review_csv),
            "generated_at": date.today().isoformat(),
            "record_count": len(revenue_records),
            "granularity_counts": dict(Counter(record["manual_revenue_granularity"] for record in revenue_records)),
            "records": revenue_records,
        },
    )
    write_csv(MANUAL_REVENUE_OVERRIDE_CSV, revenue_records, REVENUE_OVERRIDE_FIELDS)

    for config in SUBSECTORS:
        subset = [record for record in revenue_records if record["active_subsector_code"] == config["code"]]
        output_json = config["dir"] / "outputs" / "manual_revenue_top3_overrides.json"
        output_csv = config["dir"] / "outputs" / "manual_revenue_top3_overrides.csv"
        write_json(
            output_json,
            {
                "override_id": f"{config['code']}_manual_revenue_top3_overrides_v1",
                "status": "generated_from_filled_manual_review",
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "source_file": str(revenue_review_csv),
                "record_count": len(subset),
                "records": subset,
            },
        )
        write_csv(output_csv, subset, REVENUE_OVERRIDE_FIELDS)

    return {
        "manual_accuracy_record_count": manual_payload["record_count"],
        "active_review_record_count": len(active_records),
        "revenue_override_record_count": len(revenue_records),
        "manual_accuracy_decision_counts": manual_payload["decision_counts"],
        "revenue_override_granularity_counts": dict(Counter(record["manual_revenue_granularity"] for record in revenue_records)),
    }


def active_review_to_manual_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert one filled active-unreviewed row into the manual accuracy schema."""
    decision = clean_code(row.get("manual_decision"))
    source_code = clean(row.get("active_subsector_code"))
    corrected_code = clean(row.get("manual_corrected_subsector_code"))
    if decision in {"reclassify_out_of_current_subsector", "exclude_from_current_technology_hardware_lane"} and not corrected_code:
        corrected_code = "OUT_OF_SCOPE"
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": source_code,
        "source_subsector_label": clean(row.get("active_subsector_label")),
        "source_smart_review_priority": clean(row.get("review_priority")),
        "source_pipeline_consistency_score": clean(row.get("review_score")),
        "manual_accuracy_review_status": "",
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": "",
        "corrected_subsector_code": corrected_code,
        "corrected_subsector_label": clean(row.get("manual_corrected_subsector_label")),
        "corrected_fit_status": clean(row.get("manual_fit_status")),
        "manual_confidence": clean(row.get("manual_confidence")),
        "review_severity": severity_for_decision(decision),
        "manual_evidence_summary": clean(row.get("manual_evidence_note")),
        "manual_issue_note": clean(row.get("review_reasons")),
        "recommended_corrective_action_manual": clean(row.get("manual_reviewer_notes")),
        "source_urls": "",
        "source_ref_notes": " | ".join(
            value
            for value in [
                f"filled_workbook_source={source_file}",
                clean(row.get("product_lane_label")),
                clean(row.get("top_revenue_sources")),
            ]
            if value
        ),
        "second_pass_review_status": "filled_active_unreviewed_manual_review",
        "second_pass_change_type": decision,
        "second_pass_audit_note": clean(row.get("manual_reviewer_notes")),
        "second_pass_reviewer_confidence": clean(row.get("manual_confidence")),
        "second_pass_needs_followup": clean(row.get("manual_needs_followup")),
        "third_pass_audit_verdict": "",
        "third_pass_change_type": "",
        "third_pass_final_decision": "",
        "third_pass_final_subsector_code": "",
        "third_pass_final_subsector_label": "",
        "third_pass_final_fit_status": "",
        "third_pass_audit_note": "",
        "third_pass_confidence": "",
        "third_pass_needs_followup": "",
        "third_pass_reviewed_at": "",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def revenue_review_to_override(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert one filled revenue-gap row into override schema."""
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "active_subsector_code": clean(row.get("active_subsector_code")),
        "active_subsector_label": clean(row.get("active_subsector_label")),
        "gap_priority": clean(row.get("gap_priority")),
        "gap_reasons": clean(row.get("gap_reasons")),
        "existing_revenue_granularity": clean(row.get("revenue_granularity")),
        "manual_revenue_granularity": clean(row.get("manual_revenue_granularity")),
        "manual_source_1_revenue": clean(row.get("manual_source_1_revenue")),
        "manual_source_2_revenue": clean(row.get("manual_source_2_revenue")),
        "manual_source_3_revenue": clean(row.get("manual_source_3_revenue")),
        "manual_source_urls": clean(row.get("manual_source_urls")),
        "manual_notes": clean(row.get("manual_notes")),
        "top_revenue_sources": clean(row.get("top_revenue_sources")),
        "llm_revenue_reasoning_result_status": clean(row.get("llm_revenue_reasoning_result_status")),
        "llm_revenue_reasoning_result_confidence": clean(row.get("llm_revenue_reasoning_result_confidence")),
        "llm_revenue_reasoning_result_summary": clean(row.get("llm_revenue_reasoning_result_summary")),
        "llm_revenue_reasoning_result_flags": clean(row.get("llm_revenue_reasoning_result_flags")),
        "manual_revenue_override_status": "manual_review_filled",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def severity_for_decision(decision: str) -> str:
    """Map filled review decisions to severity."""
    if decision == "keep_current":
        return "ok"
    if decision.startswith("downgrade_to_adjacent"):
        return "minor"
    return "major"


def load_existing_manual_records() -> list[dict[str, str]]:
    """Load existing manual records from the current registry."""
    if not MANUAL_ACCURACY_JSON_PATH.exists():
        return []
    payload = load_json(MANUAL_ACCURACY_JSON_PATH)
    return [
        {field: clean(record.get(field)) for field in MANUAL_ACCURACY_FIELDS}
        for record in payload.get("records", [])
        if record.get("ticker")
    ]


def dedupe_manual_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe manual records by ticker/source-subsector, keeping latest."""
    by_key: dict[tuple[str, str], dict[str, str]] = {}
    order = []
    for record in records:
        key = (record.get("ticker", ""), record.get("source_subsector_code", ""))
        if key not in by_key:
            order.append(key)
        by_key[key] = record
    return [by_key[key] for key in order if key[0]]


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--active-review-csv", type=Path, default=DEFAULT_ACTIVE_REVIEW_CSV)
    parser.add_argument("--revenue-review-csv", type=Path, default=DEFAULT_REVENUE_REVIEW_CSV)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = import_filled_manual_review(args.active_review_csv, args.revenue_review_csv)
    print("Filled manual review imported.")
    print(f"manual accuracy records: {payload['manual_accuracy_record_count']}")
    print(f"active review records: {payload['active_review_record_count']}")
    print(f"revenue override records: {payload['revenue_override_record_count']}")
    print(f"manual decisions: {payload['manual_accuracy_decision_counts']}")


if __name__ == "__main__":
    main()
