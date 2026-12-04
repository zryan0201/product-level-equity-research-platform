"""Build completed-subsector layers for Consumer Digital Services with the shared standard."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_software_completed_layers as shared_completed
from build_consumer_digital_services_subsector_pipeline import (
    CONSUMER_DIGITAL_SERVICES_DIR,
    SOFTWARE_SERVICES_SECTOR_DIR,
)

SUBSECTOR = {
    "code": "10101020",
    "label": "Consumer Digital Services",
    "slug": "consumer_digital_services",
    "dir": CONSUMER_DIGITAL_SERVICES_DIR,
    "final_csv_name": "consumer_digital_services_final_all_data.csv",
    "standard_csv_name": "10101020_consumer_digital_services_frontend_standardized_final_all_data.csv",
}

SECTOR_OUTPUTS_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "outputs"
MANUAL_ACCURACY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_REVENUE_OVERRIDE_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "manual_product_review_overrides.json"
SUMMARY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "consumer_digital_services_completed_layers_summary.json"

CONSUMER_DIGITAL_LANE_PRODUCT_CATALOG = {
    "mobility_delivery_and_local_services_platforms": [
        "ride-hailing marketplace services",
        "delivery marketplace services",
        "freight marketplace services",
        "local services platforms",
        "driver and merchant platform services",
    ],
    "digital_commerce_marketplace_and_merchant_platforms": [
        "merchant storefront platforms",
        "marketplace transaction services",
        "commerce platform subscriptions",
        "merchant solutions",
        "digital payments and fulfillment services",
    ],
    "advertising_marketing_data_and_creator_monetization_platforms": [
        "digital advertising platforms",
        "programmatic ad platforms",
        "marketing data platforms",
        "audience measurement services",
        "publisher and creator monetization services",
    ],
    "consumer_content_social_education_and_community_platforms": [
        "consumer content platforms",
        "social and dating platforms",
        "language learning subscriptions",
        "community platforms",
        "virtual content products",
    ],
    "travel_events_ticketing_and_experience_platforms": [
        "travel booking platforms",
        "event and ticketing platforms",
        "trip management services",
        "digital tolling and parking services",
        "consumer transportation experience platforms",
    ],
    "consumer_digital_enablement_and_communications_platforms": [
        "real-time communications APIs",
        "consumer engagement platforms",
        "AI and AR digital media tools",
        "sports data and media feeds",
        "live interaction services",
    ],
    "consumer_digital_services_general_review": [
        "consumer digital platforms",
        "digital platform services",
        "advertising-supported services",
        "subscription digital services",
    ],
}

CONSUMER_DIGITAL_PRODUCT_CATEGORIES = {
    "mobility_delivery_local_services": ["ride", "mobility", "delivery", "freight", "local services", "driver", "merchant"],
    "digital_commerce_marketplace": ["commerce", "marketplace", "merchant", "storefront", "shopping", "e-commerce", "gmv"],
    "advertising_marketing_data": ["advertising", "adtech", "programmatic", "marketing", "audience", "publisher", "campaign"],
    "consumer_content_social_education": ["content", "social", "dating", "learning", "education", "subscription", "community"],
    "travel_events_experience": ["travel", "ticket", "event", "booking", "trip", "tolling", "parking"],
    "consumer_enablement_communications": ["communications", "video", "voice", "engagement", "ai", "ar", "sports data", "media"],
}

CONSUMER_DIGITAL_LANE_FALLBACK_CATEGORY = {
    "mobility_delivery_and_local_services_platforms": "lane_mobility_delivery_local_services_broad",
    "digital_commerce_marketplace_and_merchant_platforms": "lane_digital_commerce_marketplace_broad",
    "advertising_marketing_data_and_creator_monetization_platforms": "lane_advertising_marketing_data_broad",
    "consumer_content_social_education_and_community_platforms": "lane_consumer_content_social_education_broad",
    "travel_events_ticketing_and_experience_platforms": "lane_travel_events_experience_broad",
    "consumer_digital_enablement_and_communications_platforms": "lane_consumer_enablement_communications_broad",
    "consumer_digital_services_general_review": "lane_consumer_digital_general_broad",
}

CONSUMER_DIGITAL_PRODUCT_TYPE_WORDS = {
    "ad",
    "advertising",
    "audience",
    "booking",
    "campaign",
    "commerce",
    "community",
    "consumer",
    "content",
    "creator",
    "delivery",
    "digital",
    "ecommerce",
    "engagement",
    "marketplace",
    "merchant",
    "mobility",
    "platform",
    "programmatic",
    "publisher",
    "ride",
    "service",
    "social",
    "subscription",
    "travel",
    "video",
    "virtual",
}

CONSUMER_DIGITAL_KNOWN_PRODUCT_TERMS = {
    "Duolingo",
    "GrabFood",
    "GrabMart",
    "GrabPay",
    "Grindr",
    "IntentKey",
    "PubMatic",
    "Shopify Payments",
    "Shopify Plus",
    "Super Duolingo",
    "Uber Eats",
    "Uber Freight",
    "Zeta Marketing Platform",
}


def build_consumer_digital_services_completed_layers(
    *,
    run_llm: bool,
    llm_limit: int,
    llm_priorities: set[str],
    fetch_external_sources: bool,
) -> dict[str, Any]:
    """Build all downstream completed-style outputs for Consumer Digital Services."""
    configure_shared_completed()
    summary = shared_completed.build_software_completed_layers(
        run_llm=run_llm,
        llm_limit=llm_limit,
        llm_priorities=llm_priorities,
        fetch_external_sources=fetch_external_sources,
    )
    summary["build_id"] = "consumer_digital_services_completed_layers_v1"
    summary["subsector"] = shared_completed.serializable_config(SUBSECTOR)
    write_json(SUMMARY_PATH, summary)
    return summary


def configure_shared_completed() -> None:
    """Point the Software completed-layer wrapper at Consumer Digital Services."""
    shared_completed.SOFTWARE_DIR = CONSUMER_DIGITAL_SERVICES_DIR
    shared_completed.SOFTWARE_SERVICES_SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    shared_completed.SUBSECTOR = SUBSECTOR
    shared_completed.SUBSECTORS = [SUBSECTOR]
    shared_completed.SECTOR_OUTPUTS_DIR = SECTOR_OUTPUTS_DIR
    shared_completed.MANUAL_ACCURACY_PATH = MANUAL_ACCURACY_PATH
    shared_completed.MANUAL_REVENUE_OVERRIDE_PATH = MANUAL_REVENUE_OVERRIDE_PATH
    shared_completed.MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH
    shared_completed.SOFTWARE_LANE_PRODUCT_CATALOG = CONSUMER_DIGITAL_LANE_PRODUCT_CATALOG
    shared_completed.SOFTWARE_PRODUCT_CATEGORIES = CONSUMER_DIGITAL_PRODUCT_CATEGORIES
    shared_completed.SOFTWARE_LANE_FALLBACK_CATEGORY = CONSUMER_DIGITAL_LANE_FALLBACK_CATEGORY
    shared_completed.SOFTWARE_PRODUCT_TYPE_WORDS = CONSUMER_DIGITAL_PRODUCT_TYPE_WORDS
    shared_completed.SOFTWARE_KNOWN_PRODUCT_TERMS = CONSUMER_DIGITAL_KNOWN_PRODUCT_TERMS
    shared_completed.manual_allows_peer_candidate = manual_allows_peer_candidate


def manual_allows_peer_candidate(
    ticker: str,
    index: dict[str, dict[str, str]] | None = None,
    source_subsector_code: str = "",
) -> bool:
    """Allow manually excluded boundary names as peer references, not as active anchors."""
    record = shared_completed.manual_record_for_subsector(
        ticker,
        source_subsector_code or SUBSECTOR["code"],
        index,
    )
    if not record:
        return True
    scope = record.get("manual_effective_scope_status", "")
    if scope in {
        "current_subsector_validated",
        "current_subsector_adjacent_reference",
        "manual_scope_unclear",
    }:
        return True
    notes = " ".join(
        [
            record.get("manual_evidence_summary", ""),
            record.get("recommended_corrective_action_manual", ""),
            record.get("third_pass_audit_note", ""),
        ]
    ).lower()
    return scope == "reclassify_out_of_current_subsector" and any(
        token in notes for token in ["adjacent", "reference", "boundary", "infrastructure reference"]
    )


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-llm", action="store_true", help="Execute OpenAI-backed LLM revenue reasoning packets.")
    parser.add_argument("--llm-limit", type=int, default=80)
    parser.add_argument("--llm-priorities", default="high,medium,low")
    parser.add_argument("--fetch-external-sources", action="store_true", help="Fetch supplemental external product pages.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    priorities = {item.strip() for item in args.llm_priorities.split(",") if item.strip()}
    summary = build_consumer_digital_services_completed_layers(
        run_llm=args.run_llm,
        llm_limit=args.llm_limit,
        llm_priorities=priorities,
        fetch_external_sources=args.fetch_external_sources,
    )
    print("Consumer Digital Services completed layers written.")
    print("Final exports:", summary["final_exports"])
    print("Active display rows:", summary["active_product_display_row_count"])
    print("Contract gate:", summary["contract_completion_gate"])


if __name__ == "__main__":
    main()
