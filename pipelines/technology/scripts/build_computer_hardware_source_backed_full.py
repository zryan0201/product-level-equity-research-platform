"""Build the full source-backed Computer Hardware layer from cached filings."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_source_backed_full as shared_source
from build_computer_hardware_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    COMPUTER_HARDWARE_DIR,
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
    "personal_computing_devices_and_peripherals": [
        "personal computer",
        "notebook",
        "tablet",
        "printer",
        "peripheral",
        "keyboard",
        "mouse",
        "headset",
        "gaming",
        "camera",
        "wearable",
    ],
    "enterprise_servers_and_data_center_systems": [
        "server",
        "servers",
        "workstation",
        "data center",
        "infrastructure solutions",
        "ai server",
        "rack",
        "compute system",
        "accelerated computing",
    ],
    "networking_hardware_and_appliances": [
        "router",
        "routers",
        "switch",
        "switches",
        "ethernet",
        "wireless access point",
        "firewall",
        "application delivery",
        "network appliance",
        "networking hardware",
    ],
    "storage_hardware_and_subsystems": [
        "storage",
        "hard disk drive",
        "HDD",
        "solid state drive",
        "SSD",
        "flash",
        "storage array",
        "backup appliance",
        "mass storage",
        "data protection",
    ],
    "communications_network_and_satellite_hardware": [
        "optical networking",
        "packet optical",
        "broadband",
        "satellite",
        "radio",
        "telecommunications",
        "mobile network",
        "transport network",
        "access network",
    ],
    "quantum_and_specialized_compute_hardware": [
        "quantum computer",
        "quantum computing",
        "quantum processing",
        "qubit",
        "annealing",
        "ion trap",
        "specialized compute",
        "control system",
    ],
    "drone_wearable_and_edge_device_review": [
        "drone",
        "unmanned",
        "wearable",
        "smart glasses",
        "edge device",
        "head-mounted",
        "sensor device",
    ],
    "computer_hardware_general_review": [
        "computer hardware",
        "hardware",
        "device",
        "devices",
        "system",
        "systems",
        "equipment",
        "technology hardware",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "computer",
    "hardware",
    "technology",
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
    payload["full_id"] = "computer_hardware_source_backed_full_company_layer"
    payload["source_policy"] = (
        "Use locally cached official SEC annual/interim filings when available, falling back to the newest cached filing. "
        "Product/service records inherit the first-pass Computer Hardware lane and attach filing evidence from matching text."
    )
    shared_source.write_json(FULL_OUTPUT_PATH, payload)
    shared_source.write_json(FULL_COMPANY_PROFILES_PATH, {"company_profiles": payload["company_profiles"]})
    shared_source.write_json(FULL_SEGMENTS_PATH, {"segments": payload["segments"]})
    shared_source.write_json(FULL_PRODUCTS_PATH, {"products": payload["products"]})
    shared_source.write_json(FULL_COMPARISONS_PATH, {"comparison_records": payload["comparison_records"]})
    shared_source.write_json(FULL_REVIEW_QUEUE_PATH, {"review_count": len(payload["review_queue"]), "items": payload["review_queue"]})
    return payload


def configure_shared_source() -> None:
    """Point shared source-backed helper at Computer Hardware files."""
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
    shared_source.ELECTRONIC_COMPONENTS_DIR = COMPUTER_HARDWARE_DIR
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
    print("Computer Hardware source-backed full layer written.")
    print("Companies:", payload["summary"]["company_count"])
    print("Products:", payload["summary"]["product_count"])
    print("Review items:", payload["summary"]["review_count"])
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
