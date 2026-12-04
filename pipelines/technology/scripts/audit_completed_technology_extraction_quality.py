"""Audit whether completed Technology outputs contain real revenue/product extraction."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR


TECHNOLOGY_DIR = BASE_DIR / "technology"
OUTPUTS_DIR = TECHNOLOGY_DIR / "outputs"
HARDWARE_DIR = TECHNOLOGY_DIR / "sectors" / "101020_technology_hardware_and_equipment"
SOFTWARE_SERVICES_DIR = TECHNOLOGY_DIR / "sectors" / "101010_software_and_computer_services"

SUMMARY_PATH = OUTPUTS_DIR / "completed_technology_extraction_quality_summary.csv"
ISSUES_PATH = OUTPUTS_DIR / "completed_technology_extraction_quality_issues.csv"
REVIEW_QUEUE_PATH = OUTPUTS_DIR / "completed_technology_extraction_quality_review_queue.csv"
AUDIT_JSON_PATH = OUTPUTS_DIR / "completed_technology_extraction_quality_audit.json"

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
]

SOURCE_FIELDS = [
    "source_1_name",
    "source_2_name",
    "source_3_name",
]

ENTITY_FIELDS = [
    "product_entities",
    "named_products",
    "source_1_products",
    "source_2_products",
    "source_3_products",
    "product_entity_one_sentence_descriptions",
]

SOURCE_HARD_NOISE_PATTERNS = [
    ("source_exact_table_scaffold", re.compile(r"^(?:segment|reportable|total|other)$", re.IGNORECASE)),
    (
        "source_accounting_or_non_revenue",
        re.compile(
            r"borrowings?|spend volume|sales and marketing|general and administrative|"
            r"common stock|preferred stock|warrant|debt|cash flows?|current portion|non-current portion|"
            r"customer deposits?|maturities|short-term investments?|interest expense|operating income|net income|"
            r"cost of revenue|cost of sales|refinancing transactions?|redemption of cryptocurrency|future contracts?|"
            r"fast-moving consumer goods|fmcg",
            re.IGNORECASE,
        ),
    ),
]

SOURCE_CONTEXT_WARNING_PATTERNS = [
    (
        "source_geography_or_customer_context",
        re.compile(
            r"geographic revenue only|geograph|u\.s\.|united states|international|emea|europe|asia|china|"
            r"top customer|customer concentration|end-customer concentration|related[- ]party|strategic-customer|"
            r"federal government",
            re.IGNORECASE,
        ),
    ),
    (
        "source_revenue_recognition_context",
        re.compile(
            r"transferred over time|transferred at a point in time|goods and services transferred|"
            r"remaining performance obligations|contract liabilities|deferred revenue",
            re.IGNORECASE,
        ),
    ),
]

ENTITY_HARD_NOISE_PATTERNS = [
    (
        "entity_manual_note_leakage",
        re.compile(
            r"keep as|do not treat|do not use|machine source|machine output|machine product|"
            r"source_[123]|source [123]|not revenue|not a reportable|kpi,? not|"
            r"replace_extracted_sources|replace_old_values|usable_after_normalization|usable_with_caution|"
            r"filing says|total revenue was|original \$|"
            r"non-service revenue|interest on funds|not independent product source|strategic-customer revenue|"
            r"revenue type disaggregation|not a peer lane|separate from service revenue|"
            r"\b(?:rmb|usd|eur|gbp)\s?\d+(?:\.\d+)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "entity_accounting_or_non_product",
        re.compile(
            r"borrowings?|debt|liabilit|assets?|cash flows?|shareholder|stockholder|common stock|"
            r"preferred stock|warrant|dividend|interest expense|interest income|other income|other expense|"
            r"income tax|restructuring|depreciation|amortization|operating income|net income|loss from|"
            r"cost of revenue|cost of sales|sales and marketing|general and administrative|research and development|"
            r"customer deposits?|current portion|non-current portion|sales and maturities|short-term investments?|"
            r"spend volume|redemption of cryptocurrency|future contracts?|fast-moving consumer goods|fmcg|"
            r"non-service revenue|interest on funds|not independent product source|strategic-customer revenue|"
            r"revenue type disaggregation|not a peer lane|separate from service revenue|"
            r"\b(?:rmb|usd|eur|gbp)\s?\d+(?:\.\d+)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "entity_revenue_recognition_scaffold",
        re.compile(
            r"transferred over time|transferred at a point in time|goods and services transferred|"
            r"contract liabilities|remaining performance obligations|deferred revenue|as_reported",
            re.IGNORECASE,
        ),
    ),
    (
        "entity_geography_customer_context",
        re.compile(
            r"geographic revenue only|customer concentration|end-customer concentration|related[- ]party|"
            r"strategic-customer|no product-line split|not product-line split",
            re.IGNORECASE,
        ),
    ),
]

SUMMARY_FIELDS = [
    "subsector_code",
    "subsector_label",
    "row_count",
    "active_row_count",
    "manual_reviewed_rate",
    "required_fail_count",
    "target_warning_count",
    "audit_note_count",
    "source_hard_noise_active_count",
    "source_context_warning_active_count",
    "entity_hard_noise_active_count",
    "issue_class_counts",
    "status",
]

ISSUE_FIELDS = [
    "severity",
    "issue_class",
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "effective_scope_status",
    "manual_accuracy_review_status",
    "manual_revenue_override_status",
    "field_name",
    "field_value",
    "matched_text",
    "why_it_matters",
    "suggested_action",
]


def audit_extraction_quality() -> dict[str, Any]:
    """Run extraction-quality audit across completed Technology subsectors."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    all_issues = []
    summaries = []
    for config in SUBSECTORS:
        rows = load_csv(config["dir"] / "outputs" / config["final_csv_name"])
        issues = []
        for row in rows:
            issues.extend(row_issues(config, row))
        all_issues.extend(issues)
        summaries.append(summary_row(config, rows, issues))

    review_queue = [
        issue
        for issue in all_issues
        if issue["severity"] in {"required", "target"}
    ]
    write_csv(SUMMARY_PATH, summaries, SUMMARY_FIELDS)
    write_csv(ISSUES_PATH, all_issues, ISSUE_FIELDS)
    write_csv(REVIEW_QUEUE_PATH, review_queue, ISSUE_FIELDS)

    required_fail_count = sum(1 for issue in all_issues if issue["severity"] == "required")
    target_warning_count = sum(1 for issue in all_issues if issue["severity"] == "target")
    payload = {
        "audit_id": "completed_technology_extraction_quality_v1",
        "status": "pass_required" if required_fail_count == 0 else "required_gaps_found",
        "generated_at": date.today().isoformat(),
        "subsector_count": len(SUBSECTORS),
        "required_fail_count": required_fail_count,
        "target_warning_count": target_warning_count,
        "audit_note_count": sum(1 for issue in all_issues if issue["severity"] == "audit_note"),
        "summary_path": str(SUMMARY_PATH.relative_to(BASE_DIR)),
        "issues_path": str(ISSUES_PATH.relative_to(BASE_DIR)),
        "review_queue_path": str(REVIEW_QUEUE_PATH.relative_to(BASE_DIR)),
        "summaries": summaries,
    }
    write_json(AUDIT_JSON_PATH, payload)
    return payload


def row_issues(config: dict[str, str], row: dict[str, str]) -> list[dict[str, str]]:
    """Return extraction-quality issues for one final row."""
    issues = []
    active = is_active_scope(row)
    for field in SOURCE_FIELDS:
        value = clean(row.get(field))
        if not value:
            continue
        for issue_class, pattern in SOURCE_HARD_NOISE_PATTERNS:
            if match := pattern.search(value):
                severity = "target" if issue_class == "source_exact_table_scaffold" and active else "required" if active else "audit_note"
                issues.append(issue_row(config, row, field, value, issue_class, match.group(0), severity))
        for issue_class, pattern in SOURCE_CONTEXT_WARNING_PATTERNS:
            if match := pattern.search(value):
                issues.append(issue_row(config, row, field, value, issue_class, match.group(0), "target" if active else "audit_note"))
    for field in ENTITY_FIELDS:
        value = clean(row.get(field))
        if not value:
            continue
        for issue_class, pattern in ENTITY_HARD_NOISE_PATTERNS:
            if match := pattern.search(value):
                severity = "target" if active else "audit_note"
                issues.append(issue_row(config, row, field, value, issue_class, match.group(0), severity))
    return dedupe_issues(issues)


def issue_row(
    config: dict[str, str],
    row: dict[str, str],
    field: str,
    value: str,
    issue_class: str,
    matched: str,
    severity: str,
) -> dict[str, str]:
    """Build one issue row."""
    return {
        "severity": severity,
        "issue_class": issue_class,
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "ticker": clean(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "effective_scope_status": clean(row.get("effective_scope_status")),
        "manual_accuracy_review_status": clean(row.get("manual_accuracy_review_status")),
        "manual_revenue_override_status": clean(row.get("manual_revenue_override_status")),
        "field_name": field,
        "field_value": value[:500],
        "matched_text": matched,
        "why_it_matters": why_it_matters(issue_class),
        "suggested_action": suggested_action(issue_class),
    }


def why_it_matters(issue_class: str) -> str:
    """Explain an issue class."""
    if issue_class.startswith("source_"):
        return "Revenue source fields should describe product/service/segment revenue, not accounting, KPI, geography, or table-scaffold rows."
    return "Product/entity fields should contain products, platforms, service lines, or product families, not reviewer notes or non-product disclosure text."


def suggested_action(issue_class: str) -> str:
    """Return suggested remediation."""
    if issue_class == "source_accounting_or_non_revenue":
        return "Replace with operating product/service/segment revenue source or mark as non-model metadata."
    if issue_class == "source_exact_table_scaffold":
        return "Replace generic table label with the actual segment/product/service name."
    if issue_class.startswith("source_geography") or issue_class.startswith("source_revenue"):
        return "Keep only as context/metadata unless no product/service split exists; do not use as product-source peer anchor."
    if issue_class == "entity_manual_note_leakage":
        return "Tighten manual-product import so reviewer notes do not become entities; rebuild product entity layer."
    return "Filter from product entity summary or send to manual product/entity cleanup review."


def summary_row(config: dict[str, str], rows: list[dict[str, str]], issues: list[dict[str, str]]) -> dict[str, str]:
    """Build one subsector summary row."""
    active_rows = [row for row in rows if is_active_scope(row)]
    required = [issue for issue in issues if issue["severity"] == "required"]
    target = [issue for issue in issues if issue["severity"] == "target"]
    notes = [issue for issue in issues if issue["severity"] == "audit_note"]
    issue_counts = Counter(issue["issue_class"] for issue in issues)
    manual_reviewed = sum(1 for row in rows if clean(row.get("manual_accuracy_review_status")))
    return {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "row_count": str(len(rows)),
        "active_row_count": str(len(active_rows)),
        "manual_reviewed_rate": f"{manual_reviewed / len(rows):.4f}" if rows else "0.0000",
        "required_fail_count": str(len(required)),
        "target_warning_count": str(len(target)),
        "audit_note_count": str(len(notes)),
        "source_hard_noise_active_count": str(sum(1 for issue in issues if issue["severity"] == "required" and issue["issue_class"].startswith("source_"))),
        "source_context_warning_active_count": str(sum(1 for issue in target if issue["issue_class"].startswith("source_"))),
        "entity_hard_noise_active_count": str(sum(1 for issue in issues if issue["severity"] in {"required", "target"} and issue["issue_class"].startswith("entity_"))),
        "issue_class_counts": " | ".join(f"{key}:{value}" for key, value in sorted(issue_counts.items())),
        "status": "pass_required" if not required else "required_gaps_found",
    }


def is_active_scope(row: dict[str, str]) -> bool:
    """Return whether row is active product-display scope."""
    return clean(row.get("effective_scope_status")) in {
        "current_subsector_validated",
        "machine_classification_unreviewed",
    }


def dedupe_issues(issues: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe repeated pattern hits for the same row/field/class."""
    output = []
    seen = set()
    for issue in issues:
        key = (
            issue["severity"],
            issue["issue_class"],
            issue["subsector_code"],
            issue["ticker"],
            issue["field_name"],
            issue["matched_text"].lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        output.append(issue)
    return output


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV."""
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


def clean(value: Any) -> str:
    """Normalize text."""
    return " ".join(str(value or "").replace("\n", " ").split())


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    payload = audit_extraction_quality()
    print("Completed Technology extraction-quality audit written.")
    print("status:", payload["status"])
    print("required_fail_count:", payload["required_fail_count"])
    print("target_warning_count:", payload["target_warning_count"])
    print("summary:", str(SUMMARY_PATH.relative_to(BASE_DIR)))
    print("issues:", str(ISSUES_PATH.relative_to(BASE_DIR)))
    print("review_queue:", str(REVIEW_QUEUE_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
