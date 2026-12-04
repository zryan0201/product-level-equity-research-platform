"""Build revenue-source and important-product context for Consumer Digital Services."""

from __future__ import annotations

import argparse
import re
from typing import Any

if __package__ in {None, ""}:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_consumer_digital_services_source_backed_full import FULL_OUTPUT_PATH, LANE_EVIDENCE_TERMS
from build_consumer_digital_services_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    CONSUMER_DIGITAL_SERVICES_DIR,
    OUTPUTS_DIR,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
)
from icb_technology_taxonomy import BASE_DIR

ORIGINAL_FILTER_REVENUE_CANDIDATES = shared_revenue.filter_electronic_candidates

REVENUE_PRODUCT_MAP_JSON_PATH = OUTPUTS_DIR / "revenue_product_map.json"
REVENUE_PRODUCT_MAP_CSV_PATH = OUTPUTS_DIR / "revenue_product_map.csv"
REVENUE_PRODUCT_REVIEW_PATH = REVIEW_DIR / "revenue_product_map_review_queue.json"
REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVIEW_DIR / "revenue_product_manual_overrides.json"

CONSUMER_DIGITAL_SOURCE_TABLE_PATTERN = re.compile(
    r"revenue by|revenues by|net revenue by|disaggregated revenue|segment revenue|reportable segment|"
    r"sales by segment|revenue.*(?:mobility|delivery|marketplace|commerce|merchant|advertising|"
    r"subscription|content|platform|services|gross bookings|payments|media|consumer|data|travel|"
    r"tickets?|events?|memberships?)|advertising revenue|subscription revenue|marketplace revenue|"
    r"merchant solutions revenue|subscription solutions revenue|service revenue|product revenue",
    re.IGNORECASE,
)

CONSUMER_DIGITAL_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"mobility|delivery|freight|commerce|merchant|marketplace|GMV|gross bookings|advertising|"
    r"marketing|campaign|audience|subscription|content|social|consumer|platform|data|media|"
    r"travel|ticket|event|booking|payments?|services?|membership|premium|creator|monetization",
    re.IGNORECASE,
)

CONSUMER_DIGITAL_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"interest income|interest expense|corporate|unallocated|other income|other expense|"
    r"shareholder|stockholder|supplier|adjustments|eliminations|intersegment|inter-segment|"
    r"geographic|foreign exchange|fx|tax|restructuring|"
    r"basic|diluted|weighted average|earnings per|per share|common stock|preferred stock|"
    r"class a|class b|redeemable|reclassification|issuance|conversion|convertible|dividend|"
    r"assets|liabilities|cash flows?|debt|lease|expense|expenses|cost of revenue|cost of services|"
    r"sales and marketing|general and administrative|research and development|operating income|net income|loss|"
    r"deferred revenue|contract liabilit|remaining performance obligation|\bRPO\b|\bARR\b|bookings only|"
    r"customer deposits?|available-for-sale|marketable securities|acquisition holdback|vesting of|stock options?|"
    r"maturities|reallocation|^reportable$|^total reportable$",
    re.IGNORECASE,
)

CONSUMER_DIGITAL_GEOGRAPHIC_LABELS = {
    "u.s.",
    "us",
    "usa",
    "united states",
    "americas",
    "north america",
    "europe",
    "emea",
    "asia",
    "asia pacific",
    "international",
    "latin america",
}

TEXT_SOURCE_RULES = {
    "UBER": [
        {
            "source_name": "Mobility",
            "aliases": ["rides", "ride-hailing", "mobility gross bookings"],
            "products": ["Uber rides", "Uber for Business", "Uber Reserve"],
            "description": "Uber mobility revenue is tied to ride-hailing and related consumer transportation platform services.",
        },
        {
            "source_name": "Delivery",
            "aliases": ["Uber Eats", "delivery gross bookings"],
            "products": ["Uber Eats", "grocery delivery", "merchant delivery services"],
            "description": "Uber delivery revenue comes from consumer food, grocery, and merchant delivery marketplace services.",
        },
        {
            "source_name": "Freight",
            "aliases": ["Uber Freight"],
            "products": ["Uber Freight"],
            "description": "Uber Freight connects shippers and carriers through a logistics marketplace platform.",
        },
    ],
    "SHOP": [
        {
            "source_name": "Subscription solutions",
            "aliases": ["subscription solutions", "merchant subscription"],
            "products": ["Shopify plans", "Shopify Plus", "merchant storefront tools"],
            "description": "Shopify subscription solutions revenue comes from merchant storefront, commerce software, and platform subscription plans.",
        },
        {
            "source_name": "Merchant solutions",
            "aliases": ["merchant solutions", "payments", "Shopify Payments"],
            "products": ["Shopify Payments", "Shopify Capital", "Shopify Shipping"],
            "description": "Shopify merchant solutions revenue comes from payments, shipping, capital, and other commerce services tied to merchant GMV.",
        },
    ],
    "GRAB": [
        {
            "source_name": "Deliveries",
            "aliases": ["food deliveries", "delivery"],
            "products": ["GrabFood", "GrabMart", "merchant delivery"],
            "description": "Grab delivery revenue is generated from food, grocery, and merchant delivery marketplace services.",
        },
        {
            "source_name": "Mobility",
            "aliases": ["rides", "mobility"],
            "products": ["Grab rides", "ride-hailing", "transportation services"],
            "description": "Grab mobility revenue is tied to ride-hailing and transport services on its consumer super-app platform.",
        },
        {
            "source_name": "Financial services",
            "aliases": ["payments", "fintech"],
            "products": ["GrabPay", "lending", "insurance"],
            "description": "Grab financial services revenue comes from payments and fintech products connected to its consumer and merchant ecosystem.",
        },
    ],
    "LYFT": [
        {
            "source_name": "Rideshare marketplace",
            "aliases": ["rideshare", "rides", "bikes", "scooters"],
            "products": ["Lyft rides", "Lyft Business", "bikes and scooters"],
            "description": "Lyft revenue is primarily generated through its rideshare and urban mobility marketplace.",
        }
    ],
    "DUOL": [
        {
            "source_name": "Subscription and advertising",
            "aliases": ["Super Duolingo", "Max", "advertising"],
            "products": ["Duolingo app", "Super Duolingo", "Duolingo Max", "Duolingo English Test"],
            "description": "Duolingo monetizes consumer language-learning products through subscriptions, advertising, and testing services.",
        }
    ],
    "ZETA": [
        {
            "source_name": "Zeta Marketing Platform",
            "aliases": ["ZMP", "marketing platform", "data cloud"],
            "products": ["Zeta Marketing Platform", "Zeta Data Cloud", "email and omnichannel marketing"],
            "description": "Zeta revenue is tied to marketing automation, data-driven advertising, and omnichannel campaign services.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important services/products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    payload = relabel_payload(payload)
    payload["map_id"] = "consumer_digital_services_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Consumer Digital Services",
    )
    shared_revenue.write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    shared_revenue.write_csv(
        REVENUE_PRODUCT_MAP_CSV_PATH,
        [shared_revenue.csv_row(record) for record in payload.get("company_records", [])],
        shared_revenue.CSV_FIELDS,
    )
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


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Consumer Digital Services files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = CONSUMER_DIGITAL_SERVICES_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = CONSUMER_DIGITAL_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = CONSUMER_DIGITAL_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = CONSUMER_DIGITAL_BAD_SOURCE_LABEL_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = CONSUMER_DIGITAL_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES
    shared_revenue.filter_electronic_candidates = filter_consumer_digital_candidates


def filter_consumer_digital_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter Consumer Digital Services revenue rows and rank disclosed monetization lines first."""
    filtered = ORIGINAL_FILTER_REVENUE_CANDIDATES(candidates, profile)
    filtered.sort(key=candidate_revenue_sort_key)
    return filtered


def candidate_revenue_sort_key(candidate: dict[str, Any]) -> tuple[int, float, str]:
    """Sort disclosed revenue candidates before weaker table rows."""
    try:
        revenue_value = float(candidate.get("revenue"))
    except (TypeError, ValueError):
        revenue_value = None
    if revenue_value is not None:
        return (0, -revenue_value, str(candidate.get("source_name", "")))
    try:
        percent_value = float(candidate.get("revenue_percent"))
    except (TypeError, ValueError):
        percent_value = None
    if percent_value is not None:
        return (1, -percent_value, str(candidate.get("source_name", "")))
    return (2, 0.0, str(candidate.get("source_name", "")))


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    payload = build_revenue_product_map()
    print("Consumer Digital Services revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
