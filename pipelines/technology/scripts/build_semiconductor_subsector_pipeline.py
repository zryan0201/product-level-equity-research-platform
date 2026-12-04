"""Build the first ICB Technology subsector pipeline for Semiconductors."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_technology_company_mappings import (
    MASTER_COMPANY_UNIVERSE_PATH,
    write_company_mappings,
)
from icb_technology_taxonomy import BASE_DIR

SEMICONDUCTOR_SUBSECTOR_CODE = "10102010"
SEMICONDUCTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102010_semiconductors"
)
PIPELINE_CONFIG_PATH = SEMICONDUCTOR_DIR / "pipeline_config.json"
OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
REVIEW_DIR = SEMICONDUCTOR_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "semiconductors_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "semiconductors_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "semiconductors_review_queue.json"
SEC_FILING_INVENTORY_PATH = SEMICONDUCTOR_DIR / "inputs" / "sec_filing_inventory.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10102010_semiconductors_pipeline.json"
)

LANE_DEFINITIONS = {
    "processors_and_accelerators": {
        "label": "Processors and Accelerators",
        "description": "CPUs, GPUs, AI accelerators, processor IP, and related compute chips.",
        "technology_tags": ["processors", "accelerators", "cpus", "gpus", "ai_chips", "semiconductors"],
        "deployment_context": ["data centers", "pcs", "edge devices", "mobile devices"],
        "customer_use_cases": ["compute acceleration", "AI workloads", "general-purpose processing"],
    },
    "memory_and_storage_semiconductors": {
        "label": "Memory and Storage Semiconductors",
        "description": "DRAM, NAND, memory, and semiconductor storage products.",
        "technology_tags": ["memory", "dram", "nand", "storage", "semiconductors"],
        "deployment_context": ["data centers", "client devices", "enterprise storage"],
        "customer_use_cases": ["data storage", "memory capacity", "high-bandwidth memory"],
    },
    "foundry_and_manufacturing_services": {
        "label": "Foundry and Manufacturing Services",
        "description": "Wafer fabrication, foundry, outsourced assembly, packaging, and test services.",
        "technology_tags": ["foundry", "wafer_fabrication", "packaging", "test_services", "semiconductors"],
        "deployment_context": ["fabless chip companies", "semiconductor supply chain"],
        "customer_use_cases": ["chip manufacturing", "outsourced assembly and test", "process-node scaling"],
    },
    "analog_mixed_signal_power": {
        "label": "Analog, Mixed-Signal and Power Semiconductors",
        "description": "Analog, embedded, mixed-signal, RF, sensor, and power management semiconductors.",
        "technology_tags": ["analog", "mixed_signal", "power_management", "sensors", "semiconductors"],
        "deployment_context": ["industrial", "automotive", "consumer devices", "communications"],
        "customer_use_cases": ["signal processing", "power conversion", "embedded control"],
    },
    "connectivity_rf_optical_semiconductors": {
        "label": "Connectivity, RF and Optical Semiconductors",
        "description": "Networking, broadband, RF, optical, connectivity, and communications chips.",
        "technology_tags": ["connectivity", "rf", "optical", "networking_chips", "semiconductors"],
        "deployment_context": ["data centers", "telecommunications", "wireless", "broadband"],
        "customer_use_cases": ["network connectivity", "optical interconnect", "wireless communications"],
    },
    "semiconductor_manufacturing_equipment": {
        "label": "Semiconductor Manufacturing Equipment and Test",
        "description": "Lithography, process tools, inspection, metrology, test, and manufacturing subsystems.",
        "technology_tags": ["capital_equipment", "process_tools", "inspection", "metrology", "test"],
        "deployment_context": ["semiconductor fabs", "advanced packaging", "test labs"],
        "customer_use_cases": ["wafer processing", "yield improvement", "semiconductor test"],
    },
    "eda_and_semiconductor_ip": {
        "label": "EDA and Semiconductor IP",
        "description": "Semiconductor design automation software, verification, simulation, and chip IP.",
        "technology_tags": ["eda", "semiconductor_ip", "design_automation", "verification", "software"],
        "deployment_context": ["chip design teams", "fabless semiconductor companies"],
        "customer_use_cases": ["chip design", "verification", "IP licensing"],
    },
    "semiconductor_products_integrated_chips": {
        "label": "Semiconductor Products and Integrated Chips",
        "description": "General semiconductor and integrated-chip products pending more granular source extraction.",
        "technology_tags": ["semiconductors", "integrated_chips"],
        "deployment_context": ["technology hardware", "industrial and commercial systems"],
        "customer_use_cases": ["electronic system enablement"],
    },
    "ai_blockchain_infrastructure_software": {
        "label": "AI and Blockchain Infrastructure Software",
        "description": "Software platforms and programmable infrastructure for AI-enabled systems, distributed ledger technology, tokenization, and digital-asset workflows.",
        "technology_tags": ["artificial_intelligence", "blockchain", "distributed_ledger_technology", "software_platforms"],
        "deployment_context": ["enterprise software", "capital markets infrastructure", "AI-enabled commercial systems"],
        "customer_use_cases": ["RWA tokenization", "programmable infrastructure", "AI system orchestration"],
    },
}

TICKER_LANE_OVERRIDES = {
    "NVDA": "processors_and_accelerators",
    "AMD": "processors_and_accelerators",
    "INTC": "processors_and_accelerators",
    "QCOM": "processors_and_accelerators",
    "ARM": "eda_and_semiconductor_ip",
    "LSCC": "processors_and_accelerators",
    "ALAB": "connectivity_rf_optical_semiconductors",
    "MU": "memory_and_storage_semiconductors",
    "SNDK": "memory_and_storage_semiconductors",
    "TSM": "foundry_and_manufacturing_services",
    "GFS": "foundry_and_manufacturing_services",
    "UMC": "foundry_and_manufacturing_services",
    "TSEM": "foundry_and_manufacturing_services",
    "ASX": "foundry_and_manufacturing_services",
    "AMKR": "foundry_and_manufacturing_services",
    "AVGO": "connectivity_rf_optical_semiconductors",
    "MRVL": "connectivity_rf_optical_semiconductors",
    "CRDO": "connectivity_rf_optical_semiconductors",
    "MTSI": "connectivity_rf_optical_semiconductors",
    "SWKS": "connectivity_rf_optical_semiconductors",
    "SMTC": "connectivity_rf_optical_semiconductors",
    "DIOD": "analog_mixed_signal_power",
    "TXN": "analog_mixed_signal_power",
    "ADI": "analog_mixed_signal_power",
    "MCHP": "analog_mixed_signal_power",
    "MPWR": "analog_mixed_signal_power",
    "NXPI": "analog_mixed_signal_power",
    "ON": "analog_mixed_signal_power",
    "STM": "analog_mixed_signal_power",
    "ALGM": "analog_mixed_signal_power",
    "POWI": "analog_mixed_signal_power",
    "AOSL": "analog_mixed_signal_power",
    "ASML": "semiconductor_manufacturing_equipment",
    "LRCX": "semiconductor_manufacturing_equipment",
    "AMAT": "semiconductor_manufacturing_equipment",
    "KLAC": "semiconductor_manufacturing_equipment",
    "TER": "semiconductor_manufacturing_equipment",
    "MKSI": "semiconductor_manufacturing_equipment",
    "NVMI": "semiconductor_manufacturing_equipment",
    "ONTO": "semiconductor_manufacturing_equipment",
    "FORM": "semiconductor_manufacturing_equipment",
    "ACLS": "semiconductor_manufacturing_equipment",
    "UCTT": "semiconductor_manufacturing_equipment",
    "VECO": "semiconductor_manufacturing_equipment",
    "AEHR": "semiconductor_manufacturing_equipment",
    "COHU": "semiconductor_manufacturing_equipment",
    "KEYS": "semiconductor_manufacturing_equipment",
    "CDNS": "eda_and_semiconductor_ip",
    "SNPS": "eda_and_semiconductor_ip",
    "ANSS": "eda_and_semiconductor_ip",
    "AIXC": "ai_blockchain_infrastructure_software",
}

KEYWORD_LANE_RULES = [
    ("eda_and_semiconductor_ip", ["cadence", "synopsys", "semiconductor ip", "design systems", "rambus"]),
    ("semiconductor_manufacturing_equipment", ["lam research", "applied materials", "kla ", "teradyne", "test systems", "instruments", "metrology", "veeco", "axcelis"]),
    ("foundry_and_manufacturing_services", ["foundry", "semiconductor manufacturing", "microelectronics", "tower semiconductor", "ase technology", "amkor"]),
    ("memory_and_storage_semiconductors", ["micron", "memory", "sandisk", "storage"]),
    ("connectivity_rf_optical_semiconductors", ["broadcom", "marvell", "credo", "macom", "skyworks", "semtech", "lumentum", "coherent", "optoelectronics"]),
    ("analog_mixed_signal_power", ["analog", "microchip", "monolithic power", "power integrations", "on semiconductor", "diodes", "allegro"]),
    ("processors_and_accelerators", ["nvidia", "advanced micro devices", "intel", "qualcomm", "lattice", "processor", "accelerator"]),
]


def build_semiconductor_pipeline() -> dict[str, Any]:
    """Build and write the semiconductor subsector pipeline payload."""
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == SEMICONDUCTOR_SUBSECTOR_CODE
    ]
    adjacent_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] != SEMICONDUCTOR_SUBSECTOR_CODE
        and company["product_lane"] in {"eda_and_semiconductor_ip", "semiconductor_manufacturing_equipment", "connectivity_rf_optical_semiconductors"}
    ]

    official_filings_by_ticker = load_official_filings_by_ticker()

    company_profiles = [
        build_company_profile(company, "primary_subsector", official_filings_by_ticker)
        for company in primary_companies
    ]
    company_profiles.extend(
        build_company_profile(company, "adjacent_product_service_candidate", official_filings_by_ticker)
        for company in adjacent_companies
    )
    segments = [build_segment(profile) for profile in company_profiles]
    products = [build_product(profile) for profile in company_profiles]
    product_tags = build_product_tags(products)
    comparison_records = build_comparison_records(products)
    ranked_companies = build_ranked_companies(company_profiles, comparison_records)
    review_queue = build_review_queue(company_profiles, products, comparison_records)
    evidence_index = build_evidence_index()

    payload = {
        "pipeline_id": pipeline_config["pipeline_id"],
        "status": "generated_for_review",
        "taxonomy_record": pipeline_config["subsector"],
        "company_universe": {
            "source_company_count": len(company_universe),
            "primary_subsector_company_count": len(primary_companies),
            "adjacent_product_service_candidate_count": len(adjacent_companies),
            "primary_subsector_companies": [
                summarize_company(company)
                for company in sorted(primary_companies, key=company_sort_key)
            ],
            "adjacent_product_service_candidates": [
                summarize_company(company)
                for company in sorted(adjacent_companies, key=company_sort_key)
            ],
            "comparable_policy": "Comparable companies do not have to come from the same sector. The pipeline first matches product/service lanes, then labels whether each match is same-subsector, same-sector cross-subsector, or cross-sector.",
        },
        "source_inventory": build_source_inventory(official_filings_by_ticker),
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
            "current_stage": "CSV-classification seed and product-lane inference, enriched with cached official SEC filings where available.",
            "matching_rule": "Product/service lane similarity is the gating criterion; ICB sector/subsector distance is metadata, not a hard exclusion.",
        },
    }

    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach product/service lane metadata to a company seed."""
    lane = infer_product_lane(company)
    lane_definition = LANE_DEFINITIONS[lane]
    enriched = dict(company)
    enriched["product_lane"] = lane
    enriched["product_lane_label"] = lane_definition["label"]
    enriched["technology_tags"] = lane_definition["technology_tags"]
    enriched["deployment_context"] = lane_definition["deployment_context"]
    enriched["customer_use_cases"] = lane_definition["customer_use_cases"]
    return enriched


def infer_product_lane(company: dict[str, Any]) -> str:
    """Infer a first-pass product/service lane from ticker and company name."""
    ticker = company["ticker"].upper()
    if ticker in TICKER_LANE_OVERRIDES:
        return TICKER_LANE_OVERRIDES[ticker]

    blob = f"{company['company_name']} {company['notes']}".lower()
    for lane, keywords in KEYWORD_LANE_RULES:
        if any(keyword in blob for keyword in keywords):
            return lane

    if company["icb"]["subsector_code"] == SEMICONDUCTOR_SUBSECTOR_CODE:
        return "semiconductor_products_integrated_chips"
    if company["icb"]["subsector_code"] == "10102020":
        return "semiconductor_manufacturing_equipment"
    return "semiconductor_products_integrated_chips"


def build_company_profile(
    company: dict[str, Any],
    comparison_scope: str,
    official_filings_by_ticker: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build one Ciena-style company profile seed."""
    sec_record = official_filings_by_ticker.get(company["ticker"], {})
    filing_source_ids = [
        filing["source_id"]
        for filing in sec_record.get("filings", [])
        if filing.get("source_id")
    ]
    return {
        "company_id": company["company_id"],
        "name": company["company_name"],
        "ticker": company["ticker"],
        "rank": company["rank"],
        "market_cap_display": company["market_cap_display"],
        "market_cap_usd_approx": company["market_cap_usd_approx"],
        "icb_sector_code": company["icb"]["sector_code"],
        "icb_sector_label": company["icb"]["sector_label"],
        "icb_subsector_code": company["icb"]["subsector_code"],
        "icb_subsector_label": company["icb"]["subsector_label"],
        "comparison_scope": comparison_scope,
        "product_lane": company["product_lane"],
        "product_lane_label": company["product_lane_label"],
        "description": (
            f"{company['company_name']} is included as a {comparison_scope.replace('_', ' ')} "
            f"for the {company['product_lane_label']} lane based on the user-classified ICB company universe."
        ),
        "official_filing_summary": build_official_filing_summary(sec_record),
        "official_filings": [
            {
                "source_id": filing["source_id"],
                "form_type": filing["form_type"],
                "filing_date": filing["filing_date"],
                "report_date": filing.get("report_date", ""),
                "filing_url": filing["filing_url"],
                "local_text_path": filing.get("local_text_path", ""),
            }
            for filing in sec_record.get("filings", [])
        ],
        "sources": ["src_user_classified_technology_csv", *filing_source_ids],
    }


def build_segment(profile: dict[str, Any]) -> dict[str, Any]:
    """Build a first-pass segment from the inferred product/service lane."""
    lane = LANE_DEFINITIONS[profile["product_lane"]]
    return {
        "segment_id": f"{profile['company_id']}_{profile['product_lane']}",
        "company_id": profile["company_id"],
        "segment_name": lane["label"],
        "description": lane["description"],
        "revenue": None,
        "revenue_percent": None,
        "sources": ["src_user_classified_technology_csv"],
    }


def build_product(profile: dict[str, Any]) -> dict[str, Any]:
    """Build a first-pass product family record."""
    lane = LANE_DEFINITIONS[profile["product_lane"]]
    filing_source_ids = [
        filing["source_id"]
        for filing in profile.get("official_filings", [])
        if filing.get("source_id")
    ]
    return {
        "product_id": f"{profile['company_id']}_{profile['product_lane']}",
        "company_id": profile["company_id"],
        "company_name": profile["name"],
        "ticker": profile["ticker"],
        "rank": profile["rank"],
        "market_cap_usd_approx": profile["market_cap_usd_approx"],
        "product_name": f"{profile['name']} - {lane['label']}",
        "product_family": lane["label"],
        "product_lane": profile["product_lane"],
        "segment_id": f"{profile['company_id']}_{profile['product_lane']}",
        "description": lane["description"],
        "deployment_context": lane["deployment_context"],
        "technology_tags": lane["technology_tags"],
        "customer_use_cases": lane["customer_use_cases"],
        "importance_note": "First-pass product/service family inferred from the classified company universe; official product sources still need extraction.",
        "comparison_scope": profile["comparison_scope"],
        "icb_sector_code": profile["icb_sector_code"],
        "icb_subsector_code": profile["icb_subsector_code"],
        "sources": ["src_user_classified_technology_csv", *filing_source_ids],
    }


def build_product_tags(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten product tags for filtering and matching."""
    tags = []
    for product in products:
        for tag in product["technology_tags"]:
            tags.append(
                {
                    "company_id": product["company_id"],
                    "product_id": product["product_id"],
                    "product_lane": product["product_lane"],
                    "tag_type": "technology",
                    "tag": tag,
                }
            )
        for context in product["deployment_context"]:
            tags.append(
                {
                    "company_id": product["company_id"],
                    "product_id": product["product_id"],
                    "product_lane": product["product_lane"],
                    "tag_type": "deployment_context",
                    "tag": context,
                }
            )
    return tags


def build_comparison_records(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create product/service-level comparable candidates."""
    primary_products = [
        product for product in products if product["comparison_scope"] == "primary_subsector"
    ]
    comparisons = []
    for anchor in sorted(primary_products, key=product_sort_key):
        candidates = [
            candidate
            for candidate in products
            if candidate["company_id"] != anchor["company_id"]
            and candidate["product_lane"] == anchor["product_lane"]
        ]
        candidates = sorted(candidates, key=product_sort_key)[:5]
        for peer in candidates:
            comparisons.append(build_comparison_record(anchor, peer))
    return comparisons


def build_comparison_record(anchor: dict[str, Any], peer: dict[str, Any]) -> dict[str, Any]:
    """Build one comparison record."""
    taxonomy_distance = classify_taxonomy_distance(anchor, peer)
    confidence_score = score_comparison(anchor, peer, taxonomy_distance)
    return {
        "comparison_id": f"cmp_{anchor['company_id']}_{peer['company_id']}_{anchor['product_lane']}",
        "anchor_company_id": anchor["company_id"],
        "anchor_company_name": anchor["company_name"],
        "anchor_product_id": anchor["product_id"],
        "peer_company_id": peer["company_id"],
        "peer_company_name": peer["company_name"],
        "peer_product_id": peer["product_id"],
        "status": "candidate_for_review",
        "match_type": "product_service_lane",
        "confidence_label": confidence_label(confidence_score),
        "confidence_score": confidence_score,
        "product_lane": anchor["product_lane"],
        "product_lane_label": anchor["product_family"],
        "taxonomy_distance": taxonomy_distance,
        "same_icb_sector": anchor["icb_sector_code"] == peer["icb_sector_code"],
        "same_icb_subsector": anchor["icb_subsector_code"] == peer["icb_subsector_code"],
        "anchor_icb_subsector_code": anchor["icb_subsector_code"],
        "peer_icb_subsector_code": peer["icb_subsector_code"],
        "rationale": [
            f"Both companies map to the {anchor['product_family']} product/service lane.",
            "ICB sector/subsector distance is retained as metadata rather than used as a hard exclusion.",
        ],
        "evidence": [
            {
                "source_id": "src_user_classified_technology_csv",
                "claim": "Company universe and ICB subsector labels come from the user-classified Technology CSV.",
            }
        ],
        "analyst_note": "First-pass comparable candidate. Official product-level source extraction should confirm the product/service overlap.",
    }


def classify_taxonomy_distance(anchor: dict[str, Any], peer: dict[str, Any]) -> str:
    """Classify how far apart two products are in the taxonomy."""
    if anchor["icb_subsector_code"] == peer["icb_subsector_code"]:
        return "same_subsector"
    if anchor["icb_sector_code"] == peer["icb_sector_code"]:
        return "same_sector_cross_subsector"
    return "cross_sector_product_service_match"


def score_comparison(anchor: dict[str, Any], peer: dict[str, Any], taxonomy_distance: str) -> float:
    """Score a comparable candidate from lane similarity and taxonomy distance."""
    base = 0.78
    if taxonomy_distance == "same_sector_cross_subsector":
        base = 0.70
    elif taxonomy_distance == "cross_sector_product_service_match":
        base = 0.66

    anchor_rank = extract_rank(anchor)
    peer_rank = extract_rank(peer)
    if anchor_rank and peer_rank:
        rank_gap = abs(math.log(anchor_rank + 1) - math.log(peer_rank + 1))
        base += max(0.0, 0.06 - rank_gap * 0.015)
    return round(min(base, 0.86), 2)


def build_ranked_companies(
    company_profiles: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build company-level ranking summary from comparison records."""
    comparison_counts: dict[str, int] = {}
    average_scores: dict[str, list[float]] = {}
    for comparison in comparisons:
        for role in ("anchor", "peer"):
            company_id = comparison[f"{role}_company_id"]
            comparison_counts[company_id] = comparison_counts.get(company_id, 0) + 1
            average_scores.setdefault(company_id, []).append(comparison["confidence_score"])

    ranked = []
    for profile in company_profiles:
        scores = average_scores.get(profile["company_id"], [])
        ranked.append(
            {
                "company_id": profile["company_id"],
                "company_name": profile["name"],
                "ticker": profile["ticker"],
                "comparison_scope": profile["comparison_scope"],
                "product_lane": profile["product_lane"],
                "product_lane_label": profile["product_lane_label"],
                "comparison_count": comparison_counts.get(profile["company_id"], 0),
                "average_confidence_score": round(sum(scores) / len(scores), 2) if scores else None,
                "market_cap_usd_approx": profile["market_cap_usd_approx"],
            }
        )
    return sorted(
        ranked,
        key=lambda item: (
            -(item["comparison_count"] or 0),
            -(item["average_confidence_score"] or 0),
            -(item["market_cap_usd_approx"] or 0),
        ),
    )


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build the analyst review queue."""
    items = []
    for profile in company_profiles:
        if profile["comparison_scope"] == "adjacent_product_service_candidate":
            items.append(
                {
                    "review_id": f"review_adjacent_{profile['company_id']}",
                    "review_type": "adjacent_comparable_candidate",
                    "priority": "medium",
                    "company_id": profile["company_id"],
                    "company_name": profile["name"],
                    "ticker": profile["ticker"],
                    "reason": "Company is outside the semiconductor subsector but shares a semiconductor-relevant product/service lane.",
                }
            )
    for product in products:
        items.append(
            {
                "review_id": f"review_product_source_{product['product_id']}",
                "review_type": "product_source_validation",
                "priority": "medium" if product["comparison_scope"] == "primary_subsector" else "low",
                "company_id": product["company_id"],
                "company_name": product["company_name"],
                "product_id": product["product_id"],
                "reason": "Product family is inferred from CSV classification and heuristics; official product/filing sources should confirm it.",
            }
        )
    for comparison in comparisons:
        if comparison["taxonomy_distance"] != "same_subsector":
            items.append(
                {
                    "review_id": f"review_comparison_{comparison['comparison_id']}",
                    "review_type": "cross_taxonomy_comparable",
                    "priority": "medium",
                    "comparison_id": comparison["comparison_id"],
                    "reason": "Comparable candidate crosses ICB boundaries but is retained because product/service lane matches.",
                }
            )
    return items


def build_source_inventory(official_filings_by_ticker: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Build source inventory entries for this first-pass pipeline."""
    sources = [
        {
            "source_id": "src_user_classified_technology_csv",
            "source_type": "classified_company_universe",
            "title": "User-classified US technology company universe by ICB sector/subsector",
            "path": "technology/us_technology_sector_companies_icb_classified_2cols.csv",
        },
        {
            "source_id": "src_icb_technology_v5_taxonomy",
            "source_type": "taxonomy_standard",
            "title": "ICB Technology taxonomy v5.0 March 2026 seed",
            "path": "data/taxonomy/icb_technology_v5_2026.json",
        },
    ]
    for record in official_filings_by_ticker.values():
        for filing in record.get("filings", []):
            sources.append(
                {
                    "source_id": filing["source_id"],
                    "source_type": "sec_filing",
                    "title": f"{record.get('company_name', filing.get('ticker', ''))} {filing['form_type']} filed {filing['filing_date']}",
                    "ticker": filing.get("ticker", record.get("ticker", "")),
                    "form_type": filing["form_type"],
                    "filing_date": filing["filing_date"],
                    "report_date": filing.get("report_date", ""),
                    "url": filing["filing_url"],
                    "local_raw_path": filing.get("local_raw_path", ""),
                    "local_text_path": filing.get("local_text_path", ""),
                }
            )
    return sources


def build_evidence_index() -> list[dict[str, Any]]:
    """Build evidence index records."""
    return [
        {
            "source_id": "src_user_classified_technology_csv",
            "claim_types": ["company_universe", "market_cap_rank", "icb_classification"],
            "confidence_note": "User-supplied classified seed file. Official company/product sources still need extraction for product-level claims.",
        },
        {
            "source_id": "src_icb_technology_v5_taxonomy",
            "claim_types": ["taxonomy_definition", "scope_rule"],
            "confidence_note": "Project-standard ICB v5.0 Technology taxonomy file.",
        },
        {
            "source_id": "src_cached_sec_filings",
            "claim_types": ["company_profile", "segment_context", "product_context", "risk_factor_context"],
            "confidence_note": "Official SEC filing cache is used when local 10-K/10-Q/20-F/6-K documents are available. Product-level claims still require extraction from the cached text.",
        },
    ]


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for the semiconductor subsector."""
    return {
        "app_kind": "technology_subsector_dashboard",
        "pipeline_id": payload["pipeline_id"],
        "status": payload["status"],
        "taxonomy_record": payload["taxonomy_record"],
        "company_counts": {
            "primary_subsector": payload["company_universe"]["primary_subsector_company_count"],
            "adjacent_candidates": payload["company_universe"]["adjacent_product_service_candidate_count"],
        },
        "lane_summary": summarize_lanes(payload["products"]),
        "top_ranked_companies": payload["ranked_companies"][:25],
        "top_comparisons": payload["comparison_records"][:50],
        "review_queue_count": len(payload["review_queue"]),
        "official_filing_coverage": summarize_official_filing_coverage(payload["company_profiles"]),
        "comparable_policy": payload["company_universe"]["comparable_policy"],
    }


def summarize_lanes(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize product/service lane coverage."""
    counts: dict[str, dict[str, Any]] = {}
    for product in products:
        lane = product["product_lane"]
        bucket = counts.setdefault(
            lane,
            {
                "product_lane": lane,
                "product_lane_label": product["product_family"],
                "primary_company_count": 0,
                "adjacent_candidate_count": 0,
            },
        )
        if product["comparison_scope"] == "primary_subsector":
            bucket["primary_company_count"] += 1
        else:
            bucket["adjacent_candidate_count"] += 1
    return sorted(
        counts.values(),
        key=lambda item: (-(item["primary_company_count"] + item["adjacent_candidate_count"]), item["product_lane"]),
    )


def summarize_company(company: dict[str, Any]) -> dict[str, Any]:
    """Return compact company fields for universe lists."""
    return {
        "rank": company["rank"],
        "company_id": company["company_id"],
        "ticker": company["ticker"],
        "company_name": company["company_name"],
        "market_cap_display": company["market_cap_display"],
        "market_cap_usd_approx": company["market_cap_usd_approx"],
        "icb_sector_code": company["icb"]["sector_code"],
        "icb_sector_label": company["icb"]["sector_label"],
        "icb_subsector_code": company["icb"]["subsector_code"],
        "icb_subsector_label": company["icb"]["subsector_label"],
        "product_lane": company["product_lane"],
        "product_lane_label": company["product_lane_label"],
    }


def load_official_filings_by_ticker() -> dict[str, dict[str, Any]]:
    """Load cached SEC filing inventory for this subsector if present."""
    if not SEC_FILING_INVENTORY_PATH.exists():
        return {}
    payload = load_json(SEC_FILING_INVENTORY_PATH)
    return {
        record["ticker"].upper(): record
        for record in payload.get("companies", [])
        if record.get("ticker")
    }


def build_official_filing_summary(sec_record: dict[str, Any]) -> dict[str, Any]:
    """Build compact official filing summary fields for a company profile."""
    if not sec_record:
        return {
            "status": "not_cached",
            "filing_count": 0,
            "forms_cached": [],
        }
    filings = sec_record.get("filings", [])
    annual_forms = {"10-K", "20-F"}
    interim_forms = {"10-Q", "6-K"}
    latest_annual = first_matching_filing(filings, annual_forms)
    latest_interim = first_matching_filing(filings, interim_forms)
    sec = sec_record.get("sec", {})
    return {
        "status": sec_record.get("status", "unknown"),
        "cik": sec.get("cik", ""),
        "sec_entity_name": sec.get("entity_name", ""),
        "sic": sec.get("sic", ""),
        "sic_description": sec.get("sic_description", ""),
        "filing_count": len(filings),
        "forms_cached": sorted({filing["form_type"] for filing in filings}),
        "latest_annual_source_id": latest_annual.get("source_id", "") if latest_annual else "",
        "latest_interim_source_id": latest_interim.get("source_id", "") if latest_interim else "",
    }


def first_matching_filing(
    filings: list[dict[str, Any]],
    form_types: set[str],
) -> dict[str, Any] | None:
    """Return the newest cached filing with one of the requested forms."""
    matches = [
        filing
        for filing in filings
        if filing.get("form_type") in form_types
    ]
    if not matches:
        return None
    return sorted(matches, key=lambda filing: filing.get("filing_date", ""), reverse=True)[0]


def summarize_official_filing_coverage(company_profiles: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize official filing coverage across the app payload."""
    cached_profiles = [
        profile
        for profile in company_profiles
        if profile.get("official_filing_summary", {}).get("status") == "resolved"
    ]
    forms: dict[str, int] = {}
    for profile in cached_profiles:
        for form in profile.get("official_filing_summary", {}).get("forms_cached", []):
            forms[form] = forms.get(form, 0) + 1
    return {
        "company_profile_count": len(company_profiles),
        "resolved_sec_company_count": len(cached_profiles),
        "forms_cached_counts": dict(sorted(forms.items())),
    }


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def company_sort_key(company: dict[str, Any]) -> tuple[int, str]:
    """Sort company dictionaries by rank."""
    rank = company.get("rank")
    return (rank if isinstance(rank, int) else 10**9, company["ticker"])


def product_sort_key(product: dict[str, Any]) -> tuple[int, str]:
    """Sort product dictionaries by company rank via ticker-market-cap proxy."""
    market_cap = product.get("market_cap_usd_approx") or 0
    return (-market_cap, product["company_id"])


def extract_rank(product: dict[str, Any]) -> int | None:
    """Extract rank from a product record."""
    rank = product.get("rank")
    return rank if isinstance(rank, int) else None


def confidence_label(score: float) -> str:
    """Map numeric score to a confidence label."""
    if score >= 0.8:
        return "high"
    if score >= 0.7:
        return "medium_high"
    if score >= 0.6:
        return "medium"
    return "low"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_semiconductor_pipeline()
    print("Semiconductor subsector pipeline written.")
    print("Primary company count:", payload["company_universe"]["primary_subsector_company_count"])
    print("Adjacent candidate count:", payload["company_universe"]["adjacent_product_service_candidate_count"])
    print("Comparison count:", len(payload["comparison_records"]))
    print("Review queue count:", len(payload["review_queue"]))
    print("Pipeline output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
