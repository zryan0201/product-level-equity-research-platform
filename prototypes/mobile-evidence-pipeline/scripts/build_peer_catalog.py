"""Build a source-backed peer company and product catalog."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import (
    PEER_FETCH_CACHE_DIR,
    PEER_PUBLIC_COMPANY_AUDIT_PATH,
    PEER_RECORDS_PATH,
    PEER_SEED_REGISTRY_PATH,
    PEER_SOURCE_INVENTORY_PATH,
    PEERS_PROCESSED_DIR,
)
from scripts.public_company_filters import (
    explain_public_company_ineligibility,
    split_public_company_records,
)
from scripts.keyword_matching import keyword_matches
from scripts.schemas import PEER_COMPANY_SCHEMA, PRODUCT_SCHEMA, validate_record, validate_records
from scripts.source_fetcher import annotate_source_inventory, fetch_all_sources
from scripts.utils_io import load_json, write_json

FOCUS_KEYWORDS = {
    "optical networking": [
        "optical network",
        "optical networks",
        "transport network",
        "coherent optics",
        "coherent optical",
    ],
    "coherent optics": [
        "coherent optics",
        "coherent optical",
        "pluggable",
        "optical engine",
        "pse-6s",
        "ice-x",
    ],
    "routing": [
        "router",
        "routers",
        "routing",
        "wan traffic",
        "edge routing",
    ],
    "switching": [
        "switching",
        "switch",
    ],
    "network automation": [
        "automation",
        "orchestration",
        "lifecycle management",
        "multi-domain",
        "operations",
    ],
    "optical components": [
        "photonic",
        "optical and photonic",
        "optical components",
        "laser",
        "co-packaged optics",
    ],
    "cloud networking": [
        "cloud",
        "data center",
        "webscaler",
        "ai",
    ],
}

DEPLOYMENT_CONTEXT_KEYWORDS = {
    "metro": ["metro"],
    "long haul": ["long haul"],
    "submarine": ["submarine"],
    "datacenter interconnect": ["datacenter interconnect", "data center interconnect", "dci"],
    "wide area networking": ["wan", "wide area"],
    "service provider networks": ["service provider", "communications service provider", "csp"],
    "cloud and AI infrastructure": ["cloud", "ai workload", "ai-driven"],
    "multi-vendor operations": ["multi-vendor", "multi domain", "multi-domain"],
}

TECHNOLOGY_TAG_KEYWORDS = {
    "coherent optics": ["coherent optics", "coherent optical"],
    "optical transport": ["transport network", "optical transport"],
    "pluggable optics": ["pluggable", "transceiver"],
    "routing": ["router", "routing"],
    "switching": ["switching", "switch"],
    "orchestration": ["orchestration"],
    "automation software": ["automation", "software"],
    "photonics": ["photonic", "optical engine", "laser"],
}

USE_CASE_KEYWORDS = {
    "capacity expansion": ["capacity", "scale"],
    "datacenter interconnect": ["datacenter interconnect", "data center interconnect", "dci"],
    "wan scaling": ["wan traffic", "wide area"],
    "service automation": ["service activation", "orchestration", "lifecycle management"],
    "network transformation": ["transform", "modernize", "evolve"],
    "AI-driven networking": ["ai", "ai-driven"],
}


def build_peer_catalog(
    *,
    refresh: bool = False,
    fail_fast: bool = False,
    verify_public_listings: bool = True,
) -> list[dict[str, Any]]:
    """Build the aggregate peer record catalog."""
    peer_registry = load_json(PEER_SEED_REGISTRY_PATH)
    eligible_peer_registry, excluded_peer_registry = split_public_company_records(
        peer_registry,
        verify_with_sec=verify_public_listings,
        refresh=refresh,
    )
    if not eligible_peer_registry:
        raise ValueError("Peer registry contains no currently listed public companies.")

    source_inventory = build_source_inventory(eligible_peer_registry)
    source_documents = fetch_all_sources(
        source_inventory,
        cache_dir=PEER_FETCH_CACHE_DIR,
        refresh=refresh,
        fail_fast=fail_fast,
    )
    write_json(PEER_SOURCE_INVENTORY_PATH, annotate_source_inventory(source_inventory, source_documents))

    peer_records = []
    for peer_config in eligible_peer_registry:
        peer_record = build_peer_record(peer_config, source_documents)
        validate_record(peer_record, PEER_COMPANY_SCHEMA, schema_name=peer_config["company_id"])
        validate_records(
            peer_record["products"],
            PRODUCT_SCHEMA,
            collection_name=f"{peer_config['company_id']}.products",
        )
        peer_records.append(peer_record)
        peer_output_path = PEERS_PROCESSED_DIR / f"{peer_config['company_id']}_peer_record.json"
        write_json(peer_output_path, peer_record)

    write_json(PEER_RECORDS_PATH, peer_records)
    write_json(
        PEER_PUBLIC_COMPANY_AUDIT_PATH,
        {
            "verification_enabled": verify_public_listings,
            "comparable_universe_rule": "Only currently listed public companies are eligible.",
            "eligible_companies": [
                {
                    "company_id": peer["company_id"],
                    "name": peer["name"],
                    "ticker": peer["ticker"],
                    "exchange": peer["exchange"],
                    "company_status": peer.get("company_status", ""),
                    "public_company_verification": peer.get("public_company_verification", {}),
                }
                for peer in eligible_peer_registry
            ],
            "excluded_companies": excluded_peer_registry,
        },
    )
    if excluded_peer_registry:
        excluded_labels = ", ".join(
            item["name"] or item["company_id"] for item in excluded_peer_registry
        )
        print(
            "Skipped non-comparable peer candidates that are not currently listed public companies:",
            excluded_labels,
        )
    return peer_records


def build_source_inventory(peer_registry: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten peer source entries into one fetchable inventory."""
    inventory: list[dict[str, Any]] = []
    for peer in peer_registry:
        for source in peer.get("sources", []):
            inventory.append(source)
    return inventory


def build_peer_record(
    peer_config: dict[str, Any],
    source_documents: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build one peer-company record."""
    ineligibility_reasons = explain_public_company_ineligibility(peer_config)
    if ineligibility_reasons:
        raise ValueError(
            f"{peer_config.get('company_id', 'peer')} is not eligible for the comparable universe: "
            + ", ".join(ineligibility_reasons)
        )

    company_description = _resolve_company_description(peer_config, source_documents)

    peer_company = {
        "company_id": peer_config["company_id"],
        "name": peer_config["name"],
        "ticker": peer_config["ticker"],
        "exchange": peer_config["exchange"],
        "description": company_description,
        "primary_market_focus": _merge_unique(
            peer_config.get("primary_market_focus_hints", []),
            classify_keywords(company_description, FOCUS_KEYWORDS),
        ),
        "sources": peer_config["company_source_ids"],
        "company_total_revenue": None,
        "company_status": peer_config.get("company_status", "active"),
        "public_company_verification": peer_config.get("public_company_verification", {}),
    }

    products = []
    for product_config in peer_config["products"]:
        products.append(build_peer_product(product_config, source_documents))

    return {
        "peer_company": peer_company,
        "products": products,
    }


def build_peer_product(
    product_config: dict[str, Any],
    source_documents: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build one normalized peer product record."""
    description = _resolve_product_description(product_config, source_documents)

    return {
        "product_id": product_config["product_id"],
        "product_name": product_config["product_name"],
        "product_family": product_config["product_family"],
        "segment_id": product_config["segment_id"],
        "description": description,
        "deployment_context": _merge_unique(
            product_config.get("deployment_context_hints", []),
            classify_keywords(description, DEPLOYMENT_CONTEXT_KEYWORDS),
        ),
        "technology_tags": _merge_unique(
            product_config.get("technology_tag_hints", []),
            classify_keywords(description, TECHNOLOGY_TAG_KEYWORDS),
        ),
        "customer_use_cases": _merge_unique(
            product_config.get("use_case_hints", []),
            classify_keywords(description, USE_CASE_KEYWORDS),
        ),
        "importance_note": product_config["importance_note"],
        "sources": sorted(product_config["source_ids"], key=lambda source_id: source_id not in source_documents),
    }


def _resolve_company_description(
    peer_config: dict[str, Any],
    source_documents: dict[str, dict[str, Any]],
) -> str:
    if peer_config.get("prefer_fallback_description", False):
        return peer_config["description_fallback"]

    for source_id in peer_config["company_source_ids"]:
        document = source_documents.get(source_id, {})
        for key in ("meta_description", "product_description", "title"):
            value = document.get(key, "")
            cleaned = " ".join(str(value).split()).strip()
            if cleaned:
                return cleaned
    return peer_config["description_fallback"]


def _resolve_product_description(
    product_config: dict[str, Any],
    source_documents: dict[str, dict[str, Any]],
) -> str:
    if product_config.get("prefer_fallback_description", False):
        return product_config["description_fallback"]

    for source_id in product_config["source_ids"]:
        document = source_documents.get(source_id, {})
        for key in ("product_description", "meta_description", "title"):
            value = document.get(key, "")
            cleaned = " ".join(str(value).split()).strip()
            if cleaned:
                return cleaned
    return product_config["description_fallback"]

def classify_keywords(text: str, mapping: dict[str, list[str]]) -> list[str]:
    """Map raw source text into normalized labels using keyword rules."""
    normalized_text = text.lower()
    labels = []
    for label, keywords in mapping.items():
        if any(keyword_matches(normalized_text, keyword) for keyword in keywords):
            labels.append(label)
    return labels


def _merge_unique(*groups: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for group in groups:
        for item in group:
            cleaned = " ".join(str(item).split()).strip()
            if not cleaned or cleaned.casefold() in seen:
                continue
            seen.add(cleaned.casefold())
            merged.append(cleaned)
    return merged


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-fetch and overwrite cached peer source documents.",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Abort immediately if any peer source fetch fails.",
    )
    parser.add_argument(
        "--skip-sec-public-check",
        action="store_true",
        help="Skip SEC ticker-exchange verification. Intended only for offline development.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    peer_records = build_peer_catalog(
        refresh=args.refresh,
        fail_fast=args.fail_fast,
        verify_public_listings=not args.skip_sec_public_check,
    )
    print("Wrote peer catalog outputs:")
    print("-", PEER_RECORDS_PATH)
    print("-", PEER_SOURCE_INVENTORY_PATH)
    print("-", PEER_PUBLIC_COMPANY_AUDIT_PATH)
    print("Peer count:", len(peer_records))
    print("Product count:", sum(len(record["products"]) for record in peer_records))


if __name__ == "__main__":
    main()
