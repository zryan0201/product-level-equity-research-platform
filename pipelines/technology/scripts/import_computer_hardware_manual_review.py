"""Import filled Computer Hardware manual review into the completed-subsector pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from import_completed_subsector_manual_accuracy_review import (
    CSV_FIELDS as MANUAL_ACCURACY_FIELDS,
    MANUAL_ACCURACY_CSV_PATH,
    MANUAL_ACCURACY_JSON_PATH,
    MANUAL_CORRECTION_CSV_PATH,
    MANUAL_CORRECTION_JSON_PATH,
    SUBSECTORS,
    effective_scope_status,
)
from import_completed_subsectors_manual_filled_review import REVENUE_OVERRIDE_FIELDS
from icb_technology_taxonomy import BASE_DIR


SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
COMPUTER_HARDWARE_DIR = SECTOR_DIR / "subsectors" / "10102030_computer_hardware"

DEFAULT_SOURCE_FILE = (
    Path.home()
    / "Downloads"
    / "computer_hardware_manual_accuracy_review_completed_20260520_final.xlsx"
)
INPUT_COPY_PATH = (
    SECTOR_DIR
    / "inputs"
    / "computer_hardware_manual_accuracy_review_completed_20260520_final.csv"
)
MANUAL_REVIEW_OVERRIDE_JSON = SECTOR_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_REVIEW_OVERRIDE_CSV = SECTOR_DIR / "outputs" / "manual_product_review_overrides.csv"
COMPUTER_HARDWARE_MANUAL_REVIEW_OVERRIDE_JSON = (
    COMPUTER_HARDWARE_DIR / "outputs" / "manual_product_review_overrides.json"
)
COMPUTER_HARDWARE_MANUAL_REVIEW_OVERRIDE_CSV = (
    COMPUTER_HARDWARE_DIR / "outputs" / "manual_product_review_overrides.csv"
)
SECTOR_REVENUE_OVERRIDE_JSON = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"
SECTOR_REVENUE_OVERRIDE_CSV = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.csv"

SOURCE_SUBSECTOR_CODE = "10102030"
SOURCE_SUBSECTOR_LABEL = "Computer Hardware"

DECISION_BY_CORRECTED_CODE = {
    "10102010": "reclassify_to_10102010_semiconductors",
    "10102015": "reclassify_to_10102015_electronic_components",
    "10102020": "reclassify_to_10102020_production_technology_equipment",
    "10102030": "keep_current",
}

PRODUCT_REVIEW_OVERRIDE_FIELDS = [
    "ticker",
    "company_name",
    "source_subsector_code",
    "source_subsector_label",
    "manual_review_status",
    "manual_decision_raw",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "manual_corrected_subsector_code",
    "manual_corrected_subsector_label",
    "manual_confidence",
    "manual_revenue_source_override",
    "manual_product_entity_additions",
    "manual_comparable_notes",
    "manual_source_urls",
    "manual_reviewer_notes",
    "review_priority",
    "review_scope",
    "smart_review_reasons",
    "source_file",
    "reviewed_at",
]


def import_manual_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import manual review rows into accuracy, product, and revenue override layers."""
    source_file = source_file.expanduser().resolve()
    rows = load_review_rows(source_file)
    write_csv(INPUT_COPY_PATH, rows, list(rows[0].keys()) if rows else [])

    manual_records = [manual_accuracy_record(row, source_file) for row in rows if clean(row.get("ticker"))]
    product_override_records = [product_review_override_record(row, source_file) for row in rows if clean(row.get("ticker"))]
    revenue_override_records = [revenue_override_record(row, source_file) for row in rows if clean(row.get("ticker"))]

    merged_manual_records = merge_manual_accuracy_records(manual_records)
    write_manual_accuracy_outputs(merged_manual_records, source_file)
    write_product_review_override_outputs(product_override_records, source_file)
    write_revenue_override_outputs(revenue_override_records, source_file)

    return {
        "source_file": str(source_file),
        "input_row_count": len(rows),
        "manual_accuracy_record_count": len(manual_records),
        "product_override_record_count": len(product_override_records),
        "revenue_override_record_count": len(revenue_override_records),
        "decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in manual_records)),
        "manual_status_counts": dict(Counter(record["manual_accuracy_review_status"] for record in manual_records)),
        "effective_scope_counts": dict(Counter(record["manual_effective_scope_status"] for record in manual_records)),
        "revenue_granularity_counts": dict(
            Counter(record["manual_revenue_granularity"] for record in revenue_override_records)
        ),
    }


def load_review_rows(source_file: Path) -> list[dict[str, str]]:
    """Load the Completed Review sheet from the workbook."""
    if source_file.suffix.lower() == ".csv":
        return load_csv(source_file)
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to import the manual review workbook") from exc

    workbook = openpyxl.load_workbook(source_file, read_only=False, data_only=True)
    if "Completed Review" not in workbook.sheetnames:
        raise ValueError("Workbook does not contain a 'Completed Review' sheet")
    worksheet = workbook["Completed Review"]
    headers = [clean(worksheet.cell(1, column).value) for column in range(1, worksheet.max_column + 1)]
    rows = []
    for values in worksheet.iter_rows(min_row=2, values_only=True):
        row = {header: clean(value) for header, value in zip(headers, values) if header}
        if clean(row.get("ticker")):
            rows.append(row)
    return rows


def manual_accuracy_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Normalize one Computer Hardware manual row into the shared manual schema."""
    ticker = clean(row.get("ticker")).upper()
    corrected_code_raw = clean(row.get("manual_corrected_subsector_code"))
    corrected_code = normalized_corrected_code(row)
    decision = normalize_manual_decision(clean_code(row.get("manual_decision")), corrected_code_raw, corrected_code)
    corrected_label = normalized_corrected_label(row, corrected_code, decision)
    fit_status = normalized_fit_status(decision, corrected_code)
    issue_note = " | ".join(
        value
        for value in [
            clean(row.get("smart_review_reasons")),
            clean(row.get("manual_comparable_notes")),
            clean(row.get("manual_reviewer_notes")),
        ]
        if value
    )
    evidence_summary = " | ".join(
        value
        for value in [
            clean(row.get("manual_revenue_source_override")),
            clean(row.get("manual_product_entity_additions")),
        ]
        if value
    )
    recommended_action = " | ".join(
        value
        for value in [
            clean(row.get("manual_reviewer_notes")),
            clean(row.get("manual_revenue_source_override")),
        ]
        if value
    )
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SOURCE_SUBSECTOR_CODE,
        "source_subsector_label": SOURCE_SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("review_priority")),
        "source_pipeline_consistency_score": clean(row.get("quality_score")),
        "manual_accuracy_review_status": manual_status_for_decision(decision, corrected_code),
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": effective_scope_status(decision, corrected_code, SOURCE_SUBSECTOR_CODE),
        "corrected_subsector_code": corrected_code,
        "corrected_subsector_label": corrected_label,
        "corrected_fit_status": fit_status,
        "manual_confidence": clean(row.get("manual_confidence")),
        "review_severity": review_severity(decision, corrected_code),
        "manual_evidence_summary": evidence_summary,
        "manual_issue_note": issue_note,
        "recommended_corrective_action_manual": recommended_action,
        "source_urls": clean(row.get("manual_source_urls")),
        "source_ref_notes": clean(row.get("manual_source_urls")),
        "second_pass_review_status": "computer_hardware_manual_accuracy_review_imported",
        "second_pass_change_type": "manual_active_unreviewed_resolution",
        "second_pass_audit_note": issue_note,
        "second_pass_reviewer_confidence": clean(row.get("manual_confidence")),
        "second_pass_needs_followup": "No",
        "third_pass_audit_verdict": "PASS",
        "third_pass_change_type": "computer_hardware_manual_accuracy_review",
        "third_pass_final_decision": decision,
        "third_pass_final_subsector_code": corrected_code,
        "third_pass_final_subsector_label": corrected_label,
        "third_pass_final_fit_status": fit_status,
        "third_pass_audit_note": issue_note or evidence_summary,
        "third_pass_confidence": clean(row.get("manual_confidence")),
        "third_pass_needs_followup": "No",
        "third_pass_reviewed_at": date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def normalized_corrected_code(row: dict[str, str]) -> str:
    """Return the corrected code expected by the shared manual taxonomy."""
    raw_decision = clean_code(row.get("manual_decision"))
    raw_code = clean(row.get("manual_corrected_subsector_code"))
    if raw_decision == "reference_only_not_core":
        return SOURCE_SUBSECTOR_CODE
    if raw_code == "REFERENCE_ONLY":
        return SOURCE_SUBSECTOR_CODE
    return raw_code or SOURCE_SUBSECTOR_CODE


def normalized_corrected_label(row: dict[str, str], corrected_code: str, decision: str) -> str:
    """Return a corrected label aligned to the shared completed-subsector vocabulary."""
    if decision.startswith("downgrade_to_adjacent"):
        return SOURCE_SUBSECTOR_LABEL
    return clean(row.get("manual_corrected_subsector_label")) or label_for_code(corrected_code)


def normalize_manual_decision(raw_decision: str, raw_corrected_code: str, corrected_code: str) -> str:
    """Map workbook-specific decisions into the shared manual decision taxonomy."""
    if raw_decision == "keep_current":
        return "keep_current"
    if raw_decision == "reference_only_not_core" or raw_corrected_code == "REFERENCE_ONLY":
        return "downgrade_to_adjacent_product_fit"
    if raw_decision == "replace_subsector":
        if corrected_code in DECISION_BY_CORRECTED_CODE:
            return DECISION_BY_CORRECTED_CODE[corrected_code]
        return "reclassify_out_of_current_subsector"
    return raw_decision or "keep_current"


def normalized_fit_status(decision: str, corrected_code: str) -> str:
    """Return shared fit status from the normalized decision."""
    if decision == "keep_current" and corrected_code == SOURCE_SUBSECTOR_CODE:
        return "core_subsector"
    if decision.startswith("downgrade_to_adjacent"):
        return "adjacent_product_fit"
    if corrected_code.startswith("101020"):
        return "core_subsector"
    return "lane_mismatch_review"


def manual_status_for_decision(decision: str, corrected_code: str) -> str:
    """Return shared manual review status."""
    if decision == "keep_current" or (decision in DECISION_BY_CORRECTED_CODE.values() and corrected_code == SOURCE_SUBSECTOR_CODE):
        return "manual_validated_keep"
    if decision.startswith("downgrade_to_adjacent"):
        return "manual_validated_adjacent_reference"
    return "manual_correction_required"


def review_severity(decision: str, corrected_code: str) -> str:
    """Classify manual review severity using existing completed-subsector conventions."""
    if decision == "keep_current" and corrected_code == SOURCE_SUBSECTOR_CODE:
        return "ok"
    if decision.startswith("downgrade_to_adjacent"):
        return "minor"
    return "major"


def product_review_override_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build an audit/product override record used by product-entity generation."""
    corrected_code = normalized_corrected_code(row)
    decision = normalize_manual_decision(
        clean_code(row.get("manual_decision")),
        clean(row.get("manual_corrected_subsector_code")),
        corrected_code,
    )
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SOURCE_SUBSECTOR_CODE,
        "source_subsector_label": SOURCE_SUBSECTOR_LABEL,
        "manual_review_status": clean(row.get("manual_review_status")),
        "manual_decision_raw": clean(row.get("manual_decision")),
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": effective_scope_status(decision, corrected_code, SOURCE_SUBSECTOR_CODE),
        "manual_corrected_subsector_code": corrected_code,
        "manual_corrected_subsector_label": normalized_corrected_label(row, corrected_code, decision),
        "manual_confidence": clean(row.get("manual_confidence")),
        "manual_revenue_source_override": clean(row.get("manual_revenue_source_override")),
        "manual_product_entity_additions": clean(row.get("manual_product_entity_additions")),
        "manual_comparable_notes": clean(row.get("manual_comparable_notes")),
        "manual_source_urls": clean(row.get("manual_source_urls")),
        "manual_reviewer_notes": clean(row.get("manual_reviewer_notes")),
        "review_priority": clean(row.get("review_priority")),
        "review_scope": clean(row.get("review_scope")),
        "smart_review_reasons": clean(row.get("smart_review_reasons")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def revenue_override_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Build a sector-level manual revenue/product note record."""
    notes = " | ".join(
        f"{label}: {value}"
        for label, value in [
            ("Revenue", clean(row.get("manual_revenue_source_override"))),
            ("Product entities", clean(row.get("manual_product_entity_additions"))),
            ("Comparable", clean(row.get("manual_comparable_notes"))),
            ("Reviewer", clean(row.get("manual_reviewer_notes"))),
        ]
        if value
    )
    top_source_names = manual_top_source_names(row)
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "active_subsector_code": SOURCE_SUBSECTOR_CODE,
        "active_subsector_label": SOURCE_SUBSECTOR_LABEL,
        "gap_priority": clean(row.get("review_priority")) or "manual_active_review",
        "gap_reasons": clean(row.get("smart_review_reasons")),
        "existing_revenue_granularity": clean(row.get("revenue_disclosure_level")),
        "manual_revenue_granularity": manual_revenue_granularity(row),
        "manual_source_1_revenue": manual_source_1_revenue(row),
        "manual_source_2_revenue": "",
        "manual_source_3_revenue": "",
        "manual_source_urls": clean(row.get("manual_source_urls")),
        "manual_notes": notes,
        "top_revenue_sources": " ; ".join(f"#{index + 1} {name}" for index, name in enumerate(top_source_names)),
        "llm_revenue_reasoning_result_status": "manual_review_imported",
        "llm_revenue_reasoning_result_confidence": clean(row.get("manual_confidence")),
        "llm_revenue_reasoning_result_summary": clean(row.get("manual_revenue_source_override")),
        "llm_revenue_reasoning_result_flags": "computer_hardware_manual_accuracy_review_connected",
        "manual_revenue_override_status": "manual_review_filled",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_top_source_names(row: dict[str, str]) -> list[str]:
    """Return reviewed source names for the manual revenue override note."""
    text = clean(row.get("manual_revenue_source_override"))
    lower = text.lower()
    if "total" in lower and ("not disclosed" in lower or "no reliable" in lower or "only" in lower):
        return ["Total revenue / net sales"]
    segment_match = re.search(
        r"(?:revenue sources?|operating markets?|segments?|business(?:es)?|business lines?)\s*:\s*([^.;]+)",
        text,
        flags=re.IGNORECASE,
    )
    if segment_match:
        names = split_review_items(segment_match.group(1))
        if names:
            return names[:3]
    product_revenue_match = re.search(
        r"use\s+(?:product\s+)?revenue\s+(?:from|for)\s+([^.;]+)",
        text,
        flags=re.IGNORECASE,
    )
    if product_revenue_match:
        return [source_name_from_phrase(product_revenue_match.group(1))]
    segment_revenue_match = re.search(
        r"use\s+segment\s+revenue\s+for\s+([^.;]+)",
        text,
        flags=re.IGNORECASE,
    )
    if segment_revenue_match:
        names = split_review_items(segment_revenue_match.group(1))
        return [source_name_from_phrase(" / ".join(names))]
    product_sales_match = re.search(
        r"use\s+(.+?)\s+(?:product\s+)?sales",
        text,
        flags=re.IGNORECASE,
    )
    if product_sales_match:
        return [source_name_from_phrase(product_sales_match.group(1))]
    return []


def source_name_from_phrase(value: Any) -> str:
    """Clean a manual source phrase into a displayable revenue-source name."""
    text = clean(value).strip(" .;:")
    text = re.split(r";\s*(?:remove|exclude|delete|drop)\b", text, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    text = re.sub(r"\s+if\s+available$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\s+revenue$", "", text, flags=re.IGNORECASE).strip()
    return text[:1].upper() + text[1:] if text else ""


def manual_source_1_revenue(row: dict[str, str]) -> str:
    """Return a conservative manual revenue display when the review says not to split."""
    text = clean(row.get("manual_revenue_source_override"))
    lower = text.lower()
    if "not disclosed" in lower or "no reliable sku" in lower or "sku-level" in lower:
        return "not separately disclosed by product/SKU; see manual review note"
    return ""


def manual_revenue_granularity(row: dict[str, str]) -> str:
    """Map current and reviewed disclosure language to existing granularity tags."""
    text = f"{row.get('revenue_disclosure_level', '')} {row.get('manual_revenue_source_override', '')}".lower()
    if "segment" in text or "business line" in text:
        return "segment_or_business_line"
    if "product_or_service_line" in text or "product-line" in text or "product line" in text:
        return "product_or_service_line"
    if "single" in text or "total revenue" in text or "total net sales" in text:
        return "single_revenue_line"
    if "product_context_only" in text or "not separately disclosed" in text:
        return "product_context_only_no_product_revenue_disclosure"
    if "mixed" in text or "unclear" in text:
        return "mixed_or_unclear_revenue_disclosure"
    return clean(row.get("revenue_disclosure_level")) or "manual_reviewed"


def merge_manual_accuracy_records(new_records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Merge Computer Hardware manual records into the existing global registry."""
    existing_records = []
    if MANUAL_ACCURACY_JSON_PATH.exists():
        existing_records = load_json(MANUAL_ACCURACY_JSON_PATH).get("records", [])
    merged = {
        (clean(record.get("ticker")).upper(), clean(record.get("source_subsector_code"))): normalize_manual_fields(record)
        for record in existing_records
        if clean(record.get("ticker"))
    }
    for record in new_records:
        merged[(record["ticker"].upper(), record["source_subsector_code"])] = normalize_manual_fields(record)
    return sorted(merged.values(), key=lambda record: (record.get("source_subsector_code", ""), record.get("ticker", "")))


def write_manual_accuracy_outputs(records: list[dict[str, str]], source_file: Path) -> None:
    """Write global and per-subsector manual accuracy registries."""
    payload = {
        "registry_id": "technology_hardware_completed_subsectors_manual_accuracy_review_v1",
        "status": "generated_with_computer_hardware_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in records)),
        "review_status_counts": dict(Counter(record["manual_accuracy_review_status"] for record in records)),
        "effective_scope_counts": dict(Counter(record["manual_effective_scope_status"] for record in records)),
        "severity_counts": dict(Counter(record["review_severity"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_ACCURACY_JSON_PATH, payload)
    write_csv(MANUAL_ACCURACY_CSV_PATH, records, MANUAL_ACCURACY_FIELDS)
    correction_records = [
        record
        for record in records
        if record.get("manual_accuracy_review_status") in {"manual_correction_required", "manual_followup_recommended"}
    ]
    write_json(
        MANUAL_CORRECTION_JSON_PATH,
        {
            "queue_id": "technology_hardware_completed_subsectors_manual_accuracy_correction_queue_v1",
            "status": "generated",
            "record_count": len(correction_records),
            "records": correction_records,
        },
    )
    write_csv(MANUAL_CORRECTION_CSV_PATH, correction_records, MANUAL_ACCURACY_FIELDS)

    by_subsector: dict[str, list[dict[str, str]]] = {}
    for record in records:
        by_subsector.setdefault(record["source_subsector_code"], []).append(record)
    for config in SUBSECTORS:
        subset = by_subsector.get(config["code"], [])
        correction_subset = [
            record
            for record in subset
            if record.get("manual_accuracy_review_status") in {"manual_correction_required", "manual_followup_recommended"}
        ]
        write_json(
            config["dir"] / "outputs" / "manual_accuracy_review_registry.json",
            {
                **{key: value for key, value in payload.items() if key != "records"},
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "record_count": len(subset),
                "records": subset,
            },
        )
        write_csv(config["dir"] / "outputs" / "manual_accuracy_review_registry.csv", subset, MANUAL_ACCURACY_FIELDS)
        write_json(
            config["dir"] / "outputs" / "manual_accuracy_correction_queue.json",
            {
                "queue_id": f"{config['code']}_manual_accuracy_correction_queue_v1",
                "status": "generated",
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "record_count": len(correction_subset),
                "records": correction_subset,
            },
        )
        write_csv(config["dir"] / "outputs" / "manual_accuracy_correction_queue.csv", correction_subset, MANUAL_ACCURACY_FIELDS)


def write_product_review_override_outputs(records: list[dict[str, str]], source_file: Path) -> None:
    """Write Computer Hardware manual product/revenue/comparable review notes."""
    existing_records = []
    if MANUAL_REVIEW_OVERRIDE_JSON.exists():
        existing_records = load_json(MANUAL_REVIEW_OVERRIDE_JSON).get("records", [])
    merged = {
        (clean(record.get("ticker")).upper(), clean(record.get("source_subsector_code"))): {
            field: clean(record.get(field)) for field in PRODUCT_REVIEW_OVERRIDE_FIELDS
        }
        for record in existing_records
        if clean(record.get("ticker"))
    }
    for record in records:
        merged[(record["ticker"].upper(), record["source_subsector_code"])] = record
    merged_records = sorted(merged.values(), key=lambda item: (item.get("source_subsector_code", ""), item.get("ticker", "")))
    payload = {
        "override_id": "technology_hardware_manual_product_review_overrides_v1",
        "status": "generated_with_computer_hardware_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(merged_records),
        "records": merged_records,
    }
    write_json(MANUAL_REVIEW_OVERRIDE_JSON, payload)
    write_csv(MANUAL_REVIEW_OVERRIDE_CSV, merged_records, PRODUCT_REVIEW_OVERRIDE_FIELDS)
    computer_hardware_records = [record for record in merged_records if record["source_subsector_code"] == SOURCE_SUBSECTOR_CODE]
    write_json(
        COMPUTER_HARDWARE_MANUAL_REVIEW_OVERRIDE_JSON,
        {
            **{key: value for key, value in payload.items() if key != "records"},
            "subsector_code": SOURCE_SUBSECTOR_CODE,
            "subsector_label": SOURCE_SUBSECTOR_LABEL,
            "record_count": len(computer_hardware_records),
            "records": computer_hardware_records,
        },
    )
    write_csv(COMPUTER_HARDWARE_MANUAL_REVIEW_OVERRIDE_CSV, computer_hardware_records, PRODUCT_REVIEW_OVERRIDE_FIELDS)


def write_revenue_override_outputs(records: list[dict[str, str]], source_file: Path) -> None:
    """Merge Computer Hardware manual revenue notes into the sector override layer."""
    existing_records = []
    if SECTOR_REVENUE_OVERRIDE_JSON.exists():
        existing_records = load_json(SECTOR_REVENUE_OVERRIDE_JSON).get("records", [])
    merged = {
        (clean(record.get("ticker")).upper(), clean(record.get("active_subsector_code"))): {
            field: clean(record.get(field)) for field in REVENUE_OVERRIDE_FIELDS
        }
        for record in existing_records
        if clean(record.get("ticker"))
    }
    for record in records:
        merged[(record["ticker"].upper(), record["active_subsector_code"])] = record
    merged_records = sorted(merged.values(), key=lambda item: (item.get("active_subsector_code", ""), item.get("ticker", "")))
    payload = {
        "override_id": "technology_hardware_completed_subsectors_manual_revenue_top3_overrides_v1",
        "status": "generated_with_computer_hardware_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(merged_records),
        "granularity_counts": dict(Counter(record.get("manual_revenue_granularity", "") for record in merged_records)),
        "records": merged_records,
    }
    write_json(SECTOR_REVENUE_OVERRIDE_JSON, payload)
    write_csv(SECTOR_REVENUE_OVERRIDE_CSV, merged_records, REVENUE_OVERRIDE_FIELDS)

    by_subsector: dict[str, list[dict[str, str]]] = {}
    for record in merged_records:
        by_subsector.setdefault(record.get("active_subsector_code", ""), []).append(record)
    for config in SUBSECTORS:
        subset = by_subsector.get(config["code"], [])
        write_json(
            config["dir"] / "outputs" / "manual_revenue_top3_overrides.json",
            {
                "override_id": f"{config['code']}_manual_revenue_top3_overrides_v1",
                "status": payload["status"],
                "source_file": str(source_file),
                "generated_at": payload["generated_at"],
                "record_count": len(subset),
                "records": subset,
            },
        )
        write_csv(config["dir"] / "outputs" / "manual_revenue_top3_overrides.csv", subset, REVENUE_OVERRIDE_FIELDS)


def label_for_code(code: str) -> str:
    """Return known label for a subsector code."""
    labels = {
        "10101010": "Computer Services",
        "10101015": "Software",
        "10102010": "Semiconductors",
        "10102015": "Electronic Components",
        "10102020": "Production Technology Equipment",
        "10102030": "Computer Hardware",
    }
    return labels.get(code, "")


def split_review_items(value: Any) -> list[str]:
    """Split a manual-review list into item strings."""
    return [clean(part) for part in re.split(r"[|;,]", str(value or "")) if clean(part)]


def normalize_manual_fields(record: dict[str, Any]) -> dict[str, str]:
    """Ensure a manual record has every shared field."""
    return {field: clean(record.get(field)) for field in MANUAL_ACCURACY_FIELDS}


def clean(value: Any) -> str:
    """Clean text."""
    return " ".join(str(value or "").replace("\ufeff", "").replace("\n", " ").split()).strip()


def clean_code(value: Any) -> str:
    """Normalize code-like fields."""
    return clean(value).lower().replace(" ", "_").replace("-", "_")


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [{key: clean(value) for key, value in row.items()} for row in csv.DictReader(handle)]


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-file", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    summary = import_manual_review(args.source_file)
    print("Computer Hardware manual review imported.")
    print("Input rows:", summary["input_row_count"])
    print("Manual accuracy records:", summary["manual_accuracy_record_count"])
    print("Product override records:", summary["product_override_record_count"])
    print("Revenue override records:", summary["revenue_override_record_count"])
    print("Decision counts:", summary["decision_counts"])
    print("Manual statuses:", summary["manual_status_counts"])
    print("Effective scopes:", summary["effective_scope_counts"])


if __name__ == "__main__":
    main()
