"""Import filled Production Technology Equipment manual review into the pipeline."""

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
from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
PTE_DIR = SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment"
DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "production_technology_equipment_active_unreviewed_manual_review_FILLED.csv"
INPUT_COPY_PATH = SECTOR_DIR / "inputs" / "production_technology_equipment_active_unreviewed_manual_review_FILLED.csv"
PTE_REVENUE_OVERRIDE_PATH = PTE_DIR / "review" / "revenue_product_manual_overrides.json"
PTE_REVENUE_OVERRIDE_CSV_PATH = PTE_DIR / "review" / "revenue_product_manual_overrides.csv"
SECTOR_REVENUE_OVERRIDE_PATH = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"
SECTOR_REVENUE_OVERRIDE_CSV_PATH = SECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.csv"

SOURCE_SUBSECTOR_CODE = "10102020"
SOURCE_SUBSECTOR_LABEL = "Production Technology Equipment"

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

DECISION_BY_CORRECTED_CODE = {
    "10102010": "reclassify_to_10102010_semiconductors",
    "10102015": "reclassify_to_10102015_electronic_components",
    "10102020": "keep_current",
    "10102030": "reclassify_to_10102030_computer_hardware",
}

REVENUE_SOURCE_PLANS = {
    "LITE": {
        "granularity": "segment_or_business_line",
        "sources": [
            {
                "name": "Cloud & Networking",
                "revenue_display": "$1,410.8m",
                "revenue": 1410.8,
                "products": ["optical transceivers", "optical components", "wavelength-management products"],
                "description": "Cloud and networking optical products, including transceivers and optical components, dominate Lumentum revenue.",
            },
            {
                "name": "Industrial Technology",
                "revenue_display": "$234.2m",
                "revenue": 234.2,
                "products": ["commercial lasers", "industrial lasers", "laser subsystems"],
                "description": "Industrial Technology includes commercial lasers used in precise manufacturing and machine-tool applications.",
            },
        ],
    },
    "KEYS": {
        "granularity": "segment_or_business_line",
        "sources": [
            {
                "name": "Communications Solutions Group",
                "revenue_display": "$3,726m",
                "revenue": 3726.0,
                "products": ["network test equipment", "signal analyzers", "PathWave software"],
                "description": "Communications Solutions Group provides electronic design, emulation, and test solutions for communications and electronics customers.",
            },
            {
                "name": "Electronic Industrial Solutions Group",
                "revenue_display": "$1,649m",
                "revenue": 1649.0,
                "products": ["oscilloscopes", "electronic test instruments", "design validation software"],
                "description": "Electronic Industrial Solutions Group provides test and measurement instruments and software for industrial and semiconductor validation workflows.",
            },
        ],
    },
    "TDY": {
        "granularity": "segment_or_business_line",
        "sources": [
            {
                "name": "Digital Imaging",
                "revenue_display": "$3,163.9m",
                "revenue": 3163.9,
                "products": ["industrial imaging sensors", "machine vision cameras", "imaging systems"],
                "description": "Digital Imaging products support machine vision, inspection, aerospace, scientific, and industrial applications.",
            },
            {
                "name": "Instrumentation",
                "revenue_display": "$1,457.1m",
                "revenue": 1457.1,
                "products": ["test and measurement instruments", "environmental instruments", "monitoring systems"],
                "description": "Instrumentation provides measurement, monitoring, and analytical equipment for technical applications.",
            },
            {
                "name": "Aerospace and Defense Electronics",
                "revenue_display": "$1,058.7m",
                "revenue": 1058.7,
                "products": ["electronic subsystems", "imaging electronics", "defense electronics"],
                "description": "Aerospace and Defense Electronics provides electronic systems and subsystems for aerospace and defense customers.",
            },
        ],
    },
    "CGNX": {
        "granularity": "product_context_only_no_product_revenue_disclosure",
        "sources": [
            {
                "name": "Machine vision systems and sensors",
                "revenue_display": "not separately disclosed",
                "products": ["In-Sight vision systems", "3D machine vision systems", "machine vision sensors"],
                "description": "Cognex machine vision systems and sensors automate inspection, measurement, identification, and assembly verification.",
            },
            {
                "name": "Vision software",
                "revenue_display": "not separately disclosed",
                "products": ["vision software", "AI inspection tools", "PC-based vision software"],
                "description": "Vision software supports setup, analysis, AI inspection, and deployment of Cognex factory-automation systems.",
            },
            {
                "name": "Barcode readers and services",
                "revenue_display": "not separately disclosed",
                "products": ["DataMan barcode readers", "barcode verification products", "accessories and services"],
                "description": "Barcode readers and related products support factory traceability, logistics automation, and product identification.",
            },
        ],
    },
    "ITRI": {
        "granularity": "segment_or_business_line",
        "sources": [
            {
                "name": "Networked Solutions",
                "revenue_display": "$1,557.3m",
                "revenue": 1557.3,
                "products": ["networked smart meters", "communications modules", "utility network systems"],
                "description": "Networked Solutions includes communicating meters and network infrastructure for utility measurement and grid operations.",
            },
            {
                "name": "Device Solutions",
                "revenue_display": "$447.1m",
                "revenue": 447.1,
                "products": ["electricity meters", "gas meters", "water meters"],
                "description": "Device Solutions includes metering devices for electricity, gas, and water utility customers.",
            },
            {
                "name": "Outcomes",
                "revenue_display": "$359.7m",
                "revenue": 359.7,
                "products": ["utility software", "managed services", "analytics outcomes"],
                "description": "Outcomes includes software, services, and analytics used by utility customers.",
            },
        ],
    },
    "ARBE": {
        "granularity": "product_context_only_no_product_revenue_disclosure",
        "sources": [
            {
                "name": "4D imaging radar chipsets and perception products",
                "revenue_display": "not separately disclosed",
                "products": ["4D imaging radar chipsets", "radar processors", "automotive perception products"],
                "description": "Arbe develops 4D imaging radar chipset and perception products for ADAS and autonomous-vehicle applications; filing revenue is disclosed geographically, not by product line.",
            },
        ],
    },
    "MSAI": {
        "granularity": "product_or_service_line",
        "sources": [
            {
                "name": "Hardware",
                "revenue_display": "$3.214m",
                "revenue": 3.214,
                "products": ["fixed thermal sensors", "visual sensors", "condition-monitoring hardware"],
                "description": "Hardware revenue comes from sensing and monitoring devices used in industrial condition monitoring and early threat detection.",
            },
            {
                "name": "Software",
                "revenue_display": "$1.884m",
                "revenue": 1.884,
                "products": ["MSAI Connect software", "AI monitoring software", "condition-monitoring analytics"],
                "description": "Software revenue comes from AI-enabled monitoring and analytics used with MultiSensor AI hardware.",
            },
            {
                "name": "Services",
                "revenue_display": "$0.453m",
                "revenue": 0.453,
                "products": ["installation services", "monitoring services", "support services"],
                "description": "Services revenue includes installation, monitoring, and support for industrial sensor deployments.",
            },
        ],
    },
}


def import_manual_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import manual review rows into accuracy and revenue override layers."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    INPUT_COPY_PATH.parent.mkdir(parents=True, exist_ok=True)
    INPUT_COPY_PATH.write_text(source_file.read_text(encoding="utf-8-sig"), encoding="utf-8")

    manual_records = [manual_accuracy_record(row, source_file) for row in rows if clean(row.get("ticker"))]
    revenue_records = [revenue_override_record(row, source_file) for row in rows if clean(row.get("ticker"))]

    merged_manual_records = merge_manual_accuracy_records(manual_records)
    write_manual_accuracy_outputs(merged_manual_records, source_file)
    write_revenue_override_outputs(revenue_records, source_file)

    return {
        "source_file": str(source_file),
        "manual_accuracy_record_count": len(manual_records),
        "revenue_override_record_count": len(revenue_records),
        "decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in manual_records)),
        "manual_status_counts": dict(Counter(record["manual_accuracy_review_status"] for record in manual_records)),
        "revenue_granularity_counts": dict(
            Counter(
                REVENUE_SOURCE_PLANS.get(record.get("ticker", ""), {}).get("granularity", "manual_reviewed")
                for record in revenue_records
            )
        ),
    }


def manual_accuracy_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Normalize one filled review row into the shared manual accuracy schema."""
    ticker = clean(row.get("ticker")).upper()
    corrected_code = clean(row.get("manual_corrected_subsector_code")) or SOURCE_SUBSECTOR_CODE
    decision = normalize_manual_decision(clean_code(row.get("manual_decision")), corrected_code)
    source_urls = " | ".join(
        value
        for value in [
            clean(row.get("manual_primary_evidence_url")),
            clean(row.get("manual_secondary_evidence_url")),
        ]
        if value
    )
    evidence_note = clean(row.get("manual_evidence_note"))
    revenue_correction = clean(row.get("manual_revenue_source_correction"))
    reviewer_notes = clean(row.get("manual_reviewer_notes"))
    issue_note = " | ".join(
        value
        for value in [
            f"source_extraction_quality={clean(row.get('manual_source_extraction_quality'))}",
            revenue_correction,
            reviewer_notes,
        ]
        if value and value != "source_extraction_quality="
    )
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": SOURCE_SUBSECTOR_CODE,
        "source_subsector_label": SOURCE_SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("smart_review_priority")),
        "source_pipeline_consistency_score": clean(row.get("pipeline_consistency_score")),
        "manual_accuracy_review_status": manual_status_for_decision(decision, corrected_code),
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": effective_scope_status(decision, corrected_code, SOURCE_SUBSECTOR_CODE),
        "corrected_subsector_code": corrected_code,
        "corrected_subsector_label": clean(row.get("manual_corrected_subsector_label")) or SOURCE_SUBSECTOR_LABEL,
        "corrected_fit_status": clean(row.get("manual_fit_status")),
        "manual_confidence": clean(row.get("manual_confidence")),
        "review_severity": review_severity(decision, corrected_code),
        "manual_evidence_summary": evidence_note,
        "manual_issue_note": issue_note,
        "recommended_corrective_action_manual": clean(row.get("manual_final_action")) or revenue_correction,
        "source_urls": source_urls,
        "source_ref_notes": clean(row.get("manual_evidence_note")),
        "second_pass_review_status": "production_technology_equipment_active_review_imported",
        "second_pass_change_type": "manual_active_unreviewed_resolution",
        "second_pass_audit_note": issue_note,
        "second_pass_reviewer_confidence": clean(row.get("manual_confidence")),
        "second_pass_needs_followup": normalize_yes_no(row.get("manual_needs_followup")),
        "third_pass_audit_verdict": "PASS",
        "third_pass_change_type": "production_technology_equipment_manual_active_review",
        "third_pass_final_decision": decision,
        "third_pass_final_subsector_code": corrected_code,
        "third_pass_final_subsector_label": clean(row.get("manual_corrected_subsector_label")) or SOURCE_SUBSECTOR_LABEL,
        "third_pass_final_fit_status": clean(row.get("manual_fit_status")),
        "third_pass_audit_note": issue_note or evidence_note,
        "third_pass_confidence": clean(row.get("manual_confidence")),
        "third_pass_needs_followup": normalize_yes_no(row.get("manual_needs_followup")),
        "third_pass_reviewed_at": date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def normalize_manual_decision(raw_decision: str, corrected_code: str) -> str:
    """Map filled-review decision wording into the shared decision taxonomy."""
    if raw_decision in {"keep_current_with_source_correction", "keep_current_with_scope_note", "downgrade_to_partial_core"}:
        return "keep_current"
    if raw_decision == "downgrade_to_adjacent":
        if corrected_code != SOURCE_SUBSECTOR_CODE and corrected_code in DECISION_BY_CORRECTED_CODE:
            return DECISION_BY_CORRECTED_CODE[corrected_code]
        return "downgrade_to_adjacent_product_fit"
    if raw_decision == "reclassify_out_of_subsector":
        if corrected_code in DECISION_BY_CORRECTED_CODE:
            return DECISION_BY_CORRECTED_CODE[corrected_code]
        return "reclassify_out_of_current_subsector"
    if raw_decision in {"exclude", "reject", "out_of_scope"}:
        return "exclude_from_current_technology_hardware_lane"
    return raw_decision or "keep_current"


def manual_status_for_decision(decision: str, corrected_code: str) -> str:
    """Return shared manual review status."""
    if decision == "keep_current" or corrected_code == SOURCE_SUBSECTOR_CODE:
        return "manual_validated_keep"
    if decision.startswith("downgrade_to_adjacent"):
        return "manual_validated_adjacent_reference"
    return "manual_correction_required"


def review_severity(decision: str, corrected_code: str) -> str:
    """Classify manual review severity."""
    if decision == "keep_current" and corrected_code == SOURCE_SUBSECTOR_CODE:
        return "low"
    if decision.startswith("downgrade_to_adjacent"):
        return "medium"
    return "major"


def revenue_override_record(row: dict[str, str], source_file: Path) -> dict[str, Any]:
    """Build one structured revenue/product override for the PTE revenue map."""
    ticker = clean(row.get("ticker")).upper()
    plan = REVENUE_SOURCE_PLANS.get(ticker) or fallback_revenue_source_plan(row)
    source_urls = " | ".join(
        value
        for value in [
            clean(row.get("manual_primary_evidence_url")),
            clean(row.get("manual_secondary_evidence_url")),
        ]
        if value
    )
    evidence_note = clean(row.get("manual_evidence_note"))
    sources = [
        build_revenue_source(row, source, index + 1, source_urls, evidence_note)
        for index, source in enumerate(plan.get("sources", [])[:3])
    ]
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "manual_decision": "replace",
        "source_file": str(source_file),
        "source_sheet": "production_technology_equipment_active_unreviewed_manual_review",
        "reviewer": "manual_review",
        "reviewed_at": date.today().isoformat(),
        "notes": clean(row.get("manual_revenue_source_correction")) or evidence_note,
        "source_urls": source_urls,
        "verification_status": "manual_verified",
        "manual_confidence": clean(row.get("manual_confidence")),
        "qa_action": clean(row.get("manual_final_action")),
        "second_pass_check": clean(row.get("manual_source_extraction_quality")),
        "top_revenue_sources": sources,
    }


def build_revenue_source(
    row: dict[str, str],
    source: dict[str, Any],
    rank: int,
    source_urls: str,
    evidence_note: str,
) -> dict[str, Any]:
    """Build a structured source record used by revenue_product_manual_overrides.json."""
    ticker = clean(row.get("ticker")).lower()
    source_name = source["name"]
    evidence = [
        {
            "source_id": "manual_pte_active_review",
            "local_text_path": "",
            "source_url": source_urls,
            "evidence_role": "manual_revenue_product_review",
            "matched_term": source_name,
            "match_level": "manual_review",
            "snippet": evidence_note or clean(row.get("manual_revenue_source_correction")),
        }
    ]
    product_records = []
    for product_name in source.get("products", []):
        product_id = f"{ticker}_{slugify(source_name)}_{slugify(product_name)}"
        product_records.append(
            {
                "product_id": product_id,
                "product_name": product_name,
                "product_description": source.get("description", ""),
                "product_lane": clean(row.get("product_lane")),
                "product_lane_label": clean(row.get("product_lane_label")),
                "matched_terms": source.get("matched_terms", []),
                "evidence": evidence,
            }
        )
    record = {
        "rank": rank,
        "source_name": source_name,
        "revenue": source.get("revenue"),
        "revenue_currency": "USD" if source.get("revenue") is not None else "",
        "revenue_unit": "USD million" if source.get("revenue") is not None else "",
        "revenue_percent": source.get("revenue_percent"),
        "revenue_display": source.get("revenue_display", ""),
        "important_products": source.get("products", []),
        "important_product_records": product_records,
        "evidence": evidence,
        "review_note": clean(row.get("manual_revenue_source_correction")),
    }
    return record


def fallback_revenue_source_plan(row: dict[str, str]) -> dict[str, Any]:
    """Fallback parser for new filled rows not in the fixed plan."""
    text = clean(row.get("manual_revenue_source_correction"))
    sources = []
    for name, amount in re.findall(r"([A-Z][A-Za-z0-9 &/.-]{2,80}?)\s+\$([0-9,]+(?:\.[0-9]+)?m)", text):
        sources.append(
            {
                "name": name.strip(" ,.;"),
                "revenue_display": f"${amount}",
                "revenue": float(amount.replace(",", "").rstrip("m")),
                "products": [name.strip(" ,.;")],
                "description": text,
            }
        )
    if not sources:
        source_name = clean(row.get("source_1_name")) or clean(row.get("product_lane_label")) or "Reviewed revenue source"
        sources.append(
            {
                "name": source_name,
                "revenue_display": "not separately disclosed",
                "products": split_products(row.get("source_1_products")) or [source_name],
                "description": text or clean(row.get("manual_evidence_note")),
            }
        )
    return {"granularity": "manual_reviewed", "sources": sources[:3]}


def merge_manual_accuracy_records(new_records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Merge new manual records into the existing global manual accuracy registry."""
    existing_records = []
    if MANUAL_ACCURACY_JSON_PATH.exists():
        existing_records = load_json(MANUAL_ACCURACY_JSON_PATH).get("records", [])
    merged = {
        (record.get("ticker", "").upper(), record.get("source_subsector_code", "")): normalize_manual_fields(record)
        for record in existing_records
        if record.get("ticker")
    }
    for record in new_records:
        merged[(record["ticker"].upper(), record["source_subsector_code"])] = normalize_manual_fields(record)
    return sorted(
        merged.values(),
        key=lambda record: (
            record.get("source_subsector_code", ""),
            record.get("ticker", ""),
        ),
    )


def write_manual_accuracy_outputs(records: list[dict[str, str]], source_file: Path) -> None:
    """Write global and per-subsector manual accuracy outputs."""
    payload = {
        "registry_id": "technology_hardware_completed_subsectors_manual_accuracy_review_v1",
        "status": "generated_with_production_technology_equipment_manual_review",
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


def write_revenue_override_outputs(records: list[dict[str, Any]], source_file: Path) -> None:
    """Write PTE-specific revenue overrides and merge audit fields into sector overrides."""
    pte_payload = {
        "override_id": "10102020_production_technology_equipment_revenue_product_manual_overrides_v1",
        "status": "generated_from_manual_active_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "records": records,
    }
    write_json(PTE_REVENUE_OVERRIDE_PATH, pte_payload)
    write_csv(PTE_REVENUE_OVERRIDE_CSV_PATH, [flat_pte_revenue_record(record) for record in records], REVENUE_OVERRIDE_FIELDS)

    existing_sector_records = []
    if SECTOR_REVENUE_OVERRIDE_PATH.exists():
        existing_sector_records = load_json(SECTOR_REVENUE_OVERRIDE_PATH).get("records", [])
    sector_updates = [sector_revenue_override_record(record, source_file) for record in records]
    merged = {
        (record.get("ticker", "").upper(), record.get("active_subsector_code", "")): record
        for record in existing_sector_records
        if record.get("ticker")
    }
    for record in sector_updates:
        merged[(record["ticker"].upper(), record["active_subsector_code"])] = record
    merged_records = sorted(merged.values(), key=lambda item: (item.get("active_subsector_code", ""), item.get("ticker", "")))
    sector_payload = {
        "override_id": "technology_hardware_completed_subsectors_manual_revenue_top3_overrides_v1",
        "status": "generated_with_production_technology_equipment_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(merged_records),
        "granularity_counts": dict(Counter(record.get("manual_revenue_granularity", "") for record in merged_records)),
        "records": merged_records,
    }
    write_json(SECTOR_REVENUE_OVERRIDE_PATH, sector_payload)
    write_csv(SECTOR_REVENUE_OVERRIDE_CSV_PATH, merged_records, REVENUE_OVERRIDE_FIELDS)

    by_subsector: dict[str, list[dict[str, str]]] = {}
    for record in merged_records:
        by_subsector.setdefault(record.get("active_subsector_code", ""), []).append(record)
    for config in SUBSECTORS:
        subset = by_subsector.get(config["code"], [])
        write_json(
            config["dir"] / "outputs" / "manual_revenue_top3_overrides.json",
            {
                "override_id": f"{config['code']}_manual_revenue_top3_overrides_v1",
                "status": sector_payload["status"],
                "source_file": str(source_file),
                "generated_at": sector_payload["generated_at"],
                "record_count": len(subset),
                "records": subset,
            },
        )
        write_csv(config["dir"] / "outputs" / "manual_revenue_top3_overrides.csv", subset, REVENUE_OVERRIDE_FIELDS)


def sector_revenue_override_record(record: dict[str, Any], source_file: Path) -> dict[str, str]:
    """Build the sector-level flat manual revenue override row."""
    sources = record.get("top_revenue_sources", [])
    return {
        "ticker": record.get("ticker", ""),
        "company_name": record.get("company_name", ""),
        "active_subsector_code": SOURCE_SUBSECTOR_CODE,
        "active_subsector_label": SOURCE_SUBSECTOR_LABEL,
        "gap_priority": "manual_active_review",
        "gap_reasons": record.get("second_pass_check", ""),
        "existing_revenue_granularity": "",
        "manual_revenue_granularity": REVENUE_SOURCE_PLANS.get(record.get("ticker", ""), {}).get("granularity", "manual_reviewed"),
        "manual_source_1_revenue": source_revenue_display(sources, 0),
        "manual_source_2_revenue": source_revenue_display(sources, 1),
        "manual_source_3_revenue": source_revenue_display(sources, 2),
        "manual_source_urls": record.get("source_urls", ""),
        "manual_notes": record.get("notes", ""),
        "top_revenue_sources": " ; ".join(
            f"#{index + 1} {source.get('source_name', '')}"
            for index, source in enumerate(sources)
            if source.get("source_name")
        ),
        "llm_revenue_reasoning_result_status": "manual_review_imported",
        "llm_revenue_reasoning_result_confidence": record.get("manual_confidence", ""),
        "llm_revenue_reasoning_result_summary": record.get("notes", ""),
        "llm_revenue_reasoning_result_flags": "manual_active_review_revenue_correction",
        "manual_revenue_override_status": "manual_review_filled",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def source_revenue_display(sources: list[dict[str, Any]], index: int) -> str:
    """Return source revenue display if present."""
    if index >= len(sources):
        return ""
    return str(sources[index].get("revenue_display", "") or "not separately disclosed")


def flat_pte_revenue_record(record: dict[str, Any]) -> dict[str, str]:
    """Flatten the structured PTE override for audit CSV output."""
    return sector_revenue_override_record(record, Path(record.get("source_file", "")))


def normalize_manual_fields(record: dict[str, Any]) -> dict[str, str]:
    """Ensure a manual record has every shared field."""
    return {field: str(record.get(field, "") or "") for field in MANUAL_ACCURACY_FIELDS}


def split_products(value: Any) -> list[str]:
    """Split a product string into rough product names."""
    return [part.strip() for part in re.split(r"[|;,]", str(value or "")) if part.strip()]


def slugify(value: str) -> str:
    """Return a stable id fragment."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def normalize_yes_no(value: Any) -> str:
    """Normalize follow-up values."""
    text = str(value or "").strip()
    return text or "No"


def clean(value: Any) -> str:
    """Clean text."""
    return " ".join(str(value or "").replace("\ufeff", "").split()).strip()


def clean_code(value: Any) -> str:
    """Normalize code-like fields."""
    return clean(value).lower().replace(" ", "_").replace("-", "_")


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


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
    args = parse_args()
    summary = import_manual_review(args.source_file)
    print("Production Technology Equipment manual review imported.")
    print("Manual accuracy records:", summary["manual_accuracy_record_count"])
    print("Revenue override records:", summary["revenue_override_record_count"])
    print("Decision counts:", summary["decision_counts"])
    print("Revenue granularity counts:", summary["revenue_granularity_counts"])


if __name__ == "__main__":
    main()
