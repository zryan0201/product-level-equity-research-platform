"""Build the full source-backed Computer Services layer from cached filings."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_source_backed_full as shared_source
from build_computer_services_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    COMPUTER_SERVICES_DIR,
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
    "it_consulting_and_systems_integration": [
        "consulting",
        "systems integration",
        "system integration",
        "implementation",
        "technology transformation",
        "digital transformation",
        "managed services",
        "IT services",
        "professional services",
    ],
    "cloud_infrastructure_and_managed_platforms": [
        "cloud",
        "cloud computing",
        "hosting",
        "managed cloud",
        "data center",
        "GPU cloud",
        "infrastructure",
        "storage services",
        "data management",
    ],
    "payments_transaction_and_fintech_processing": [
        "payment processing",
        "payments",
        "merchant",
        "acquiring",
        "issuing",
        "transaction processing",
        "card processing",
        "fintech",
        "digital wallet",
    ],
    "business_process_and_data_processing_services": [
        "payroll",
        "human capital management",
        "business process",
        "data processing",
        "outsourcing",
        "back office",
        "financial information processing",
        "operations support",
    ],
    "cybersecurity_network_and_it_operations_services": [
        "cybersecurity",
        "security operations",
        "network operations",
        "monitoring",
        "managed detection",
        "technical support",
        "repair services",
        "systems operations",
    ],
    "dlt_crypto_and_digital_asset_infrastructure": [
        "distributed ledger",
        "DLT",
        "blockchain",
        "crypto",
        "digital asset",
        "bitcoin",
        "mining infrastructure",
        "tokenization",
    ],
    "computer_services_general_review": [
        "computer services",
        "IT services",
        "technology services",
        "solutions",
        "platform",
        "services",
        "support",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "service",
    "services",
    "solution",
    "solutions",
    "platform",
    "technology",
    "customer",
    "business",
    "operations",
]


def build_source_backed_full() -> dict[str, Any]:
    """Build source-backed records using shared extraction mechanics."""
    configure_shared_source()
    payload = shared_source.build_source_backed_full()
    payload = relabel_payload(payload)
    payload["full_id"] = "computer_services_source_backed_full_company_layer"
    payload["source_policy"] = (
        "Use locally cached official SEC annual/interim filings when available, falling back to the newest cached filing. "
        "Product/service records inherit the first-pass Computer Services lane and attach filing evidence from matching text."
    )
    shared_source.write_json(FULL_OUTPUT_PATH, payload)
    shared_source.write_json(FULL_COMPANY_PROFILES_PATH, {"company_profiles": payload["company_profiles"]})
    shared_source.write_json(FULL_SEGMENTS_PATH, {"segments": payload["segments"]})
    shared_source.write_json(FULL_PRODUCTS_PATH, {"products": payload["products"]})
    shared_source.write_json(FULL_COMPARISONS_PATH, {"comparison_records": payload["comparison_records"]})
    shared_source.write_json(FULL_REVIEW_QUEUE_PATH, {"review_count": len(payload["review_queue"]), "items": payload["review_queue"]})
    return payload


def relabel_payload(value: Any) -> Any:
    """Replace inherited Electronic Components wording in reused shared outputs."""
    if isinstance(value, dict):
        return {key: relabel_payload(item) for key, item in value.items()}
    if isinstance(value, list):
        return [relabel_payload(item) for item in value]
    if isinstance(value, str):
        return (
            value.replace("Electronic Components", "Computer Services")
            .replace("electronic components", "computer services")
            .replace("Electronic components", "Computer services")
        )
    return value


def configure_shared_source() -> None:
    """Point shared source-backed helper at Computer Services files."""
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
    shared_source.ELECTRONIC_COMPONENTS_DIR = COMPUTER_SERVICES_DIR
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
    print("Computer Services source-backed full layer written.")
    print("Companies:", len(payload["company_profiles"]))
    print("Products:", len(payload["products"]))
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
