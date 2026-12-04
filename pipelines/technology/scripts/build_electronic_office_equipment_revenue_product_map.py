"""Build revenue-source and important-product context for Electronic Office Equipment."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_electronic_office_equipment_source_backed_full import FULL_OUTPUT_PATH, LANE_EVIDENCE_TERMS
from build_electronic_office_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    ELECTRONIC_OFFICE_EQUIPMENT_DIR,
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

OFFICE_SOURCE_TABLE_PATTERN = re.compile(
    r"product line|product category|product family|% of revenue|percentage of total revenue|"
    r"revenue by|revenues by|net sales by|net revenue by|disaggregated revenue|segment revenue|"
    r"reportable segment|sales by segment|sales by product|revenue.*(?:products|services|markets|segments|hardware|systems|devices)|"
    r"revenues.*(?:printer|printing|barcode|rfid|pos|atm|kiosk|terminal|display|signage|self-service)",
    re.IGNORECASE,
)

OFFICE_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"printer|printing|label|barcode|rfid|mobile computer|data capture|pos|point of sale|atm|"
    r"kiosk|self-service|terminal|payment|display|signage|interactive|product|hardware|systems|devices|services",
    re.IGNORECASE,
)

OFFICE_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"interest income|interest expense|corporate|unallocated|other income|other expense|"
    r"cost of revenue|cost of sales|gross profit|operating expenses?|operating income|"
    r"research and development|sales and marketing|selling and marketing|general and administrative|"
    r"shareholder|stockholder|adjustments|eliminations|intersegment|inter-segment|tax|financing",
    re.IGNORECASE,
)

OFFICE_GEOGRAPHIC_LABELS = {
    "u.s.",
    "us",
    "usa",
    "united states",
    "americas",
    "europe",
    "emea",
    "asia",
    "asia pacific",
    "china",
    "japan",
    "international",
    "other countries",
}

TEXT_SOURCE_RULES = {
    "ZBRA": [
        {
            "source_name": "Asset Intelligence & Tracking",
            "aliases": ["Asset Intelligence & Tracking", "AIT", "printing", "data capture", "RFID"],
            "products": ["barcode scanners", "mobile computers", "RFID readers", "label printers", "data capture devices"],
            "description": "Zebra AIT includes barcode scanning, mobile computing, RFID, and printing products for enterprise operations.",
        },
        {
            "source_name": "Enterprise Visibility & Mobility",
            "aliases": ["Enterprise Visibility & Mobility", "EVM", "mobile computing"],
            "products": ["enterprise mobile computers", "data capture software", "workflow visibility systems"],
            "description": "Zebra EVM provides enterprise mobile devices and visibility systems used in retail, warehouse, and field workflows.",
        },
    ],
    "VNT": [
        {
            "source_name": "Mobility Technologies and Diagnostics & Repair Technologies",
            "aliases": ["Mobility Technologies", "DRT", "payment", "fueling"],
            "products": ["fuel dispenser payment systems", "retail automation hardware", "diagnostics devices", "environmental sensing systems"],
            "description": "Vontier provides mobility, fueling, payment, diagnostics, and environmental technology hardware and software.",
        }
    ],
    "NATL": [
        {
            "source_name": "Self-Service Banking and Network",
            "aliases": ["Self-Service Banking", "Network", "ATM"],
            "products": ["ATMs", "cash recycler systems", "self-service banking terminals", "ATM software and services"],
            "description": "NCR Atleos focuses on ATMs, self-service banking terminals, and supporting network/software services.",
        }
    ],
    "DBD": [
        {
            "source_name": "Banking and Retail technology solutions",
            "aliases": ["Banking", "Retail", "self-service", "ATM", "POS"],
            "products": ["ATMs", "cash recyclers", "self-checkout systems", "point-of-sale terminals", "retail checkout software"],
            "description": "Diebold Nixdorf provides banking and retail self-service systems, ATMs, cash recyclers, and checkout hardware/software.",
        }
    ],
    "VYX": [
        {
            "source_name": "Retail, restaurants and digital banking platforms",
            "aliases": ["Retail", "Restaurants", "Digital Banking", "POS"],
            "products": ["point-of-sale systems", "self-checkout terminals", "kiosks", "restaurant ordering systems", "retail software platforms"],
            "description": "NCR Voyix provides POS, self-checkout, kiosk, and software systems for retail, restaurant, and banking customers.",
        }
    ],
    "DAKT": [
        {
            "source_name": "Commercial and live event display systems",
            "aliases": ["Commercial", "Live Events", "Transportation", "High School Park and Recreation"],
            "products": ["LED video displays", "scoreboards", "digital billboards", "message displays", "control systems"],
            "description": "Daktronics designs and manufactures LED displays, scoreboards, digital billboards, and related control systems.",
        }
    ],
    "CRCT": [
        {
            "source_name": "Connected machines, subscriptions and accessories",
            "aliases": ["Connected Machines", "Subscriptions", "Accessories"],
            "products": ["Cricut cutting machines", "heat presses", "materials", "design software subscriptions", "accessories"],
            "description": "Cricut sells connected cutting machines, heat presses, materials, accessories, and design subscriptions for creative workflows.",
        }
    ],
    "AZ": [
        {
            "source_name": "Smart carts and retail automation",
            "aliases": ["Cust2Mate", "smart cart", "retail"],
            "products": ["Cust2Mate smart carts", "self-checkout carts", "retail automation terminals"],
            "description": "A2Z Cust2Mate provides smart shopping carts and self-checkout retail automation hardware and software.",
        }
    ],
    "ALOT": [
        {
            "source_name": "Product Identification and Test & Measurement",
            "aliases": ["Product ID", "Product Identification", "Test & Measurement", "QuickLabel", "TrojanLabel", "AstroJet", "GetLabels"],
            "products": ["QuickLabel", "TrojanLabel", "AstroJet", "GetLabels", "labeling systems", "data acquisition recorders"],
            "description": "AstroNova sells specialty printing, labeling, and data acquisition products under brands such as QuickLabel and TrojanLabel.",
        }
    ],
    "YIBO": [
        {
            "source_name": "Toner cartridges and imaging supplies",
            "aliases": ["toner", "printer", "imaging", "cartridges"],
            "products": ["compatible toner cartridges", "printer consumables", "imaging supplies"],
            "description": "Planet Image sells compatible toner cartridges and other printer imaging supplies.",
        }
    ],
    "CREX": [
        {
            "source_name": "Digital signage solutions",
            "aliases": ["digital signage", "media players", "SaaS", "hardware"],
            "products": ["digital signage displays", "media players", "content management software", "interactive kiosks"],
            "description": "Creative Realities provides digital signage systems, media players, content software, and interactive display solutions.",
        }
    ],
    "TACT": [
        {
            "source_name": "POS automation and transaction printers",
            "aliases": ["POS automation", "transaction printers", "food service technology", "casino", "gaming", "labels"],
            "products": ["BOHA", "transaction printers", "kitchen automation terminals", "casino and lottery printers"],
            "description": "TransAct sells transaction printers and POS automation terminals for food service, casino, lottery, and other environments.",
        }
    ],
    "MSN": [
        {
            "source_name": "Consumer electronics and small office electronics",
            "aliases": ["consumer electronics", "audio", "microwave", "home products"],
            "products": ["consumer audio products", "small electronics", "home office electronics"],
            "description": "Emerson Radio is a consumer electronics company; fit to electronic office equipment requires manual validation.",
        }
    ],
    "SCKT": [
        {
            "source_name": "Data capture products",
            "aliases": ["barcode", "data capture", "scanner"],
            "products": ["barcode scanners", "mobile data capture devices", "DuraScan scanners", "SocketCam software"],
            "description": "Socket Mobile provides barcode scanners and mobile data capture products for retail, healthcare, and field applications.",
        }
    ],
    "BOXL": [
        {
            "source_name": "Interactive display and classroom technology",
            "aliases": ["interactive display", "classroom", "projector", "Mimio"],
            "products": ["interactive flat panel displays", "classroom projectors", "Mimio classroom technology", "digital signage displays"],
            "description": "Boxlight provides interactive display, classroom presentation, projector, and education technology hardware/software.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    enrich_payload_with_text_source_rules(payload)
    payload["map_id"] = "electronic_office_equipment_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Electronic Office Equipment",
    )
    shared_revenue.write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    shared_revenue.write_csv(
        REVENUE_PRODUCT_MAP_CSV_PATH,
        [shared_revenue.csv_row(record) for record in payload.get("company_records", [])],
        shared_revenue.CSV_FIELDS,
    )
    return payload


def enrich_payload_with_text_source_rules(payload: dict[str, Any]) -> None:
    """Attach ticker-level named products when table rows only expose generic labels."""
    for company_record in payload.get("company_records", []):
        if company_record.get("manual_override_status") == "applied":
            continue
        rules = TEXT_SOURCE_RULES.get(str(company_record.get("ticker", "")).upper(), [])
        if not rules:
            continue
        for source in company_record.get("top_revenue_sources", []):
            matched_rules = [rule for rule in rules if source_matches_rule(source, rule)]
            if not matched_rules and source_needs_rule_products(source):
                matched_rules = rules
            for rule in matched_rules:
                attach_rule_products(company_record, source, rule)


def source_matches_rule(source: dict[str, Any], rule: dict[str, Any]) -> bool:
    """Return whether a source row text matches a ticker-level product rule."""
    parts = [
        str(source.get("source_name", "")),
        str(source.get("review_note", "")),
        " ".join(str(item) for item in source.get("important_products", [])),
    ]
    for evidence in source.get("evidence", []):
        parts.append(str(evidence.get("matched_anchor", "")))
        parts.append(str(evidence.get("snippet", "")))
    haystack = " ".join(parts).lower()
    aliases = [rule.get("source_name", ""), *rule.get("aliases", [])]
    return any(str(alias).lower() in haystack for alias in aliases if alias)


def source_needs_rule_products(source: dict[str, Any]) -> bool:
    """Return whether a source has numeric value but only broad/generated product context."""
    products = [str(item) for item in source.get("important_products", []) if item]
    if not products:
        return True
    generic_markers = ("offerings", "devices offerings", "systems offerings", "hardware offerings")
    return all(any(marker in product.lower() for marker in generic_markers) for product in products)


def attach_rule_products(
    company_record: dict[str, Any],
    source: dict[str, Any],
    rule: dict[str, Any],
) -> None:
    """Append high-signal named products from a ticker rule to one source row."""
    existing = {normalize_key(product) for product in source.get("important_products", [])}
    source.setdefault("important_products", [])
    source.setdefault("important_product_records", [])
    for product in rule.get("products", []):
        if normalize_key(product) in existing:
            continue
        source["important_products"].append(product)
        source["important_product_records"].append(
            {
                "product_id": stable_product_id(company_record.get("ticker", ""), product),
                "product_name": product,
                "product_description": f"{product} is part of {rule.get('source_name', '')} for {company_record.get('company_name', '')}. {rule.get('description', '')}",
                "product_lane": company_record.get("product_lane", ""),
                "product_lane_label": company_record.get("product_lane_label", ""),
                "matched_terms": rule.get("aliases", []),
                "evidence": source.get("evidence", []),
            }
        )
        existing.add(normalize_key(product))
    note = source.get("review_note", "")
    enrichment_note = "Ticker-level product rule added named products from source-backed filing context."
    source["review_note"] = f"{note} {enrichment_note}".strip() if note else enrichment_note


def stable_product_id(ticker: str, product_name: str) -> str:
    """Build a stable product id for ticker-level enrichment products."""
    return f"{normalize_key(ticker)}_{normalize_key(product_name)}"


def normalize_key(value: Any) -> str:
    """Normalize values for ids and de-duplication."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Electronic Office Equipment files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = ELECTRONIC_OFFICE_EQUIPMENT_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = OFFICE_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = OFFICE_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = OFFICE_BAD_SOURCE_LABEL_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = OFFICE_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES
    shared_revenue.filter_electronic_candidates = filter_office_candidates


def filter_office_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Filter office-equipment revenue rows and rank disclosed amounts first."""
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
    """CLI entry point."""
    parse_args()
    payload = build_revenue_product_map()
    print("Electronic Office Equipment revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
