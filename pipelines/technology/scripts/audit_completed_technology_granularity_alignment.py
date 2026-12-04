"""Audit granularity alignment across all completed Technology subsectors."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import audit_completed_subsector_granularity_alignment as hardware_alignment
from icb_technology_taxonomy import BASE_DIR


TECHNOLOGY_DIR = BASE_DIR / "technology"
OUTPUTS_DIR = TECHNOLOGY_DIR / "outputs"

HARDWARE_DIR = TECHNOLOGY_DIR / "sectors" / "101020_technology_hardware_and_equipment"
SOFTWARE_SERVICES_DIR = TECHNOLOGY_DIR / "sectors" / "101010_software_and_computer_services"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": HARDWARE_DIR / "subsectors" / "10102010_semiconductors",
        "final_csv_name": "semiconductors_final_all_data.csv",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": HARDWARE_DIR / "subsectors" / "10102015_electronic_components",
        "final_csv_name": "electronic_components_final_all_data.csv",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": HARDWARE_DIR / "subsectors" / "10102020_production_technology_equipment",
        "final_csv_name": "production_technology_equipment_final_all_data.csv",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": HARDWARE_DIR / "subsectors" / "10102030_computer_hardware",
        "final_csv_name": "computer_hardware_final_all_data.csv",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": HARDWARE_DIR / "subsectors" / "10102035_electronic_office_equipment",
        "final_csv_name": "electronic_office_equipment_final_all_data.csv",
    },
    {
        "code": "10101010",
        "label": "Computer Services",
        "dir": SOFTWARE_SERVICES_DIR / "subsectors" / "10101010_computer_services",
        "final_csv_name": "computer_services_final_all_data.csv",
    },
    {
        "code": "10101015",
        "label": "Software",
        "dir": SOFTWARE_SERVICES_DIR / "subsectors" / "10101015_software",
        "final_csv_name": "software_final_all_data.csv",
    },
    {
        "code": "10101020",
        "label": "Consumer Digital Services",
        "dir": SOFTWARE_SERVICES_DIR / "subsectors" / "10101020_consumer_digital_services",
        "final_csv_name": "consumer_digital_services_final_all_data.csv",
    },
]

SUMMARY_PATH = OUTPUTS_DIR / "completed_technology_granularity_alignment_summary.csv"
CHECKS_PATH = OUTPUTS_DIR / "completed_technology_granularity_alignment_checks.csv"
AUDIT_JSON_PATH = OUTPUTS_DIR / "completed_technology_granularity_alignment_audit.json"


def audit_alignment() -> dict[str, Any]:
    """Build a completed-subsector alignment audit using the shared standard."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    final_rows_by_code = {config["code"]: load_csv(config["dir"] / "outputs" / config["final_csv_name"]) for config in SUBSECTORS}
    reference_fields = list(final_rows_by_code[SUBSECTORS[0]["code"]][0].keys())
    contract_by_code = load_contract_summaries()
    quality_by_code = load_quality_dashboards()

    summaries = []
    checks = []
    for config in SUBSECTORS:
        summary, subsector_checks = hardware_alignment.summarize_subsector(
            config,
            final_rows_by_code[config["code"]],
            reference_fields,
            contract_by_code.get(config["code"], {}),
            quality_by_code.get(config["code"], {}),
        )
        summaries.append(summary)
        checks.extend(subsector_checks)

    checks.extend(frontend_checks("GLOBAL_101020", "Technology Hardware Frontend", load_json(HARDWARE_DIR / "outputs" / "frontend_standardized_current" / "frontend_standard_postprocess_summary.json")))
    checks.extend(frontend_checks("GLOBAL_101010", "Software & Computer Services Frontend", load_json(SOFTWARE_SERVICES_DIR / "outputs" / "frontend_standardized_current" / "frontend_standard_postprocess_summary.json")))

    write_csv(SUMMARY_PATH, summaries, hardware_alignment.SUMMARY_FIELDS)
    write_csv(CHECKS_PATH, checks, hardware_alignment.CHECK_FIELDS)
    required_fail_count = sum(1 for check in checks if check["severity"] == "required" and check["status"] != "pass")
    target_gap_count = sum(1 for check in checks if check["severity"] == "target" and check["status"] != "pass")
    payload = {
        "audit_id": "completed_technology_granularity_alignment_v1",
        "status": "pass_required_and_targets" if required_fail_count == 0 and target_gap_count == 0 else "gap",
        "subsector_count": len(SUBSECTORS),
        "reference_subsector_code": SUBSECTORS[0]["code"],
        "reference_field_count": len(reference_fields),
        "required_fail_count": required_fail_count,
        "target_gap_count": target_gap_count,
        "summary_path": str(SUMMARY_PATH.relative_to(BASE_DIR)),
        "checks_path": str(CHECKS_PATH.relative_to(BASE_DIR)),
        "summaries": summaries,
        "checks": checks,
    }
    write_json(AUDIT_JSON_PATH, payload)
    return payload


def frontend_checks(code: str, label: str, frontend_summary: dict[str, Any]) -> list[dict[str, str]]:
    """Return frontend standardization checks for one completed sector output."""
    display = frontend_summary.get("display_policy", {})
    cleaning = frontend_summary.get("description_cleaning", {})
    config = {"code": code, "label": label}
    return [
        hardware_alignment.check(
            config,
            "frontend:company_description_artifacts_after",
            "required",
            hardware_alignment.safe_int(cleaning.get("company_rows_with_artifacts_after")) == 0,
            cleaning.get("company_rows_with_artifacts_after", ""),
            "0",
            "Company display descriptions must be cleaned.",
        ),
        hardware_alignment.check(
            config,
            "frontend:product_comparable_artifacts_after",
            "required",
            hardware_alignment.safe_int(cleaning.get("product_comparable_rows_with_remaining_artifacts")) == 0,
            cleaning.get("product_comparable_rows_with_remaining_artifacts", ""),
            "0",
            "Product comparable display strings must be cleaned.",
        ),
        hardware_alignment.check(
            config,
            "frontend:entity_comparable_artifacts_after",
            "required",
            hardware_alignment.safe_int(cleaning.get("entity_comparable_rows_with_remaining_artifacts")) == 0,
            cleaning.get("entity_comparable_rows_with_remaining_artifacts", ""),
            "0",
            "Entity comparable display strings must be cleaned.",
        ),
        hardware_alignment.check(
            config,
            "frontend:primary_company_count",
            "required",
            hardware_alignment.safe_int(display.get("primary_company_display_row_count")) > 0,
            display.get("primary_company_display_row_count", ""),
            ">0",
            "Frontend primary display universe must contain searchable companies.",
        ),
    ]


def load_contract_summaries() -> dict[str, dict[str, str]]:
    """Load per-sector contract summaries."""
    rows = []
    for path in [
        HARDWARE_DIR / "outputs" / "completed_subsector_contract_audit_summary.csv",
        SOFTWARE_SERVICES_DIR / "outputs" / "completed_subsector_contract_audit_summary.csv",
    ]:
        rows.extend(load_csv(path))
    return {row["subsector_code"]: row for row in rows}


def load_quality_dashboards() -> dict[str, dict[str, str]]:
    """Load per-sector quality dashboards."""
    rows = []
    for path in [
        HARDWARE_DIR / "outputs" / "completed_subsectors_quality_dashboard.csv",
        SOFTWARE_SERVICES_DIR / "outputs" / "completed_subsectors_quality_dashboard.csv",
    ]:
        rows.extend(load_csv(path))
    return {row["subsector_code"]: row for row in rows}


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    payload = audit_alignment()
    print("Completed Technology granularity alignment audit written.")
    print("status:", payload["status"])
    print("required_fail_count:", payload["required_fail_count"])
    print("target_gap_count:", payload["target_gap_count"])
    print("summary:", str(SUMMARY_PATH.relative_to(BASE_DIR)))
    print("checks:", str(CHECKS_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
