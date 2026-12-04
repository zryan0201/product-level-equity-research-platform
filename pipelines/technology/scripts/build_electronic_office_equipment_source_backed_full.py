"""Build the full source-backed Electronic Office Equipment layer."""

from __future__ import annotations

import argparse
from typing import Any

if __package__ in {None, ""}:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_source_backed_full as shared_source
from build_electronic_office_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    ELECTRONIC_OFFICE_EQUIPMENT_DIR,
    LANE_DEFINITIONS,
    OUTPUTS_DIR,
    PIPELINE_OUTPUT_PATH,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
)
from icb_technology_taxonomy import BASE_DIR

FULL_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_full_pipeline.json"
FULL_COMPANY_PROFILES_PATH = OUTPUTS_DIR / "source_backed_full_company_profiles.json"
FULL_SEGMENTS_PATH = OUTPUTS_DIR / "source_backed_full_segments.json"
FULL_PRODUCTS_PATH = OUTPUTS_DIR / "source_backed_full_products.json"
FULL_COMPARISONS_PATH = OUTPUTS_DIR / "source_backed_full_comparisons.json"
FULL_REVIEW_QUEUE_PATH = REVIEW_DIR / "source_backed_full_review_queue.json"

BUSINESS_SECTION_ANCHORS = shared_source.BUSINESS_SECTION_ANCHORS

LANE_EVIDENCE_TERMS = {
    "aidc_barcode_rfid_and_mobile_office_devices": [
        "barcode",
        "scanner",
        "scanners",
        "rfid",
        "mobile computer",
        "data capture",
        "label printer",
        "enterprise mobile",
    ],
    "pos_atm_self_service_and_payment_terminals": [
        "point-of-sale",
        "point of sale",
        "pos",
        "atm",
        "automated teller",
        "self-service",
        "self checkout",
        "kiosk",
        "payment terminal",
        "retail automation",
    ],
    "printing_labeling_and_output_devices": [
        "printer",
        "printers",
        "label",
        "labels",
        "receipt",
        "toner",
        "imaging",
        "printing",
        "output",
        "consumables",
    ],
    "digital_signage_interactive_display_and_presentation_systems": [
        "digital signage",
        "display",
        "displays",
        "led",
        "scoreboard",
        "interactive display",
        "presentation",
        "classroom",
    ],
    "consumer_creation_and_desktop_office_devices": [
        "cutting machine",
        "creative",
        "desktop",
        "home office",
        "consumer electronics",
        "printer",
        "office device",
    ],
    "electronic_office_equipment_general_review": [
        "office equipment",
        "electronic equipment",
        "commercial device",
        "terminal",
        "printer",
        "display",
        "hardware",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "equipment",
    "hardware",
    "device",
    "devices",
    "system",
    "systems",
    "product",
    "products",
    "solution",
    "solutions",
]


def build_source_backed_full() -> dict[str, Any]:
    """Build source-backed records using shared extraction mechanics."""
    configure_shared_source()
    payload = shared_source.build_source_backed_full()
    payload["full_id"] = "electronic_office_equipment_source_backed_full_company_layer"
    payload["source_policy"] = (
        "Use locally cached official SEC annual/interim filings when available, falling back to the newest cached filing. "
        "Product/service records inherit the first-pass Electronic Office Equipment lane and attach filing evidence from matching text."
    )
    shared_source.write_json(FULL_OUTPUT_PATH, payload)
    shared_source.write_json(FULL_COMPANY_PROFILES_PATH, {"company_profiles": payload["company_profiles"]})
    shared_source.write_json(FULL_SEGMENTS_PATH, {"segments": payload["segments"]})
    shared_source.write_json(FULL_PRODUCTS_PATH, {"products": payload["products"]})
    shared_source.write_json(FULL_COMPARISONS_PATH, {"comparison_records": payload["comparison_records"]})
    shared_source.write_json(FULL_REVIEW_QUEUE_PATH, {"review_count": len(payload["review_queue"]), "items": payload["review_queue"]})
    return payload


def configure_shared_source() -> None:
    """Point shared source-backed helper at Electronic Office Equipment files."""
    shared_source.OUTPUTS_DIR = OUTPUTS_DIR
    shared_source.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_source.FULL_COMPANY_PROFILES_PATH = FULL_COMPANY_PROFILES_PATH
    shared_source.FULL_SEGMENTS_PATH = FULL_SEGMENTS_PATH
    shared_source.FULL_PRODUCTS_PATH = FULL_PRODUCTS_PATH
    shared_source.FULL_COMPARISONS_PATH = FULL_COMPARISONS_PATH
    shared_source.FULL_REVIEW_QUEUE_PATH = FULL_REVIEW_QUEUE_PATH
    shared_source.PIPELINE_OUTPUT_PATH = PIPELINE_OUTPUT_PATH
    shared_source.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_source.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_source.REVIEW_DIR = REVIEW_DIR
    shared_source.ELECTRONIC_COMPONENTS_DIR = ELECTRONIC_OFFICE_EQUIPMENT_DIR
    shared_source.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_source.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_source.GENERIC_BUSINESS_TERMS = GENERIC_BUSINESS_TERMS


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_source_backed_full()
    print("Electronic Office Equipment source-backed full layer written.")
    print("Companies:", payload["summary"]["company_count"])
    print("Products:", payload["summary"]["product_count"])
    print("Review items:", payload["summary"]["review_count"])
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
