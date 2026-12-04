"""Build the full source-backed Consumer Digital Services layer from cached filings."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_source_backed_full as shared_source
from build_consumer_digital_services_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    CONSUMER_DIGITAL_SERVICES_DIR,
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
    "mobility_delivery_and_local_services_platforms": [
        "mobility",
        "ride",
        "ridesharing",
        "delivery",
        "food delivery",
        "grocery delivery",
        "freight",
        "local services",
        "driver",
        "merchant",
        "gross bookings",
    ],
    "digital_commerce_marketplace_and_merchant_platforms": [
        "commerce",
        "marketplace",
        "merchant",
        "storefront",
        "online store",
        "e-commerce",
        "seller",
        "buyer",
        "GMV",
        "gross merchandise",
    ],
    "advertising_marketing_data_and_creator_monetization_platforms": [
        "advertising",
        "marketing",
        "campaign",
        "audience",
        "publisher",
        "ad platform",
        "programmatic",
        "retail media",
        "data cloud",
        "measurement",
    ],
    "consumer_content_social_education_and_community_platforms": [
        "consumer",
        "subscription",
        "content",
        "social",
        "dating",
        "community",
        "language learning",
        "streaming",
        "creator",
        "virtual",
    ],
    "travel_events_ticketing_and_experience_platforms": [
        "travel",
        "booking",
        "trip",
        "events",
        "ticketing",
        "tolling",
        "parking",
        "transportation",
        "fleet",
    ],
    "consumer_digital_enablement_and_communications_platforms": [
        "real-time engagement",
        "communications",
        "voice",
        "video",
        "live streaming",
        "sports data",
        "AI",
        "digital media",
        "consumer app",
        "interaction",
    ],
    "consumer_digital_services_general_review": [
        "digital platform",
        "consumer",
        "advertising",
        "content",
        "subscription",
        "marketplace",
        "virtual product",
        "platform",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "platform",
    "digital",
    "consumer",
    "marketplace",
    "advertising",
    "subscription",
    "content",
    "service",
    "customer",
    "user",
]


def build_source_backed_full() -> dict[str, Any]:
    """Build source-backed records using shared extraction mechanics."""
    configure_shared_source()
    payload = shared_source.build_source_backed_full()
    payload = relabel_payload(payload)
    payload["full_id"] = "consumer_digital_services_source_backed_full_company_layer"
    payload["source_policy"] = (
        "Use locally cached official SEC annual/interim filings when available, falling back to the newest cached filing. "
        "Product/service records inherit the first-pass Consumer Digital Services lane and attach filing evidence from matching text."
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
            value.replace("Electronic Components", "Consumer Digital Services")
            .replace("electronic components", "consumer digital services")
            .replace("Electronic components", "Consumer Digital Services")
        )
    return value


def configure_shared_source() -> None:
    """Point shared source-backed helper at Consumer Digital Services files."""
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
    shared_source.ELECTRONIC_COMPONENTS_DIR = CONSUMER_DIGITAL_SERVICES_DIR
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
    print("Consumer Digital Services source-backed full layer written.")
    print("Companies:", len(payload["company_profiles"]))
    print("Products:", len(payload["products"]))
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
