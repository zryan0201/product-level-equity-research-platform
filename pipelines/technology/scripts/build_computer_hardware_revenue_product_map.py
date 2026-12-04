"""Build revenue-source and important-product context for Computer Hardware."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_computer_hardware_source_backed_full import (
    FULL_OUTPUT_PATH,
    LANE_EVIDENCE_TERMS,
)
from build_computer_hardware_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    COMPUTER_HARDWARE_DIR,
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

COMPUTER_HARDWARE_SOURCE_TABLE_PATTERN = re.compile(
    r"product line|product category|product family|% of revenue|percentage of total revenue|"
    r"revenue by|revenues by|net sales by|net revenue by|disaggregated revenue|segment revenue|"
    r"reportable segment|sales by segment|sales by product|revenue.*(?:products|services|markets|segments|systems|hardware)|"
    r"revenues.*(?:server|storage|network|switch|router|computer|printer|peripheral|quantum|satellite|communications)",
    re.IGNORECASE,
)

COMPUTER_HARDWARE_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"server|storage|network|switch|router|wireless|data center|datacenter|computer|printer|peripheral|"
    r"consumer|client|infrastructure|satellite|communications|optical|quantum|hardware|systems|products|services",
    re.IGNORECASE,
)

COMPUTER_HARDWARE_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"^service$|^services$|^subscription$|^subscriptions$|^software$|^software and services$|"
    r"cost of revenue|cost of sales|gross profit|operating expenses?|operating income|"
    r"research and development|sales and marketing|selling and marketing|general and administrative|"
    r"current portion|non-current portion|deferred contract acquisition|deferred cost|"
    r"advertising|financing|interest income|interest expense|corporate|unallocated|"
    r"other income|other expense|shareholder|stockholder|customer|supplier|"
    r"adjustments|eliminations|intersegment|inter-segment",
    re.IGNORECASE,
)

COMPUTER_HARDWARE_GEOGRAPHIC_LABELS = {
    "u.s.",
    "us",
    "usa",
    "united states",
    "americas",
    "europe",
    "emea",
    "asia",
    "asia pacific",
    "apj",
    "china",
    "japan",
    "korea",
    "taiwan",
    "international",
    "other countries",
}

TEXT_SOURCE_RULES = {
    "AAPL": [
        {
            "source_name": "iPhone, Mac, iPad and Wearables",
            "aliases": ["iPhone", "Mac", "iPad", "Wearables, Home and Accessories"],
            "products": ["iPhone devices", "Mac computers", "iPad tablets", "Apple Watch and accessories"],
            "description": "Apple reports hardware-heavy product categories including iPhone, Mac, iPad, and wearables/accessories.",
        }
    ],
    "CSCO": [
        {
            "source_name": "Networking and security products",
            "aliases": ["Networking", "Security", "switching", "routing"],
            "products": ["Ethernet switching platforms", "routing platforms", "wireless access products", "security appliances"],
            "description": "Cisco hardware context centers on network switching, routing, wireless, and security products.",
        }
    ],
    "ANET": [
        {
            "source_name": "Cloud networking products",
            "aliases": ["switching", "cloud networking", "routing"],
            "products": ["data center switches", "campus switches", "routing platforms"],
            "description": "Arista sells cloud networking hardware and software, especially data-center switching and routing platforms.",
        }
    ],
    "DELL": [
        {
            "source_name": "Infrastructure Solutions Group",
            "aliases": ["Infrastructure Solutions Group", "ISG", "servers", "storage"],
            "products": ["PowerEdge servers", "PowerStore storage", "PowerMax storage", "data center infrastructure systems"],
            "description": "Dell ISG includes servers, storage, and data-center infrastructure products.",
        },
        {
            "source_name": "Client Solutions Group",
            "aliases": ["Client Solutions Group", "CSG", "commercial PCs", "consumer PCs"],
            "products": ["commercial PCs", "consumer PCs", "workstations", "notebooks and desktops"],
            "description": "Dell CSG includes commercial and consumer PCs, workstations, notebooks, and desktops.",
        },
    ],
    "HPE": [
        {
            "source_name": "Servers, hybrid cloud and intelligent edge",
            "aliases": ["Server", "Hybrid Cloud", "Intelligent Edge"],
            "products": ["ProLiant servers", "HPE Alletra storage", "Aruba networking products"],
            "description": "HPE hardware context includes servers, storage, and networking/edge infrastructure.",
        }
    ],
    "HPQ": [
        {
            "source_name": "Personal Systems and Printing",
            "aliases": ["Personal Systems", "Printing"],
            "products": ["notebooks", "desktops", "workstations", "printers"],
            "description": "HP reports PC and printing hardware through Personal Systems and Printing segments.",
        }
    ],
    "SMCI": [
        {
            "source_name": "Server and storage systems",
            "aliases": ["server", "storage", "rack", "AI"],
            "products": ["AI servers", "rackmount servers", "storage systems", "GPU systems"],
            "description": "Super Micro sells server, storage, and GPU/AI compute systems.",
        }
    ],
    "NTAP": [
        {
            "source_name": "Hybrid cloud and storage systems",
            "aliases": ["hybrid cloud", "storage", "all-flash"],
            "products": ["AFF all-flash storage", "FAS storage systems", "storage software and services"],
            "description": "NetApp storage products include all-flash arrays, hybrid storage systems, and related software/services.",
        }
    ],
    "STX": [
        {
            "source_name": "Mass-capacity storage",
            "aliases": ["hard disk drives", "mass capacity", "HDD"],
            "products": ["hard disk drives", "mass-capacity drives", "enterprise storage drives"],
            "description": "Seagate centers its product disclosures on hard disk drives and mass-capacity storage.",
        }
    ],
    "WDC": [
        {
            "source_name": "Flash and HDD storage",
            "aliases": ["flash", "HDD", "SSD", "hard drives"],
            "products": ["solid-state drives", "hard disk drives", "flash storage products"],
            "description": "Western Digital sells HDD, SSD, and flash storage products for client, enterprise, and cloud uses.",
        }
    ],
    "SNDK": [
        {
            "source_name": "Flash storage products",
            "aliases": ["flash", "SSD", "NAND"],
            "products": ["SSD products", "flash storage cards", "embedded flash storage"],
            "description": "SanDisk product context centers on NAND flash and SSD-based storage products.",
        }
    ],
    "CIEN": [
        {
            "source_name": "Networking Platforms",
            "aliases": ["Networking Platforms", "optical networking", "packet-optical"],
            "products": ["6500 Packet-Optical Platform", "WaveLogic coherent optics", "routing and switching platforms"],
            "description": "Ciena Networking Platforms include optical transport, packet-optical, coherent routing, and switching products.",
        }
    ],
    "NOK": [
        {
            "source_name": "Network infrastructure and mobile networks",
            "aliases": ["Network Infrastructure", "Mobile Networks", "IP Networks", "Optical Networks"],
            "products": ["IP routing platforms", "optical networking systems", "radio access network hardware"],
            "description": "Nokia hardware context includes IP, optical, fixed, and mobile network equipment.",
        }
    ],
    "ERIC": [
        {
            "source_name": "Networks hardware and services",
            "aliases": ["Networks", "radio", "RAN"],
            "products": ["radio access network hardware", "baseband products", "transport network products"],
            "description": "Ericsson Networks includes radio, baseband, and other telecom network hardware and software.",
        }
    ],
    "IONQ": [
        {
            "source_name": "Quantum computing systems",
            "aliases": ["quantum computing", "trapped ion", "quantum computer"],
            "products": ["trapped-ion quantum computers", "quantum cloud access", "quantum control systems"],
            "description": "IonQ offers trapped-ion quantum computing systems and access to quantum compute resources.",
        }
    ],
    "QBTS": [
        {
            "source_name": "Quantum computing systems and services",
            "aliases": ["quantum annealing", "quantum computing"],
            "products": ["quantum annealing systems", "gate-model quantum systems", "Leap quantum cloud service"],
            "description": "D-Wave provides quantum computing systems, cloud access, and related services.",
        }
    ],
    "LOGI": [
        {
            "source_name": "Personal workspace, gaming and video collaboration",
            "aliases": ["mice", "keyboards", "gaming", "video collaboration"],
            "products": ["mice", "keyboards", "webcams", "gaming headsets", "video collaboration devices"],
            "description": "Logitech sells peripherals and collaboration hardware across personal workspace, gaming, and video categories.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    payload["map_id"] = "computer_hardware_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Computer Hardware",
    )
    shared_revenue.write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    return payload


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Computer Hardware files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = COMPUTER_HARDWARE_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = COMPUTER_HARDWARE_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = COMPUTER_HARDWARE_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = COMPUTER_HARDWARE_BAD_SOURCE_LABEL_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = COMPUTER_HARDWARE_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES
    shared_revenue.filter_electronic_candidates = filter_computer_hardware_candidates


def filter_computer_hardware_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter Computer Hardware revenue rows and rank product labels by disclosed revenue."""
    filtered = ORIGINAL_FILTER_REVENUE_CANDIDATES(candidates, profile)
    filtered.sort(key=candidate_revenue_sort_key)
    return filtered


def candidate_revenue_sort_key(candidate: dict[str, Any]) -> tuple[int, float, str]:
    """Sort disclosed revenue candidates before weaker table rows."""
    revenue = candidate.get("revenue")
    try:
        revenue_value = float(revenue)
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
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_revenue_product_map()
    print("Computer Hardware revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
