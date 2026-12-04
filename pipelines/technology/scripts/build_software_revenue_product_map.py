"""Build revenue-source and important-product context for Software."""

from __future__ import annotations

import argparse
import re
from typing import Any

if __package__ in {None, ""}:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_software_source_backed_full import FULL_OUTPUT_PATH, LANE_EVIDENCE_TERMS
from build_software_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    SOFTWARE_DIR,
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

SOFTWARE_SOURCE_TABLE_PATTERN = re.compile(
    r"revenue by|revenues by|net revenue by|net sales by|disaggregated revenue|segment revenue|"
    r"reportable segment|sales by segment|sales by product|revenue.*(?:subscription|license|support|"
    r"maintenance|SaaS|software|cloud|platform|services|products|security|data|analytics|"
    r"applications|professional services)|subscription revenue|license revenue|maintenance revenue|"
    r"software revenue|cloud services revenue|product revenue|service revenue",
    re.IGNORECASE,
)

SOFTWARE_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"subscription|license|maintenance|support|SaaS|cloud|software|platform|professional services|"
    r"product|service|security|identity|data|analytics|database|\bAI\b|artificial intelligence|application|workflow|"
    r"payments|tax|accounting|design|engineering|EDA|DevOps|observability",
    re.IGNORECASE,
)

SOFTWARE_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"advertising|interest income|interest expense|corporate|unallocated|other income|other expense|"
    r"shareholder|stockholder|supplier|adjustments|eliminations|intersegment|inter-segment|"
    r"geographic|foreign exchange|fx|tax|restructuring|"
    r"basic|diluted|weighted average|earnings per|per share|common stock|preferred stock|"
    r"class a|class b|redeemable|reclassification|issuance|conversion|convertible|dividend|"
    r"assets|liabilities|cash flows?|debt|lease|expense|expenses|cost of revenue|cost of services|"
    r"sales and marketing|general and administrative|research and development|operating income|net income|loss|"
    r"deferred revenue|contract liabilit|remaining performance obligation|\bRPO\b|\bARR\b|annual recurring revenue|"
    r"average subscription revenue per customer|bookings|billings|customer deposits?|channel partners?|"
    r"available-for-sale|marketable securities|acquisition holdback|accrued marketing|vesting of|stock options?|"
    r"maturities|reallocation|"
    r"^reportable$|^total reportable$",
    re.IGNORECASE,
)

SOFTWARE_GEOGRAPHIC_LABELS = {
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
    "MSFT": [
        {
            "source_name": "Productivity and Business Processes",
            "aliases": ["Office", "Microsoft 365", "Dynamics", "LinkedIn"],
            "products": ["Microsoft 365", "Office Commercial", "Dynamics 365", "LinkedIn"],
            "description": "Microsoft discloses productivity and business process software including Microsoft 365, Office, Dynamics, and LinkedIn.",
        },
        {
            "source_name": "Intelligent Cloud",
            "aliases": ["Azure", "server products", "cloud services"],
            "products": ["Azure", "server products", "cloud services"],
            "description": "Microsoft's intelligent cloud context includes Azure and server/cloud platform software.",
        },
        {
            "source_name": "More Personal Computing",
            "aliases": ["Windows", "Devices", "Gaming", "Search"],
            "products": ["Windows", "Microsoft Devices", "search advertising"],
            "description": "Microsoft reports Windows and device/software-adjacent revenue inside More Personal Computing; gaming should be reviewed separately under the ICB exclusion.",
        }
    ],
    "ORCL": [
        {
            "source_name": "Cloud services and license support",
            "aliases": ["cloud services", "license support", "Oracle Cloud"],
            "products": ["Oracle Cloud Infrastructure", "Oracle Database", "Fusion Cloud Applications", "NetSuite"],
            "description": "Oracle's software revenue context centers on cloud services, database products, enterprise applications, and license support.",
        }
    ],
    "CRM": [
        {
            "source_name": "Subscription and support",
            "aliases": ["Sales Cloud", "Service Cloud", "Platform", "Data Cloud", "Slack"],
            "products": ["Sales Cloud", "Service Cloud", "Platform", "Data Cloud", "Slack"],
            "description": "Salesforce reports subscription and support revenue across cloud application families such as Sales, Service, Platform, Data Cloud, and Slack.",
        }
    ],
    "PANW": [
        {
            "source_name": "Product, subscription and support",
            "aliases": ["Strata", "Prisma", "Cortex", "Unit 42"],
            "products": ["Strata network security", "Prisma cloud security", "Cortex security operations", "Unit 42 services"],
            "description": "Palo Alto Networks software context includes cybersecurity products, subscription security services, support, and threat-intelligence platforms.",
        }
    ],
    "CRWD": [
        {
            "source_name": "Subscription",
            "aliases": ["Falcon", "endpoint", "cloud security", "identity"],
            "products": ["Falcon platform", "endpoint security modules", "cloud security modules", "identity protection modules"],
            "description": "CrowdStrike reports primarily subscription revenue tied to the Falcon cybersecurity platform and related modules.",
        }
    ],
    "ADBE": [
        {
            "source_name": "Digital Media and Digital Experience",
            "aliases": ["Creative Cloud", "Document Cloud", "Experience Cloud"],
            "products": ["Creative Cloud", "Document Cloud", "Experience Cloud"],
            "description": "Adobe's software revenue context centers on Creative Cloud, Document Cloud, and Digital Experience software offerings.",
        }
    ],
    "CDNS": [
        {
            "source_name": "Electronic design automation software and IP",
            "aliases": ["EDA", "IP", "Verification", "Digital IC", "Custom IC"],
            "products": ["Digital IC design software", "verification software", "custom IC design software", "IP products"],
            "description": "Cadence provides EDA software, verification tools, design IP, and system design software.",
        }
    ],
    "SNPS": [
        {
            "source_name": "Design Automation, Design IP, and Software Integrity",
            "aliases": ["EDA", "Design IP", "Software Integrity"],
            "products": ["EDA design automation software", "Design IP", "software integrity tools"],
            "description": "Synopsys reports software and IP revenue across design automation, design IP, and software integrity product families.",
        }
    ],
    "NOW": [
        {
            "source_name": "Subscription",
            "aliases": ["IT Service Management", "IT Operations Management", "Customer Workflows", "Creator Workflows"],
            "products": ["IT Service Management", "IT Operations Management", "Customer Workflows", "Creator Workflows"],
            "description": "ServiceNow reports subscription software revenue for workflow automation across IT, customer, creator, and employee workflows.",
        }
    ],
    "DDOG": [
        {
            "source_name": "Subscription",
            "aliases": ["observability", "infrastructure monitoring", "APM", "logs"],
            "products": ["Infrastructure Monitoring", "APM", "Log Management", "Cloud Security"],
            "description": "Datadog reports subscription revenue tied to its observability, monitoring, security, and developer operations platform.",
        }
    ],
    "SNOW": [
        {
            "source_name": "Product revenue",
            "aliases": ["Data Cloud", "Snowflake platform"],
            "products": ["Snowflake Data Cloud", "data warehouse", "data lake", "AI Data Cloud"],
            "description": "Snowflake reports product revenue from usage of its cloud data platform and related data/AI workloads.",
        }
    ],
    "MDB": [
        {
            "source_name": "Subscription",
            "aliases": ["MongoDB Atlas", "Enterprise Advanced"],
            "products": ["MongoDB Atlas", "Enterprise Advanced", "Community Server services"],
            "description": "MongoDB reports subscription revenue from Atlas and enterprise database software subscriptions.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important services/products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    payload = relabel_payload(payload)
    payload["map_id"] = "software_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Software",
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
            value.replace("Electronic Components", "Software")
            .replace("electronic components", "software")
            .replace("Electronic components", "Software")
        )
    return value


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Software files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = SOFTWARE_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = SOFTWARE_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = SOFTWARE_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = SOFTWARE_BAD_SOURCE_LABEL_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = SOFTWARE_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES
    shared_revenue.filter_electronic_candidates = filter_software_candidates


def filter_software_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter Software revenue rows and rank disclosed service lines first."""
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
    print("Software revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
