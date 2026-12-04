"""Build manual-adjusted active universe and audit outputs for completed subsectors."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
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

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "slug": "semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
        "final_csv_name": "semiconductors_final_all_data.csv",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "slug": "electronic_components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
        "final_csv_name": "electronic_components_final_all_data.csv",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "slug": "production_technology_equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
        "final_csv_name": "production_technology_equipment_final_all_data.csv",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "slug": "computer_hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
        "final_csv_name": "computer_hardware_final_all_data.csv",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "slug": "electronic_office_equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
        "final_csv_name": "electronic_office_equipment_final_all_data.csv",
    },
]

COMPLETED_SUBSECTOR_CODES = {config["code"] for config in SUBSECTORS}
SUBSECTOR_LABEL_BY_CODE = {config["code"]: config["label"] for config in SUBSECTORS}

UNIVERSE_FIELDS = [
    "active_universe_role",
    "include_in_active_pipeline",
    "include_in_product_display",
    "include_in_comparable_anchor",
    "active_subsector_code",
    "active_subsector_label",
    "source_subsector_code",
    "source_subsector_label",
    "universe_resolution_reason",
]

UNIVERSE_SUMMARY_FIELDS = [
    "scope",
    "subsector_code",
    "subsector_label",
    "source_row_count",
    "active_display_company_count",
    "active_reference_company_count",
    "audit_excluded_company_count",
    "pending_future_subsector_company_count",
    "manual_validated_keep_count",
    "manual_correction_required_count",
    "role_counts",
]

ACTIVE_CORE_ROLES = {
    "active_core_unreviewed",
    "active_core_manual_validated",
    "active_core_reclassified",
}
ACTIVE_REFERENCE_ROLES = {
    "active_adjacent_reference",
}


def build_manual_adjusted_universe() -> dict[str, Any]:
    """Build active product-display and audit universe files."""
    final_rows, final_fields = load_final_rows()
    enriched_rows = [attach_universe_fields(row) for row in final_rows]
    audit_rows = enriched_rows
    active_core_rows = dedupe_active_rows(
        [row for row in enriched_rows if row["active_universe_role"] in ACTIVE_CORE_ROLES]
    )
    active_reference_rows = dedupe_active_rows(
        [row for row in enriched_rows if row["active_universe_role"] in ACTIVE_REFERENCE_ROLES]
    )
    adjusted_company_rows = build_adjusted_company_rows(enriched_rows, active_core_rows, active_reference_rows)

    output_fields = merge_fields(UNIVERSE_FIELDS, final_fields)
    adjusted_fields = [
        "ticker",
        "company_name",
        "active_universe_role",
        "include_in_active_pipeline",
        "include_in_product_display",
        "include_in_comparable_anchor",
        "source_subsector_code",
        "source_subsector_label",
        "active_subsector_code",
        "active_subsector_label",
        "effective_subsector_code",
        "effective_subsector_label",
        "effective_scope_status",
        "manual_accuracy_review_status",
        "manual_accuracy_decision",
        "manual_corrected_subsector_code",
        "manual_corrected_subsector_label",
        "manual_review_severity",
        "manual_accuracy_confidence",
        "manual_recommended_corrective_action",
        "universe_resolution_reason",
        "selected_for_active_display",
        "selected_for_active_reference",
    ]

    sector_outputs = SECTOR_DIR / "outputs"
    write_csv(sector_outputs / "completed_subsectors_audit_all_data.csv", audit_rows, output_fields)
    write_csv(sector_outputs / "completed_subsectors_active_product_display_universe.csv", active_core_rows, output_fields)
    write_csv(sector_outputs / "completed_subsectors_active_reference_universe.csv", active_reference_rows, output_fields)
    write_csv(sector_outputs / "manual_adjusted_company_universe.csv", adjusted_company_rows, adjusted_fields)
    write_json(
        sector_outputs / "manual_adjusted_company_universe.json",
        {
            "records": adjusted_company_rows,
            "record_count": len(adjusted_company_rows),
        },
    )

    summaries = []
    for config in SUBSECTORS:
        source_rows = [row for row in audit_rows if row["source_subsector_code"] == config["code"]]
        active_rows = [row for row in active_core_rows if row["active_subsector_code"] == config["code"]]
        reference_rows = [row for row in active_reference_rows if row["active_subsector_code"] == config["code"]]
        excluded_rows = [
            row
            for row in audit_rows
            if row["source_subsector_code"] == config["code"]
            and row["active_universe_role"] in {"excluded_out_of_scope", "excluded_reclassified_outside_completed_subsectors"}
        ]
        pending_rows = [
            row
            for row in audit_rows
            if row["source_subsector_code"] == config["code"]
            and row["active_universe_role"] == "pending_future_subsector"
        ]
        summary = build_summary_row(
            "subsector",
            config["code"],
            config["label"],
            source_rows,
            active_rows,
            reference_rows,
            excluded_rows,
            pending_rows,
        )
        summaries.append(summary)

        output_dir = config["dir"] / "outputs"
        write_csv(output_dir / f"{config['slug']}_audit_all_data.csv", source_rows, output_fields)
        write_csv(output_dir / f"{config['slug']}_active_product_display_universe.csv", active_rows, output_fields)
        write_csv(output_dir / f"{config['slug']}_active_reference_universe.csv", reference_rows, output_fields)
        write_json(
            output_dir / f"{config['slug']}_manual_adjusted_universe_summary.json",
            summary,
        )

    sector_summary = build_summary_row(
        "completed_subsectors",
        "",
        "Technology Hardware Completed Subsectors",
        audit_rows,
        active_core_rows,
        active_reference_rows,
        [
            row
            for row in audit_rows
            if row["active_universe_role"] in {"excluded_out_of_scope", "excluded_reclassified_outside_completed_subsectors"}
        ],
        [row for row in audit_rows if row["active_universe_role"] == "pending_future_subsector"],
    )
    summaries.insert(0, sector_summary)
    write_csv(sector_outputs / "manual_adjusted_universe_summary.csv", summaries, UNIVERSE_SUMMARY_FIELDS)
    payload = {
        "output_id": "technology_hardware_completed_subsectors_manual_adjusted_universe_v1",
        "status": "generated",
        "completed_subsector_codes": sorted(COMPLETED_SUBSECTOR_CODES),
        "source_row_count": len(audit_rows),
        "active_product_display_row_count": len(active_core_rows),
        "active_reference_row_count": len(active_reference_rows),
        "manual_adjusted_company_row_count": len(adjusted_company_rows),
        "summary": summaries,
    }
    write_json(sector_outputs / "manual_adjusted_universe_summary.json", payload)
    return payload


def load_final_rows() -> tuple[list[dict[str, str]], list[str]]:
    """Load all completed-subsector final rows."""
    rows = []
    final_fields: list[str] = []
    for config in SUBSECTORS:
        path = config["dir"] / "outputs" / config["final_csv_name"]
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames or []
            final_fields = merge_fields(final_fields, fields)
            for row in reader:
                item = dict(row)
                item["_source_subsector_code"] = config["code"]
                item["_source_subsector_label"] = config["label"]
                rows.append(item)
    return rows, final_fields


def attach_universe_fields(row: dict[str, str]) -> dict[str, str]:
    """Attach active/audit universe fields to one final row."""
    role, active_code, active_label, reason = classify_universe_role(row)
    output = dict(row)
    output.update(
        {
            "active_universe_role": role,
            "include_in_active_pipeline": str(role in ACTIVE_CORE_ROLES | ACTIVE_REFERENCE_ROLES).lower(),
            "include_in_product_display": str(role in ACTIVE_CORE_ROLES).lower(),
            "include_in_comparable_anchor": str(role in ACTIVE_CORE_ROLES).lower(),
            "active_subsector_code": active_code,
            "active_subsector_label": active_label,
            "source_subsector_code": row.get("_source_subsector_code", ""),
            "source_subsector_label": row.get("_source_subsector_label", ""),
            "universe_resolution_reason": reason,
        }
    )
    return output


def classify_universe_role(row: dict[str, str]) -> tuple[str, str, str, str]:
    """Return universe role and active subsector for one row."""
    source_code = row.get("_source_subsector_code", "")
    source_label = row.get("_source_subsector_label", "")
    effective_code = row.get("effective_subsector_code", "") or source_code
    effective_label = row.get("effective_subsector_label", "") or source_label
    scope = row.get("effective_scope_status", "")
    manual_status = row.get("manual_accuracy_review_status", "")

    if scope in {"machine_classification_unreviewed", "current_subsector_validated"}:
        role = "active_core_manual_validated" if manual_status == "manual_validated_keep" else "active_core_unreviewed"
        return role, source_code, source_label, "Current completed-subsector classification is active."
    if scope == "current_subsector_adjacent_reference":
        return "active_adjacent_reference", source_code, source_label, "Manual review kept the company as adjacent/reference context."
    if scope == "reclassify_to_technology_hardware_subsector":
        if effective_code in COMPLETED_SUBSECTOR_CODES:
            return (
                "active_core_reclassified",
                effective_code,
                SUBSECTOR_LABEL_BY_CODE.get(effective_code, effective_label),
                "Manual review reclassified the company into a completed Technology Hardware subsector.",
            )
        return "pending_future_subsector", effective_code, effective_label, "Manual review targets a Technology Hardware subsector that is not built yet."
    if scope == "exclude_from_current_technology_hardware_lane":
        return "excluded_out_of_scope", "", "", "Manual review excluded the company from the current Technology Hardware lane."
    if scope == "reclassify_out_of_current_subsector":
        return "excluded_reclassified_outside_completed_subsectors", effective_code, effective_label, "Manual review reclassified outside the completed subsector set."
    return "audit_only_unresolved", "", "", "Universe role could not be resolved from current/manual fields."


def dedupe_active_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe active rows by ticker and active subsector, keeping the best source row."""
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in rows:
        key = (row.get("ticker", ""), row.get("active_subsector_code", ""))
        if not key[0] or not key[1]:
            continue
        grouped.setdefault(key, []).append(row)
    selected = [sorted(items, key=active_row_sort_key)[0] for items in grouped.values()]
    return sorted(selected, key=lambda row: (row.get("active_subsector_code", ""), rank_value(row), row.get("ticker", "")))


def active_row_sort_key(row: dict[str, str]) -> tuple[int, int, int, int, int, str]:
    """Sort duplicate active rows by source quality for the active universe."""
    role_rank = {
        "active_core_manual_validated": 1,
        "active_core_reclassified": 2,
        "active_core_unreviewed": 3,
        "active_adjacent_reference": 4,
    }.get(row.get("active_universe_role", ""), 9)
    source_name_quality = 1 if is_placeholder_revenue_source(row.get("source_1_name", "")) else 0
    source_matches_active = 0 if row.get("source_subsector_code") == row.get("active_subsector_code") else 1
    comparable_rows = -safe_int(row.get("product_entity_comparable_row_count"))
    entity_count = -safe_int(row.get("product_entity_count"))
    return (source_name_quality, source_matches_active, role_rank, comparable_rows, entity_count, row.get("ticker", ""))


def is_placeholder_revenue_source(value: str) -> bool:
    """Return whether the source name is a generic placeholder unsuitable for display."""
    text = str(value or "").lower()
    return any(
        marker in text
        for marker in [
            "general review",
            "reviewed revenue source",
            "manual reviewed revenue context",
        ]
    )


def build_adjusted_company_rows(
    audit_rows: list[dict[str, str]],
    active_core_rows: list[dict[str, str]],
    active_reference_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Build one-row-per-source company universe records with selection flags."""
    active_keys = {(row.get("ticker", ""), row.get("active_subsector_code", ""), row.get("source_subsector_code", "")) for row in active_core_rows}
    reference_keys = {(row.get("ticker", ""), row.get("active_subsector_code", ""), row.get("source_subsector_code", "")) for row in active_reference_rows}
    rows = []
    for row in sorted(audit_rows, key=lambda item: (item.get("ticker", ""), item.get("source_subsector_code", ""))):
        key = (row.get("ticker", ""), row.get("active_subsector_code", ""), row.get("source_subsector_code", ""))
        rows.append(
            {
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "active_universe_role": row.get("active_universe_role", ""),
                "include_in_active_pipeline": row.get("include_in_active_pipeline", ""),
                "include_in_product_display": row.get("include_in_product_display", ""),
                "include_in_comparable_anchor": row.get("include_in_comparable_anchor", ""),
                "source_subsector_code": row.get("source_subsector_code", ""),
                "source_subsector_label": row.get("source_subsector_label", ""),
                "active_subsector_code": row.get("active_subsector_code", ""),
                "active_subsector_label": row.get("active_subsector_label", ""),
                "effective_subsector_code": row.get("effective_subsector_code", ""),
                "effective_subsector_label": row.get("effective_subsector_label", ""),
                "effective_scope_status": row.get("effective_scope_status", ""),
                "manual_accuracy_review_status": row.get("manual_accuracy_review_status", ""),
                "manual_accuracy_decision": row.get("manual_accuracy_decision", ""),
                "manual_corrected_subsector_code": row.get("manual_corrected_subsector_code", ""),
                "manual_corrected_subsector_label": row.get("manual_corrected_subsector_label", ""),
                "manual_review_severity": row.get("manual_review_severity", ""),
                "manual_accuracy_confidence": row.get("manual_accuracy_confidence", ""),
                "manual_recommended_corrective_action": row.get("manual_recommended_corrective_action", ""),
                "universe_resolution_reason": row.get("universe_resolution_reason", ""),
                "selected_for_active_display": str(key in active_keys).lower(),
                "selected_for_active_reference": str(key in reference_keys).lower(),
            }
        )
    return rows


def build_summary_row(
    scope: str,
    subsector_code: str,
    subsector_label: str,
    source_rows: list[dict[str, str]],
    active_rows: list[dict[str, str]],
    reference_rows: list[dict[str, str]],
    excluded_rows: list[dict[str, str]],
    pending_rows: list[dict[str, str]],
) -> dict[str, str]:
    """Build one summary row."""
    role_counts = Counter(row.get("active_universe_role", "") for row in source_rows)
    manual_statuses = Counter(row.get("manual_accuracy_review_status", "") for row in source_rows)
    return {
        "scope": scope,
        "subsector_code": subsector_code,
        "subsector_label": subsector_label,
        "source_row_count": str(len(source_rows)),
        "active_display_company_count": str(len({row.get("ticker", "") for row in active_rows})),
        "active_reference_company_count": str(len({row.get("ticker", "") for row in reference_rows})),
        "audit_excluded_company_count": str(len({row.get("ticker", "") for row in excluded_rows})),
        "pending_future_subsector_company_count": str(len({row.get("ticker", "") for row in pending_rows})),
        "manual_validated_keep_count": str(manual_statuses.get("manual_validated_keep", 0)),
        "manual_correction_required_count": str(manual_statuses.get("manual_correction_required", 0)),
        "role_counts": " | ".join(f"{key}:{value}" for key, value in sorted(role_counts.items())),
    }


def rank_value(row: dict[str, str]) -> int:
    """Return numeric rank for sorting."""
    return safe_int(row.get("rank"), 999999)


def safe_int(value: Any, default: int = 0) -> int:
    """Parse int safely."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def merge_fields(*field_lists: list[str]) -> list[str]:
    """Merge field lists preserving first occurrence."""
    fields = []
    seen = set()
    for field_list in field_lists:
        for field in field_list:
            if field in seen or field.startswith("_"):
                continue
            seen.add(field)
            fields.append(field)
    return fields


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
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_manual_adjusted_universe()
    print("Manual-adjusted universe outputs written.")
    print(f"source rows: {payload['source_row_count']}")
    print(f"active display rows: {payload['active_product_display_row_count']}")
    print(f"active reference rows: {payload['active_reference_row_count']}")


if __name__ == "__main__":
    main()
