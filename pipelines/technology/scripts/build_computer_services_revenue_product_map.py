"""Build revenue-source and important-product context for Computer Services."""

from __future__ import annotations

import argparse
import re
from typing import Any

if __package__ in {None, ""}:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_computer_services_source_backed_full import FULL_OUTPUT_PATH, LANE_EVIDENCE_TERMS
from build_computer_services_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    COMPUTER_SERVICES_DIR,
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

COMPUTER_SERVICES_SOURCE_TABLE_PATTERN = re.compile(
    r"revenue by|revenues by|net revenue by|net sales by|disaggregated revenue|segment revenue|"
    r"reportable segment|sales by segment|revenue.*(?:services|solutions|platform|cloud|consulting|"
    r"transaction|payment|processing|outsourcing|managed|support|infrastructure)",
    re.IGNORECASE,
)

COMPUTER_SERVICES_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"consulting|integration|cloud|managed|services|support|transaction|payment|processing|"
    r"outsourcing|infrastructure|data|network|security|digital|platform|business process",
    re.IGNORECASE,
)

COMPUTER_SERVICES_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"advertising|interest income|interest expense|corporate|unallocated|other income|other expense|"
    r"shareholder|stockholder|supplier|adjustments|eliminations|intersegment|inter-segment|"
    r"geographic|foreign exchange|fx|tax|restructuring|"
    r"basic|diluted|weighted average|earnings per|per share|common stock|preferred stock|"
    r"class a|class b|redeemable|reclassification|issuance|conversion|convertible|dividend|"
    r"assets|liabilities|cash flows?|debt|lease|expense|expenses|cost of revenue|cost of services|"
    r"sales and marketing|general and administrative|research and development|operating income|net income|loss|"
    r"marketable securities|maturities|reallocation|^reportable$|^total reportable$",
    re.IGNORECASE,
)

COMPUTER_SERVICES_GEOGRAPHIC_LABELS = {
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
    "IBM": [
        {
            "source_name": "Consulting, Software, Infrastructure and Financing",
            "aliases": ["Consulting", "Infrastructure", "Hybrid Cloud", "Red Hat"],
            "products": ["hybrid cloud consulting", "systems integration", "managed infrastructure services", "Red Hat platforms"],
            "description": "IBM Computer Services context centers on consulting, systems integration, hybrid cloud operations, and managed infrastructure.",
        }
    ],
    "ACN": [
        {
            "source_name": "Consulting and managed services",
            "aliases": ["Consulting", "Managed Services", "Strategy & Consulting", "Technology"],
            "products": ["technology consulting", "systems integration", "managed services", "cloud transformation services"],
            "description": "Accenture provides consulting, systems integration, cloud transformation, and managed technology services.",
        }
    ],
    "CRWV": [
        {
            "source_name": "Cloud infrastructure services",
            "aliases": ["cloud", "GPU", "compute", "data center"],
            "products": ["GPU cloud compute", "AI cloud infrastructure", "managed cloud services"],
            "description": "CoreWeave provides cloud infrastructure and GPU compute services for AI and high-performance workloads.",
        }
    ],
    "FISV": [
        {
            "source_name": "Merchant and financial transaction processing",
            "aliases": ["Merchant", "Financial", "Payments", "Processing"],
            "products": ["merchant acquiring", "payment processing", "card issuing processing", "financial transaction services"],
            "description": "Fiserv provides merchant, banking, and financial transaction processing technology services.",
        }
    ],
    "FIS": [
        {
            "source_name": "Banking and capital-market processing",
            "aliases": ["Banking Solutions", "Capital Market", "Merchant"],
            "products": ["banking processing platforms", "capital markets processing", "payment processing services"],
            "description": "FIS provides banking, payments, and capital-markets processing and technology services.",
        }
    ],
    "XYZ": [
        {
            "source_name": "Payments and financial services ecosystem",
            "aliases": ["Cash App", "Square", "payments", "merchant"],
            "products": ["Square seller services", "Cash App services", "payment processing", "merchant services"],
            "description": "Block provides payments, merchant services, and consumer financial technology services.",
        }
    ],
    "PAYX": [
        {
            "source_name": "Payroll and HCM services",
            "aliases": ["payroll", "HCM", "human capital management"],
            "products": ["payroll processing", "HCM solutions", "HR outsourcing services"],
            "description": "Paychex provides payroll, human-capital-management, and HR outsourcing services.",
        }
    ],
    "INFY": [
        {
            "source_name": "Digital services and consulting",
            "aliases": ["digital services", "consulting", "systems integration"],
            "products": ["digital transformation services", "IT consulting", "systems integration", "managed services"],
            "description": "Infosys provides digital transformation, IT consulting, systems integration, and managed services.",
        }
    ],
    "CTSH": [
        {
            "source_name": "Technology services and consulting",
            "aliases": ["technology services", "consulting", "digital"],
            "products": ["IT consulting", "application services", "digital engineering", "managed services"],
            "description": "Cognizant provides IT consulting, application services, digital engineering, and managed operations.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important services/products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    payload = relabel_payload(payload)
    payload["map_id"] = "computer_services_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Computer Services",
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
            value.replace("Electronic Components", "Computer Services")
            .replace("electronic components", "computer services")
            .replace("Electronic components", "Computer services")
        )
    return value


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Computer Services files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = COMPUTER_SERVICES_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = COMPUTER_SERVICES_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = COMPUTER_SERVICES_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = COMPUTER_SERVICES_BAD_SOURCE_LABEL_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = COMPUTER_SERVICES_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES
    shared_revenue.filter_electronic_candidates = filter_computer_services_candidates


def filter_computer_services_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter Computer Services revenue rows and rank disclosed service lines first."""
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
    print("Computer Services revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
