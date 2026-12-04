"""Build the full source-backed Production Technology Equipment layer from cached filings."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_source_backed_full as shared_source
from build_production_technology_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    LANE_DEFINITIONS,
    OUTPUTS_DIR,
    PIPELINE_OUTPUT_PATH,
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR,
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
    "semiconductor_process_equipment": [
        "semiconductor manufacturing equipment",
        "wafer fabrication",
        "lithography",
        "etch",
        "deposition",
        "ion implantation",
        "wafer cleaning",
        "process tools",
        "advanced packaging",
    ],
    "metrology_inspection_and_test_equipment": [
        "metrology",
        "inspection",
        "test equipment",
        "process control",
        "yield",
        "quality control",
        "measurement",
        "analytical instruments",
    ],
    "electronic_test_measurement_and_design_validation": [
        "test and measurement",
        "electronic design",
        "oscilloscope",
        "network analyzer",
        "signal analyzer",
        "spectrum analyzer",
        "design validation",
        "instrumentation",
    ],
    "photonics_laser_and_precision_motion_equipment": [
        "laser",
        "photonics",
        "optical",
        "precision motion",
        "beam delivery",
        "vision subsystem",
        "laser processing",
    ],
    "machine_vision_and_factory_automation": [
        "machine vision",
        "barcode reader",
        "factory automation",
        "industrial automation",
        "vision systems",
        "inspection systems",
    ],
    "additive_manufacturing_and_digital_production": [
        "additive manufacturing",
        "3D printing",
        "three-dimensional printing",
        "digital manufacturing",
        "printed electronics",
        "manufacturing software",
        "materials",
    ],
    "precision_sensing_positioning_and_control": [
        "precision sensor",
        "sensing",
        "positioning",
        "geospatial",
        "metering",
        "control system",
        "monitoring",
        "measurement",
    ],
    "robotics_autonomous_and_simulation_review": [
        "robotics",
        "autonomous",
        "robot",
        "lidar",
        "perception",
        "simulation",
        "training system",
    ],
    "software_or_services_fit_review": [
        "software",
        "platform",
        "managed services",
        "cybersecurity",
        "subscription",
        "cloud",
    ],
    "production_technology_equipment_general_review": [
        "production equipment",
        "manufacturing equipment",
        "tools",
        "devices",
        "systems",
        "technology hardware",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "production",
    "technology",
    "equipment",
    "tool",
    "tools",
    "device",
    "devices",
    "system",
    "systems",
    "manufacturing",
    "product",
    "products",
]


def build_source_backed_full() -> dict[str, Any]:
    """Build source-backed records using shared extraction mechanics."""
    configure_shared_source()
    payload = shared_source.build_source_backed_full()
    payload["full_id"] = "production_technology_equipment_source_backed_full_company_layer"
    payload["source_policy"] = (
        "Use locally cached official SEC annual/interim filings when available, falling back to the newest cached filing. "
        "Product/service records inherit the first-pass Production Technology Equipment lane and attach filing evidence from matching text."
    )
    shared_source.write_json(FULL_OUTPUT_PATH, payload)
    shared_source.write_json(FULL_COMPANY_PROFILES_PATH, {"company_profiles": payload["company_profiles"]})
    shared_source.write_json(FULL_SEGMENTS_PATH, {"segments": payload["segments"]})
    shared_source.write_json(FULL_PRODUCTS_PATH, {"products": payload["products"]})
    shared_source.write_json(FULL_COMPARISONS_PATH, {"comparison_records": payload["comparison_records"]})
    shared_source.write_json(FULL_REVIEW_QUEUE_PATH, {"review_count": len(payload["review_queue"]), "items": payload["review_queue"]})
    return payload


def configure_shared_source() -> None:
    """Point shared source-backed helper at Production Technology Equipment files."""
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
    shared_source.ELECTRONIC_COMPONENTS_DIR = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR
    shared_source.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_source.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_source.GENERIC_BUSINESS_TERMS = GENERIC_BUSINESS_TERMS


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_source_backed_full()
    print("Production Technology Equipment source-backed full layer written.")
    print("Companies:", payload["summary"]["company_count"])
    print("Products:", payload["summary"]["product_count"])
    print("Review items:", payload["summary"]["review_count"])
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
