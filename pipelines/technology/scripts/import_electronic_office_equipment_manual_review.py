"""Import completed Electronic Office Equipment manual review into the main pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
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
from import_completed_subsectors_manual_filled_review import (
    MANUAL_REVENUE_OVERRIDE_CSV,
    MANUAL_REVENUE_OVERRIDE_JSON,
    REVENUE_OVERRIDE_FIELDS,
)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
SUBSECTOR_CODE = "10102035"
SUBSECTOR_LABEL = "Electronic Office Equipment"
SUBSECTOR_DIR = SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment"

DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "electronic_office_equipment_manual_review_completed_20260524.csv"
PROJECT_SOURCE_COPY = SECTOR_DIR / "inputs" / "electronic_office_equipment_manual_review_completed_20260524.csv"
MERGED_MANUAL_ACCURACY_CSV = SECTOR_DIR / "inputs" / "manual_accuracy_completed_with_electronic_office_review.csv"
MANUAL_PRODUCT_REVIEW_JSON = SECTOR_DIR / "outputs" / "manual_product_review_overrides.json"
MANUAL_PRODUCT_REVIEW_CSV = SECTOR_DIR / "outputs" / "manual_product_review_overrides.csv"
SUBSECTOR_REVENUE_OVERRIDE_JSON = SUBSECTOR_DIR / "review" / "revenue_product_manual_overrides.json"
SUBSECTOR_PRODUCT_REVIEW_JSON = SUBSECTOR_DIR / "outputs" / "manual_product_review_overrides.json"
SUBSECTOR_PRODUCT_REVIEW_CSV = SUBSECTOR_DIR / "outputs" / "manual_product_review_overrides.csv"
SUBSECTOR_REVENUE_TOP3_OVERRIDE_JSON = SUBSECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.json"
SUBSECTOR_REVENUE_TOP3_OVERRIDE_CSV = SUBSECTOR_DIR / "outputs" / "manual_revenue_top3_overrides.csv"

MANUAL_DECISION_MAP = {
    "exclude_reference_only": "downgrade_to_adjacent_ecosystem_fit",
    "keep_adjacent_not_core": "downgrade_to_adjacent_product_fit",
    "keep_core_with_revenue_granularity_note": "keep_current",
    "keep_core_fix_revenue_source": "keep_current",
    "keep_core_verified_with_business_risk": "keep_current",
}

REVENUE_OVERRIDES: dict[str, dict[str, Any]] = {
    "MSN": {
        "granularity": "product_or_service_line",
        "sources": [
            {
                "name": "Product sales",
                "revenue": "USD 10.449 millions",
                "products": ["microwave ovens", "compact refrigerators", "audio products", "clock radios", "televisions", "Bluetooth speakers"],
                "description": "Emerson Radio product sales mainly reflect consumer electronics and housewares rather than office equipment.",
            },
            {
                "name": "Licensing revenue",
                "revenue": "USD 0.336 millions",
                "products": ["Emerson-branded consumer electronics licensing"],
                "description": "Licensing revenue relates to Emerson-branded consumer electronics licensing.",
            },
        ],
    },
    "SCKT": {
        "granularity": "company_single_revenue_line",
        "sources": [
            {
                "name": "Total revenue / data-capture products",
                "revenue": "USD 15.078 millions",
                "products": [
                    "stand-alone barcode scanners",
                    "attachable barcode scanners",
                    "RFID/NFC reader-writer",
                    "camera-based barcode scanning software",
                    "CaptureSDK",
                    "SocketCare services",
                    "DuraScan family",
                ],
                "description": "Socket Mobile discloses total/geographic revenue, while products are barcode/RFID and mobile data-capture offerings.",
            },
            {
                "name": "United States revenue",
                "revenue": "USD 11.131 millions",
                "products": ["barcode scanners", "RFID/NFC reader-writer", "mobile data-capture products"],
                "description": "United States revenue is geographic disclosure, not product-line disclosure.",
            },
            {
                "name": "Europe and Asia/rest-of-world revenue",
                "revenue": "USD 3.947 millions",
                "products": ["barcode scanners", "RFID/NFC reader-writer", "mobile data-capture products"],
                "description": "Europe and Asia/rest-of-world revenue is geographic disclosure, not product-line disclosure.",
            },
        ],
    },
    "VNT": {
        "granularity": "segment_or_business_line",
        "sources": [
            {
                "name": "Environmental & Fueling Solutions",
                "revenue": "USD 1,436.7 millions",
                "products": ["Gilbarco Veeder-Root", "site automation", "alternative-fuel dispensing", "convenience-retail POS/payment systems"],
                "description": "Environmental & Fueling Solutions covers fueling, forecourt, payment, and site automation technology.",
            },
            {
                "name": "Mobility Technologies",
                "revenue": "USD 1,123.9 millions",
                "products": ["Invenco", "DRB", "Teletrac Navman", "Driivz", "fleet telematics", "EV charging network software"],
                "description": "Mobility Technologies covers retail automation, payment, telematics, and mobility software/hardware.",
            },
            {
                "name": "Repair Solutions",
                "revenue": "USD 589.9 millions",
                "products": ["Matco Tools", "automotive diagnostic tools"],
                "description": "Repair Solutions includes automotive diagnostics and repair tools.",
            },
        ],
    },
    "CREX": {
        "granularity": "product_or_service_line",
        "sources": [
            {
                "name": "Hardware",
                "revenue": "USD 21.232 millions",
                "products": ["digital signage hardware", "interactive kiosks", "media players"],
                "description": "Creative Realities hardware revenue relates to digital signage and interactive display deployments.",
            },
            {
                "name": "Managed services",
                "revenue": "USD 17.896 millions",
                "products": ["managed services", "field support", "content scheduling"],
                "description": "Managed services support deployed digital signage networks.",
            },
            {
                "name": "Digital media advertising",
                "revenue": "USD 9.549 millions",
                "products": ["digital media advertising", "Reflect AdLogic", "media sales"],
                "description": "Digital media advertising revenue relates to DOOH media and advertising network activity.",
            },
        ],
    },
    "YIBO": {
        "granularity": "sales_channel_revenue",
        "sources": [
            {
                "name": "Offline dealers",
                "revenue": "USD 72.879 millions",
                "products": ["self-developed compatible toner cartridges", "self-branded toner cartridges", "remanufactured toner cartridges"],
                "description": "Offline dealer revenue relates to toner cartridge and imaging-supply sales through dealers.",
            },
            {
                "name": "ODM customers",
                "revenue": "USD 67.129 millions",
                "products": ["ODM toner cartridges", "white-label toner cartridges", "ancillary toner-cartridge components"],
                "description": "ODM revenue relates to toner cartridge products sold for customer brands.",
            },
            {
                "name": "Online retail customers",
                "revenue": "USD 15.240 millions",
                "products": ["self-branded toner cartridges", "compatible toner cartridges"],
                "description": "Online retail revenue relates to direct online toner cartridge and imaging-supply sales.",
            },
        ],
    },
    "BOXL": {
        "granularity": "product_or_service_line",
        "sources": [
            {
                "name": "Hardware",
                "revenue": "USD 103.742 millions",
                "products": ["Clevertouch interactive displays", "Mimio classroom technology", "FrontRow Symphony", "campus communication systems", "classroom audio", "document cameras"],
                "description": "Boxlight hardware revenue includes interactive displays, classroom audio, and campus communication hardware.",
            },
            {
                "name": "Maintenance and subscription",
                "revenue": "USD 4.736 millions",
                "products": ["maintenance services", "subscription services", "collaboration software"],
                "description": "Maintenance and subscription revenue supports classroom and collaboration technology products.",
            },
            {
                "name": "Software and embedded firmware",
                "revenue": "USD 0.648 millions",
                "products": ["collaboration software", "embedded firmware", "STEM education products"],
                "description": "Software and embedded firmware revenue relates to classroom collaboration and education technology systems.",
            },
        ],
    },
}


def import_manual_review(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Import manual review into accuracy, revenue, and product override layers."""
    source_file = source_file.expanduser().resolve()
    rows = [row for row in load_csv(source_file) if clean(row.get("ticker"))]
    PROJECT_SOURCE_COPY.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_file, PROJECT_SOURCE_COPY)

    manual_records = [manual_accuracy_record(row, source_file) for row in rows]
    merged_manual_records = merge_records(load_existing_manual_records(), manual_records, ("ticker", "source_subsector_code"))
    write_csv(MERGED_MANUAL_ACCURACY_CSV, merged_manual_records, MANUAL_ACCURACY_FIELDS)
    manual_payload = build_manual_accuracy_registry(MERGED_MANUAL_ACCURACY_CSV)

    product_records = [manual_product_record(row, source_file) for row in rows]
    merged_product_records = merge_records(load_existing_product_records(), product_records, ("ticker", "source_subsector_code"))
    write_json(
        MANUAL_PRODUCT_REVIEW_JSON,
        {
            "override_id": "technology_hardware_manual_product_review_overrides_v1",
            "status": "generated_from_electronic_office_equipment_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(merged_product_records),
            "records": merged_product_records,
        },
    )
    write_csv(MANUAL_PRODUCT_REVIEW_CSV, merged_product_records, sorted({key for record in merged_product_records for key in record}))
    write_json(
        SUBSECTOR_PRODUCT_REVIEW_JSON,
        {
            "override_id": f"{SUBSECTOR_CODE}_manual_product_review_overrides_v1",
            "status": "generated_from_electronic_office_equipment_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(product_records),
            "records": product_records,
        },
    )
    write_csv(SUBSECTOR_PRODUCT_REVIEW_CSV, product_records, sorted({key for record in product_records for key in record}))

    revenue_product_records = [revenue_product_override_record(row, source_file) for row in rows]
    write_json(
        SUBSECTOR_REVENUE_OVERRIDE_JSON,
        {
            "override_id": f"{SUBSECTOR_CODE}_revenue_product_manual_overrides_v1",
            "status": "generated_from_electronic_office_equipment_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(revenue_product_records),
            "records": revenue_product_records,
        },
    )

    revenue_top3_records = [manual_revenue_top3_record(row, source_file) for row in rows]
    merged_revenue_top3 = merge_records(load_existing_revenue_top3_records(), revenue_top3_records, ("ticker", "active_subsector_code"))
    write_json(
        MANUAL_REVENUE_OVERRIDE_JSON,
        {
            "override_id": "technology_hardware_completed_subsectors_manual_revenue_top3_overrides_v1",
            "status": "generated_from_electronic_office_equipment_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(merged_revenue_top3),
            "granularity_counts": dict(Counter(record.get("manual_revenue_granularity", "") for record in merged_revenue_top3)),
            "records": merged_revenue_top3,
        },
    )
    write_csv(MANUAL_REVENUE_OVERRIDE_CSV, merged_revenue_top3, REVENUE_OVERRIDE_FIELDS)
    write_json(
        SUBSECTOR_REVENUE_TOP3_OVERRIDE_JSON,
        {
            "override_id": f"{SUBSECTOR_CODE}_manual_revenue_top3_overrides_v1",
            "status": "generated_from_electronic_office_equipment_manual_review",
            "source_file": str(source_file),
            "generated_at": date.today().isoformat(),
            "record_count": len(revenue_top3_records),
            "granularity_counts": dict(Counter(record.get("manual_revenue_granularity", "") for record in revenue_top3_records)),
            "records": revenue_top3_records,
        },
    )
    write_csv(SUBSECTOR_REVENUE_TOP3_OVERRIDE_CSV, revenue_top3_records, REVENUE_OVERRIDE_FIELDS)

    return {
        "source_file": str(source_file),
        "copied_to": str(PROJECT_SOURCE_COPY),
        "manual_accuracy_records_imported": len(manual_records),
        "manual_accuracy_registry_records": manual_payload["record_count"],
        "product_override_records_imported": len(product_records),
        "product_override_records_total": len(merged_product_records),
        "revenue_product_override_records": len(revenue_product_records),
        "revenue_top3_override_records_imported": len(revenue_top3_records),
        "revenue_top3_override_records_total": len(merged_revenue_top3),
        "manual_decision_counts": dict(Counter(record.get("manual_accuracy_decision", "") for record in manual_records)),
    }


def manual_accuracy_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Convert one Electronic Office Equipment manual row to manual accuracy schema."""
    original_decision = clean_code(row.get("manual_decision"))
    decision = MANUAL_DECISION_MAP.get(original_decision, "keep_current")
    severity = "minor" if decision.startswith("downgrade_to_adjacent") else "ok"
    notes = compact_join(
        [
            f"original_manual_decision={original_decision}",
            clean(row.get("manual_final_judgment_summary")),
            clean(row.get("manual_reviewer_notes")),
            clean(row.get("manual_revenue_notes")),
            clean(row.get("manual_comparable_notes")),
        ]
    )
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": clean(row.get("subsector_code")) or SUBSECTOR_CODE,
        "source_subsector_label": clean(row.get("subsector_label")) or SUBSECTOR_LABEL,
        "source_smart_review_priority": clean(row.get("smart_review_priority")),
        "source_pipeline_consistency_score": clean(row.get("pipeline_consistency_score")),
        "manual_accuracy_review_status": "",
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": "",
        "corrected_subsector_code": clean(row.get("manual_corrected_subsector_code")) or SUBSECTOR_CODE,
        "corrected_subsector_label": clean(row.get("manual_corrected_subsector_label")) or SUBSECTOR_LABEL,
        "corrected_fit_status": clean(row.get("manual_fit_status")),
        "manual_confidence": clean(row.get("manual_confidence")),
        "review_severity": severity,
        "manual_evidence_summary": clean(row.get("manual_final_judgment_summary")) or clean(row.get("system_review_question")),
        "manual_issue_note": compact_join([clean(row.get("smart_review_reasons")), clean(row.get("manual_revenue_product_fix_needed"))]),
        "recommended_corrective_action_manual": notes,
        "source_urls": clean(row.get("manual_source_urls")),
        "source_ref_notes": compact_join(
            [
                f"source_file={source_file}",
                f"manual_product_entity_additions={clean(row.get('manual_product_entity_additions'))}",
                f"manual_product_entity_removals={clean(row.get('manual_product_entity_removals'))}",
            ]
        ),
        "second_pass_review_status": "electronic_office_equipment_manual_review_completed",
        "second_pass_change_type": decision,
        "second_pass_audit_note": notes,
        "second_pass_reviewer_confidence": clean(row.get("manual_confidence")),
        "second_pass_needs_followup": "",
        "third_pass_audit_verdict": "reviewed",
        "third_pass_change_type": decision,
        "third_pass_final_decision": decision,
        "third_pass_final_subsector_code": clean(row.get("manual_corrected_subsector_code")) or SUBSECTOR_CODE,
        "third_pass_final_subsector_label": clean(row.get("manual_corrected_subsector_label")) or SUBSECTOR_LABEL,
        "third_pass_final_fit_status": clean(row.get("manual_fit_status")),
        "third_pass_audit_note": notes,
        "third_pass_confidence": clean(row.get("manual_confidence")),
        "third_pass_needs_followup": "",
        "third_pass_reviewed_at": date.today().isoformat(),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_product_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Return product entity/comparable override record."""
    return {
        **{key: clean(value) for key, value in row.items()},
        "ticker": clean(row.get("ticker")).upper(),
        "source_subsector_code": clean(row.get("subsector_code")) or SUBSECTOR_CODE,
        "source_subsector_label": clean(row.get("subsector_label")) or SUBSECTOR_LABEL,
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def revenue_product_override_record(row: dict[str, str], source_file: Path) -> dict[str, Any]:
    """Return detailed revenue/product-map override record."""
    ticker = clean(row.get("ticker")).upper()
    override = REVENUE_OVERRIDES[ticker]
    return {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "manual_decision": "replace",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
        "notes": clean(row.get("manual_revenue_notes")),
        "source_urls": clean(row.get("manual_source_urls")),
        "verification_status": clean(row.get("manual_review_status")),
        "manual_confidence": clean(row.get("manual_confidence")),
        "qa_action": clean(row.get("manual_decision")),
        "top_revenue_sources": [
            normalize_override_source(source, row, source_file, index + 1)
            for index, source in enumerate(override["sources"][:3])
        ],
    }


def normalize_override_source(source: dict[str, Any], row: dict[str, str], source_file: Path, rank: int) -> dict[str, Any]:
    """Normalize one manual source for the revenue-product map."""
    products = source.get("products", [])
    source_url = first_source_url(clean(row.get("manual_source_urls")))
    evidence = {
        "source_id": "manual_review",
        "local_text_path": str(source_file),
        "source_url": source_url,
        "evidence_role": "manual_revenue_product_review",
        "snippet": clean(row.get("manual_revenue_notes")),
    }
    return {
        "rank": rank,
        "source_name": source["name"],
        "revenue_display": source.get("revenue", ""),
        "extraction_method": "manual_revenue_product_review",
        "confidence": "manual_reviewed",
        "important_products": products,
        "important_product_records": [
            {
                "product_id": stable_id(row.get("ticker", ""), product),
                "product_name": product,
                "product_description": f"{product} is tied to {source['name']} for {row.get('company_name', '')}. {source.get('description', '')}",
                "matched_terms": [product],
                "evidence": [evidence],
            }
            for product in products
        ],
        "evidence": [evidence],
        "review_note": clean(row.get("manual_revenue_notes")),
    }


def first_source_url(source_urls: str) -> str:
    """Return the first URL from a semicolon- or pipe-separated manual source field."""
    for candidate in re.split(r"[;|]", source_urls or ""):
        candidate = candidate.strip()
        if candidate:
            return candidate
    return ""


def manual_revenue_top3_record(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Return final-export revenue top-three override record."""
    ticker = clean(row.get("ticker")).upper()
    override = REVENUE_OVERRIDES[ticker]
    sources = override["sources"][:3]
    record = {
        "ticker": ticker,
        "company_name": clean(row.get("company_name")),
        "active_subsector_code": SUBSECTOR_CODE,
        "active_subsector_label": SUBSECTOR_LABEL,
        "gap_priority": clean(row.get("smart_review_priority")),
        "gap_reasons": clean(row.get("smart_review_reasons")),
        "existing_revenue_granularity": clean(row.get("revenue_granularity")),
        "manual_revenue_granularity": override["granularity"],
        "manual_source_1_revenue": sources[0].get("revenue", "") if len(sources) > 0 else "",
        "manual_source_2_revenue": sources[1].get("revenue", "") if len(sources) > 1 else "",
        "manual_source_3_revenue": sources[2].get("revenue", "") if len(sources) > 2 else "",
        "manual_source_urls": clean(row.get("manual_source_urls")),
        "manual_notes": clean(row.get("manual_revenue_notes")),
        "top_revenue_sources": " ; ".join(f"#{index + 1} {source['name']}" for index, source in enumerate(sources)),
        "llm_revenue_reasoning_result_status": clean(row.get("llm_revenue_reasoning_result_status")),
        "llm_revenue_reasoning_result_confidence": clean(row.get("llm_revenue_reasoning_result_confidence")),
        "llm_revenue_reasoning_result_summary": clean(row.get("llm_revenue_reasoning_result_summary")),
        "llm_revenue_reasoning_result_flags": clean(row.get("llm_revenue_reasoning_result_flags")),
        "manual_revenue_override_status": "manual_review_filled",
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }
    return {field: record.get(field, "") for field in REVENUE_OVERRIDE_FIELDS}


def load_existing_manual_records() -> list[dict[str, str]]:
    """Load existing manual accuracy records."""
    if not MANUAL_ACCURACY_JSON_PATH.exists():
        return []
    payload = load_json(MANUAL_ACCURACY_JSON_PATH)
    return [{field: clean(record.get(field)) for field in MANUAL_ACCURACY_FIELDS} for record in payload.get("records", [])]


def load_existing_product_records() -> list[dict[str, str]]:
    """Load existing manual product override records."""
    if not MANUAL_PRODUCT_REVIEW_JSON.exists():
        return []
    return [
        {key: clean(value) for key, value in record.items()}
        for record in load_json(MANUAL_PRODUCT_REVIEW_JSON).get("records", [])
    ]


def load_existing_revenue_top3_records() -> list[dict[str, str]]:
    """Load existing manual revenue top-three records."""
    if not MANUAL_REVENUE_OVERRIDE_JSON.exists():
        return []
    return [
        {field: clean(record.get(field)) for field in REVENUE_OVERRIDE_FIELDS}
        for record in load_json(MANUAL_REVENUE_OVERRIDE_JSON).get("records", [])
    ]


def merge_records(
    existing: list[dict[str, str]],
    new_records: list[dict[str, str]],
    key_fields: tuple[str, str],
) -> list[dict[str, str]]:
    """Merge records, replacing matching existing rows with new rows."""
    output: dict[tuple[str, str], dict[str, str]] = {}
    order: list[tuple[str, str]] = []
    for record in [*existing, *new_records]:
        key = (clean(record.get(key_fields[0])).upper(), clean(record.get(key_fields[1])))
        if not key[0]:
            continue
        if key not in output:
            order.append(key)
        output[key] = record
    return [output[key] for key in order]


def stable_id(ticker: str, product_name: str) -> str:
    """Return stable manual product id."""
    return re.sub(r"[^a-z0-9]+", "_", f"{ticker}_{product_name}".lower()).strip("_")


def compact_join(values: list[str]) -> str:
    """Join non-empty manual notes."""
    return " | ".join(value for value in values if value)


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
    parser.add_argument("--source-file", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = import_manual_review(args.source_file)
    print("Electronic Office Equipment manual review imported.")
    for key, value in payload.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
