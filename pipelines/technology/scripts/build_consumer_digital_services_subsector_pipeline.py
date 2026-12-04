"""Build the ICB Technology subsector pipeline for Consumer Digital Services."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_subsector_pipeline as shared_pipeline
from build_technology_company_mappings import MASTER_COMPANY_UNIVERSE_PATH, write_company_mappings
from icb_technology_taxonomy import BASE_DIR

CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE = "10101020"
SOFTWARE_SERVICES_SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101010_software_and_computer_services"
)
CONSUMER_DIGITAL_SERVICES_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "subsectors" / "10101020_consumer_digital_services"
PIPELINE_CONFIG_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "pipeline_config.json"
OUTPUTS_DIR = CONSUMER_DIGITAL_SERVICES_DIR / "outputs"
REVIEW_DIR = CONSUMER_DIGITAL_SERVICES_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "consumer_digital_services_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "consumer_digital_services_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "consumer_digital_services_review_queue.json"
SEC_FILING_INVENTORY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "inputs" / "sec_company_profiles.json"
MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH = OUTPUTS_DIR / "manual_consumer_digital_lane_overrides.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10101020_consumer_digital_services_pipeline.json"
)
HARDWARE_MANUAL_ACCURACY_REGISTRY_PATH = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "manual_accuracy_review_registry.json"
)
SOFTWARE_SERVICES_MANUAL_ACCURACY_REGISTRY_PATH = (
    SOFTWARE_SERVICES_SECTOR_DIR / "outputs" / "manual_accuracy_review_registry.json"
)

LANE_DEFINITIONS = {
    "mobility_delivery_and_local_services_platforms": {
        "label": "Mobility, Delivery and Local Services Platforms",
        "description": "Consumer or merchant-facing digital platforms for rides, delivery, local services, logistics matching, and on-demand marketplace activity.",
        "technology_tags": ["mobility_platform", "delivery_platform", "local_services", "marketplace", "consumer_platform"],
        "deployment_context": ["consumer mobility", "merchant delivery", "local commerce", "on-demand services"],
        "customer_use_cases": ["ride hailing", "delivery ordering", "local service booking", "driver and merchant marketplace operations"],
    },
    "digital_commerce_marketplace_and_merchant_platforms": {
        "label": "Digital Commerce, Marketplace and Merchant Platforms",
        "description": "Consumer commerce marketplaces, merchant storefront platforms, e-commerce enablement, and platform services tied to digital buying and selling.",
        "technology_tags": ["digital_commerce", "marketplace", "merchant_platform", "ecommerce", "consumer_transactions"],
        "deployment_context": ["online commerce", "merchant storefronts", "consumer marketplaces", "retail media"],
        "customer_use_cases": ["online shopping", "merchant enablement", "marketplace transactions", "consumer digital payments"],
    },
    "advertising_marketing_data_and_creator_monetization_platforms": {
        "label": "Advertising, Marketing Data and Creator Monetization Platforms",
        "description": "Digital advertising platforms, marketing-data platforms, ad-tech infrastructure, retail media, audience measurement, and creator monetization services.",
        "technology_tags": ["digital_advertising", "marketing_data", "adtech", "audience_measurement", "creator_monetization"],
        "deployment_context": ["advertiser platforms", "publisher monetization", "retail media", "consumer data insight"],
        "customer_use_cases": ["digital ad delivery", "audience targeting", "campaign measurement", "publisher monetization"],
    },
    "consumer_content_social_education_and_community_platforms": {
        "label": "Consumer Content, Social, Education and Community Platforms",
        "description": "Consumer digital platforms for social networking, dating, learning, streaming, audio, creator content, community, and virtual experiences.",
        "technology_tags": ["consumer_content", "social_platform", "digital_learning", "streaming", "virtual_products"],
        "deployment_context": ["mobile apps", "consumer subscriptions", "community platforms", "digital content delivery"],
        "customer_use_cases": ["content consumption", "language learning", "social connection", "dating", "virtual entertainment"],
    },
    "travel_events_ticketing_and_experience_platforms": {
        "label": "Travel, Events, Ticketing and Experience Platforms",
        "description": "Digital platforms for business/consumer travel, events, ticketing, transportation coordination, tolling/payment experiences, and trip management.",
        "technology_tags": ["travel_platform", "ticketing", "experience_platform", "transportation_platform", "trip_management"],
        "deployment_context": ["travel booking", "event commerce", "fleet and trip workflows", "consumer transportation"],
        "customer_use_cases": ["travel booking", "event discovery", "ticket purchase", "trip management", "tolling and parking payments"],
    },
    "consumer_digital_enablement_and_communications_platforms": {
        "label": "Consumer Digital Enablement and Communications Platforms",
        "description": "Consumer-facing or consumer-platform-enabling communication APIs, real-time engagement, AI media tools, data feeds, and digital interaction services.",
        "technology_tags": ["communications_platform", "real_time_engagement", "consumer_ai", "digital_media_tools", "data_platform"],
        "deployment_context": ["consumer apps", "digital media creation", "live engagement", "consumer data platforms"],
        "customer_use_cases": ["real-time voice/video", "consumer app engagement", "AI media creation", "digital interaction"],
    },
    "consumer_digital_services_general_review": {
        "label": "Consumer Digital Services General Review",
        "description": "Consumer Digital Services companies pending source-backed validation against the ICB definition.",
        "technology_tags": ["consumer_digital", "review_required", "digital_platform"],
        "deployment_context": ["consumer digital services", "platform revenue", "advertising and subscription revenue"],
        "customer_use_cases": ["consumer digital platform", "advertising", "content delivery", "virtual products"],
    },
}

TICKER_LANE_OVERRIDES = {
    "UBER": "mobility_delivery_and_local_services_platforms",
    "GRAB": "mobility_delivery_and_local_services_platforms",
    "LYFT": "mobility_delivery_and_local_services_platforms",
    "YMM": "mobility_delivery_and_local_services_platforms",
    "VIA": "mobility_delivery_and_local_services_platforms",
    "RYDE": "mobility_delivery_and_local_services_platforms",
    "MRT": "mobility_delivery_and_local_services_platforms",
    "SHOP": "digital_commerce_marketplace_and_merchant_platforms",
    "GCT": "digital_commerce_marketplace_and_merchant_platforms",
    "PTRN": "digital_commerce_marketplace_and_merchant_platforms",
    "PSQH": "digital_commerce_marketplace_and_merchant_platforms",
    "NXPL": "digital_commerce_marketplace_and_merchant_platforms",
    "YMT": "digital_commerce_marketplace_and_merchant_platforms",
    "TGHL": "digital_commerce_marketplace_and_merchant_platforms",
    "TGL": "digital_commerce_marketplace_and_merchant_platforms",
    "AMZE": "digital_commerce_marketplace_and_merchant_platforms",
    "ZETA": "advertising_marketing_data_and_creator_monetization_platforms",
    "MNTN": "advertising_marketing_data_and_creator_monetization_platforms",
    "IBTA": "advertising_marketing_data_and_creator_monetization_platforms",
    "DSP": "advertising_marketing_data_and_creator_monetization_platforms",
    "PUBM": "advertising_marketing_data_and_creator_monetization_platforms",
    "APPS": "advertising_marketing_data_and_creator_monetization_platforms",
    "SCOR": "advertising_marketing_data_and_creator_monetization_platforms",
    "INUV": "advertising_marketing_data_and_creator_monetization_platforms",
    "VS": "advertising_marketing_data_and_creator_monetization_platforms",
    "DUOL": "consumer_content_social_education_and_community_platforms",
    "LIF": "consumer_content_social_education_and_community_platforms",
    "GRND": "consumer_content_social_education_and_community_platforms",
    "YALA": "consumer_content_social_education_and_community_platforms",
    "ILLR": "consumer_content_social_education_and_community_platforms",
    "BLIV": "consumer_content_social_education_and_community_platforms",
    "CHOW": "consumer_content_social_education_and_community_platforms",
    "JZ": "consumer_content_social_education_and_community_platforms",
    "OBAI": "consumer_content_social_education_and_community_platforms",
    "AUUD": "consumer_content_social_education_and_community_platforms",
    "MYSE": "consumer_content_social_education_and_community_platforms",
    "GGRP": "consumer_content_social_education_and_community_platforms",
    "VTIX": "consumer_content_social_education_and_community_platforms",
    "NAVN": "travel_events_ticketing_and_experience_platforms",
    "VRRM": "travel_events_ticketing_and_experience_platforms",
    "SRAD": "consumer_digital_enablement_and_communications_platforms",
    "API": "consumer_digital_enablement_and_communications_platforms",
    "PERF": "consumer_digital_enablement_and_communications_platforms",
    "XNET": "consumer_digital_enablement_and_communications_platforms",
    "LPSN": "consumer_digital_enablement_and_communications_platforms",
    "GMM": "consumer_digital_enablement_and_communications_platforms",
    "RMSG": "consumer_digital_enablement_and_communications_platforms",
    "LZMH": "consumer_digital_enablement_and_communications_platforms",
    "YB": "consumer_digital_services_general_review",
}

KEYWORD_LANE_RULES = [
    ("mobility_delivery_and_local_services_platforms", ["ride", "mobility", "delivery", "local services", "on-demand", "driver", "freight platform", "transportation network"]),
    ("digital_commerce_marketplace_and_merchant_platforms", ["commerce", "e-commerce", "marketplace", "merchant", "storefront", "online retail", "shopper", "seller"]),
    ("advertising_marketing_data_and_creator_monetization_platforms", ["advertising", "ad platform", "adtech", "marketing", "audience", "campaign", "publisher", "retail media", "monetization"]),
    ("consumer_content_social_education_and_community_platforms", ["social", "dating", "language learning", "education", "streaming", "content", "creator", "community", "audio", "virtual reality"]),
    ("travel_events_ticketing_and_experience_platforms", ["travel", "ticketing", "events", "booking", "trip", "tolling", "parking", "fleet"]),
    ("consumer_digital_enablement_and_communications_platforms", ["real-time engagement", "communications platform", "video api", "voice api", "sports data", "ai media", "live streaming", "digital interaction"]),
]


def build_consumer_digital_services_pipeline() -> dict[str, Any]:
    """Build and write the Consumer Digital Services pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]
    manual_inbound_tickers = load_manual_inbound_tickers()

    official_filings_by_ticker = shared_pipeline.load_official_filings_by_ticker()
    enriched = [
        enrich_company(company, official_filings_by_ticker.get(company["ticker"].upper()))
        for company in company_universe
    ]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE
        or company["ticker"] in manual_inbound_tickers
    ]

    company_profiles = [
        shared_pipeline.build_company_profile(company, "primary_subsector", official_filings_by_ticker)
        for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
    ]
    segments = [shared_pipeline.build_segment(profile) for profile in company_profiles]
    products = [shared_pipeline.build_product(profile) for profile in company_profiles]
    product_tags = shared_pipeline.build_product_tags(products)
    comparison_records = shared_pipeline.build_comparison_records(products)
    ranked_companies = shared_pipeline.build_ranked_companies(company_profiles, comparison_records)
    review_queue = build_review_queue(company_profiles, products, comparison_records)
    evidence_index = shared_pipeline.build_evidence_index()

    payload = {
        "pipeline_id": pipeline_config["pipeline_id"],
        "status": "generated_for_review",
        "taxonomy_record": pipeline_config["subsector"],
        "company_universe": {
            "source_company_count": len(company_universe),
            "primary_subsector_company_count": len(primary_companies),
            "adjacent_product_service_candidate_count": 0,
            "manual_reclassified_inbound_count": len(manual_inbound_tickers),
            "primary_subsector_companies": [
                shared_pipeline.summarize_company(company)
                for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
            ],
            "adjacent_product_service_candidates": [],
            "comparable_policy": "Comparable companies may come from outside the subsector when product/service-level similarity is strong; this seed universe starts with the 10101020 classification plus manual inbound corrections.",
        },
        "source_inventory": shared_pipeline.build_source_inventory(official_filings_by_ticker),
        "company_profiles": company_profiles,
        "segments": segments,
        "products": products,
        "product_tags": product_tags,
        "comparison_records": comparison_records,
        "ranked_companies": ranked_companies,
        "review_queue": review_queue,
        "evidence_index": evidence_index,
        "methodology": {
            "base_pattern": "Ciena-style source-backed pipeline contract: company profile, segment, product, comparison, confidence, review queue, and evidence index.",
            "current_stage": "CSV-classification seed plus product/service-lane inference, enriched with cached official SEC filings where available.",
            "matching_rule": "Product/service lane similarity is the gating criterion. Consumer Digital Services covers consumer digital platforms that primarily monetize through advertising, content delivery, virtual products, marketplace/platform fees, and related subscription/data services.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Consumer Digital Services settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any], sec_record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach Consumer Digital Services lane metadata to a company seed."""
    lane = infer_product_lane(company, sec_record)
    lane_definition = LANE_DEFINITIONS[lane]
    enriched = dict(company)
    enriched["product_lane"] = lane
    enriched["product_lane_label"] = lane_definition["label"]
    enriched["technology_tags"] = lane_definition["technology_tags"]
    enriched["deployment_context"] = lane_definition["deployment_context"]
    enriched["customer_use_cases"] = lane_definition["customer_use_cases"]
    return enriched


def infer_product_lane(company: dict[str, Any], sec_record: dict[str, Any] | None = None) -> str:
    """Infer a first-pass product/service lane from ticker and company text."""
    ticker = company["ticker"].upper()
    manual_lane = load_manual_lane_overrides().get(ticker, "")
    if manual_lane in LANE_DEFINITIONS:
        return manual_lane
    if ticker in TICKER_LANE_OVERRIDES:
        return TICKER_LANE_OVERRIDES[ticker]

    blob = build_lane_inference_blob(company, sec_record)
    lane_scores = []
    for lane, keywords in KEYWORD_LANE_RULES:
        score = sum(blob.count(keyword.lower()) for keyword in keywords)
        if score > 0:
            lane_scores.append((score, lane))
    if lane_scores:
        return sorted(lane_scores, reverse=True)[0][1]
    return "consumer_digital_services_general_review"


def build_lane_inference_blob(company: dict[str, Any], sec_record: dict[str, Any] | None) -> str:
    """Build a conservative lane-inference text blob from seed and cached filing context."""
    pieces = [company.get("company_name", ""), company.get("notes", "")]
    if sec_record:
        sec = sec_record.get("sec", {})
        pieces.extend([sec.get("sic_description", ""), sec.get("entity_name", "")])
        filing = first_text_filing(sec_record)
        if filing:
            text_path = filing.get("local_text_path", "")
            path = BASE_DIR / text_path if text_path else None
            if path and path.exists():
                pieces.append(path.read_text(encoding="utf-8", errors="ignore")[:160_000])
    return " ".join(str(piece or "") for piece in pieces).lower()


def first_text_filing(sec_record: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first cached annual/interim filing with local text."""
    for form_group in ({"10-K", "20-F"}, {"10-Q", "6-K"}):
        for filing in sec_record.get("filings", []):
            if filing.get("form_type") in form_group and filing.get("local_text_path"):
                return filing
    for filing in sec_record.get("filings", []):
        if filing.get("local_text_path"):
            return filing
    return None


def load_manual_lane_overrides() -> dict[str, str]:
    """Load analyst-confirmed Consumer Digital Services lane overrides."""
    if hasattr(load_manual_lane_overrides, "_cache"):
        return getattr(load_manual_lane_overrides, "_cache")
    output: dict[str, str] = {}
    if MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH.exists():
        payload = load_json(MANUAL_CONSUMER_DIGITAL_LANE_OVERRIDE_PATH)
        for record in payload.get("records", []):
            ticker = str(record.get("ticker", "")).upper()
            lane = str(record.get("manual_product_lane", ""))
            if ticker and lane in LANE_DEFINITIONS:
                output[ticker] = lane
    setattr(load_manual_lane_overrides, "_cache", output)
    return output


def load_manual_inbound_tickers() -> set[str]:
    """Load manually reclassified companies whose corrected subsector is 10101020."""
    tickers: set[str] = set()
    for path in (HARDWARE_MANUAL_ACCURACY_REGISTRY_PATH, SOFTWARE_SERVICES_MANUAL_ACCURACY_REGISTRY_PATH):
        if not path.exists():
            continue
        payload = load_json(path)
        for record in payload.get("records", []):
            corrected_code = (
                record.get("third_pass_final_subsector_code")
                or record.get("corrected_subsector_code")
                or ""
            )
            if corrected_code != CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE:
                continue
            ticker = record.get("ticker", "").upper()
            if ticker:
                tickers.add(ticker)
    return tickers


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build the analyst review queue with Consumer Digital Services specific flags."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for item in items:
        item["reason"] = (
            str(item.get("reason", ""))
            .replace("electronic components", "consumer digital services")
            .replace("Electronic Components", "Consumer Digital Services")
        )
    for product in products:
        if product["product_lane"] == "consumer_digital_services_general_review":
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
                    "review_type": "consumer_digital_services_fit_validation",
                    "priority": "high",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": product["product_lane"],
                    "reason": "Manual validation recommended: first-pass lane inference could not assign a specific Consumer Digital Services product/service lane from seed data alone.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for Consumer Digital Services."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Consumer Digital Services"
    app_payload["scope_note"] = (
        "ICB 10101020 scope: consumer digital platforms primarily monetized by advertising, content delivery, "
        "virtual products, platform/marketplace activity, and related subscription or advertiser data services."
    )
    return app_payload


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_consumer_digital_services_pipeline()
    print("Consumer Digital Services pipeline written.")
    print("Company count:", payload["company_universe"]["primary_subsector_company_count"])
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
