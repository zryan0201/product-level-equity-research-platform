"""Build combined completed-sector outputs for Software & Computer Services."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import audit_completed_subsector_contract as contract_audit
import build_completed_subsector_consistency_outputs as consistency
import build_completed_subsector_manual_adjusted_universe as adjusted_universe
import build_frontend_standard_postprocess as frontend_postprocess
from build_computer_services_subsector_pipeline import COMPUTER_SERVICES_DIR
from build_consumer_digital_services_subsector_pipeline import CONSUMER_DIGITAL_SERVICES_DIR
from build_software_subsector_pipeline import SOFTWARE_DIR, SOFTWARE_SERVICES_SECTOR_DIR
from icb_technology_taxonomy import BASE_DIR


SECTOR_OUTPUTS_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "outputs"
SUBSECTORS = [
    {
        "code": "10101010",
        "label": "Computer Services",
        "slug": "computer_services",
        "dir": COMPUTER_SERVICES_DIR,
        "final_csv_name": "computer_services_final_all_data.csv",
        "standard_csv_name": "10101010_computer_services_frontend_standardized_final_all_data.csv",
    },
    {
        "code": "10101015",
        "label": "Software",
        "slug": "software",
        "dir": SOFTWARE_DIR,
        "final_csv_name": "software_final_all_data.csv",
        "standard_csv_name": "10101015_software_frontend_standardized_final_all_data.csv",
    },
    {
        "code": "10101020",
        "label": "Consumer Digital Services",
        "slug": "consumer_digital_services",
        "dir": CONSUMER_DIGITAL_SERVICES_DIR,
        "final_csv_name": "consumer_digital_services_final_all_data.csv",
        "standard_csv_name": "10101020_consumer_digital_services_frontend_standardized_final_all_data.csv",
    },
]

COMBINED_LAYER_FILES = [
    ("named_product_layer", "completed_subsectors_named_product_layer"),
    ("product_entity_layer", "completed_subsectors_product_entity_layer"),
    ("product_comparable_layer", "completed_subsectors_product_comparable_layer"),
    ("product_comparable_strong_peer_layer", "completed_subsectors_product_comparable_strong_peer_layer"),
    ("product_comparable_review_reference_layer", "completed_subsectors_product_comparable_review_reference_layer"),
    ("product_entity_comparable_layer", "completed_subsectors_product_entity_comparable_layer"),
    ("product_entity_comparable_strong_peer_layer", "completed_subsectors_product_entity_comparable_strong_peer_layer"),
    ("product_entity_comparable_review_reference_layer", "completed_subsectors_product_entity_comparable_review_reference_layer"),
    ("llm_revenue_reasoning_results", "completed_subsectors_llm_revenue_reasoning_results"),
]


def build_software_services_completed_sector_outputs() -> dict[str, Any]:
    """Build combined sector-level artifacts from completed local subsector outputs."""
    SECTOR_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    layer_exports = [combine_layer_files(local_name, combined_name) for local_name, combined_name in COMBINED_LAYER_FILES]

    configure_adjusted_universe()
    adjusted_payload = adjusted_universe.build_manual_adjusted_universe()

    configure_consistency_outputs()
    consistency_payload = consistency.build_consistency_outputs()

    configure_contract_audit()
    contract_payload = contract_audit.audit_completed_subsector_contract()

    configure_frontend_postprocess()
    frontend_payload = frontend_postprocess.build_frontend_standard_postprocess(
        SECTOR_OUTPUTS_DIR / "frontend_standardized_current"
    )

    summary = {
        "build_id": "software_services_completed_sector_outputs_v1",
        "status": "generated",
        "generated_at": date.today().isoformat(),
        "subsector_count": len(SUBSECTORS),
        "subsectors": [
            {
                "code": config["code"],
                "label": config["label"],
                "final_csv": str((config["dir"] / "outputs" / config["final_csv_name"]).relative_to(BASE_DIR)),
            }
            for config in SUBSECTORS
        ],
        "layer_exports": layer_exports,
        "active_product_display_row_count": adjusted_payload.get("active_product_display_row_count", 0),
        "active_reference_row_count": adjusted_payload.get("active_reference_row_count", 0),
        "contract_completion_gate": contract_payload.get("completion_gate", {}),
        "frontend_summary": {
            "primary_company_count": frontend_payload.get("display_policy", {}).get("primary_company_display_row_count", ""),
            "membership_count": frontend_payload.get("display_policy", {}).get("standard_membership_row_count", ""),
            "output_dir": str((SECTOR_OUTPUTS_DIR / "frontend_standardized_current").relative_to(BASE_DIR)),
        },
        "consistency_exports": consistency_payload.get("exports", []),
    }
    write_json(SECTOR_OUTPUTS_DIR / "software_services_completed_sector_outputs_summary.json", summary)
    return summary


def combine_layer_files(local_name: str, combined_name: str) -> dict[str, Any]:
    """Combine matching local layer CSV/JSON files across completed subsectors."""
    csv_rows: list[dict[str, str]] = []
    csv_fields: list[str] = []
    json_records: list[dict[str, Any]] = []
    json_found = False
    csv_found = False
    for config in SUBSECTORS:
        output_dir = config["dir"] / "outputs"
        csv_path = output_dir / f"{local_name}.csv"
        json_path = output_dir / f"{local_name}.json"
        if csv_path.exists():
            rows, fields = load_csv_with_fields(csv_path)
            csv_rows.extend(rows)
            csv_fields = merge_fields(csv_fields, fields)
            csv_found = True
        if json_path.exists():
            payload = load_json(json_path)
            json_records.extend(payload.get("records", []))
            json_found = True

    export: dict[str, Any] = {
        "local_name": local_name,
        "combined_name": combined_name,
        "csv_row_count": len(csv_rows),
        "json_record_count": len(json_records),
    }
    if csv_found:
        write_csv(SECTOR_OUTPUTS_DIR / f"{combined_name}.csv", csv_rows, csv_fields)
        export["csv_path"] = str((SECTOR_OUTPUTS_DIR / f"{combined_name}.csv").relative_to(BASE_DIR))
    if json_found:
        payload = {
            "layer_id": f"software_services_{combined_name}_v1",
            "status": "generated",
            "record_count": len(json_records),
            "records": json_records,
        }
        write_json(SECTOR_OUTPUTS_DIR / f"{combined_name}.json", payload)
        export["json_path"] = str((SECTOR_OUTPUTS_DIR / f"{combined_name}.json").relative_to(BASE_DIR))
    return export


def configure_adjusted_universe() -> None:
    """Configure manual adjusted universe for the combined software services sector."""
    adjusted_universe.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    adjusted_universe.SUBSECTORS = SUBSECTORS
    adjusted_universe.COMPLETED_SUBSECTOR_CODES = {config["code"] for config in SUBSECTORS}
    adjusted_universe.SUBSECTOR_LABEL_BY_CODE = {config["code"]: config["label"] for config in SUBSECTORS}


def configure_consistency_outputs() -> None:
    """Configure consistency outputs for the combined software services sector."""
    consistency.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    consistency.SUBSECTORS = SUBSECTORS


def configure_contract_audit() -> None:
    """Configure contract audit for the combined software services sector."""
    contract_audit.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    contract_audit.SUBSECTORS = SUBSECTORS
    contract_audit.TARGETS = [
        {
            "check_id": "target:filing_reasoning_completed_coverage",
            "field": "filing_reasoning_coverage_status",
            "expected": "completed",
            "target_rate": 0.90,
            "description": "Active display companies should have completed filing/revenue reasoning through LLM execution or manual audit backfill.",
            "layer": "llm_layer",
        },
        {
            "check_id": "target:source_url_trace_coverage",
            "field": "product_entity_source_url_count",
            "minimum_number": 1,
            "target_rate": 0.90,
            "description": "Active display companies should have at least one URL-backed product entity source trace.",
            "layer": "source_trace",
        },
        {
            "check_id": "target:specific_product_entity_coverage",
            "field": "specific_product_entity_count",
            "minimum_number": 1,
            "target_rate": 0.80,
            "description": "Most active display companies should have model/SKU or named-platform entities beyond broad product families.",
            "layer": "product_entity_layer",
        },
    ]


def configure_frontend_postprocess() -> None:
    """Configure frontend postprocess for the combined software services sector."""
    frontend_postprocess.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    frontend_postprocess.OUTPUTS_DIR = SECTOR_OUTPUTS_DIR
    frontend_postprocess.DEFAULT_OUTPUT_DIR = SECTOR_OUTPUTS_DIR / "frontend_standardized_current"
    frontend_postprocess.FALLBACK_SUBSECTORS = SUBSECTORS


def load_csv_with_fields(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Load CSV rows and field order."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Write CSV with union fields."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def merge_fields(existing: list[str], incoming: list[str]) -> list[str]:
    """Merge field names preserving first-seen order."""
    fields = list(existing)
    seen = set(fields)
    for field in incoming:
        if field not in seen:
            fields.append(field)
            seen.add(field)
    return fields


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


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    summary = build_software_services_completed_sector_outputs()
    print("Software & Computer Services completed sector outputs written.")
    print("Active display rows:", summary["active_product_display_row_count"])
    print("Contract gate:", summary["contract_completion_gate"])
    print("Frontend:", summary["frontend_summary"])


if __name__ == "__main__":
    main()
