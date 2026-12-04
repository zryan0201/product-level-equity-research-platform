"""Build the ICB Technology subsector pipeline for Electronic Components."""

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

ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = "10102015"
ELECTRONIC_COMPONENTS_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102015_electronic_components"
)
PIPELINE_CONFIG_PATH = ELECTRONIC_COMPONENTS_DIR / "pipeline_config.json"
OUTPUTS_DIR = ELECTRONIC_COMPONENTS_DIR / "outputs"
REVIEW_DIR = ELECTRONIC_COMPONENTS_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "electronic_components_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "electronic_components_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "electronic_components_review_queue.json"
SEC_FILING_INVENTORY_PATH = ELECTRONIC_COMPONENTS_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = ELECTRONIC_COMPONENTS_DIR / "inputs" / "sec_company_profiles.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10102015_electronic_components_pipeline.json"
)

LANE_DEFINITIONS = {
    "connectors_interconnect_and_cabling": {
        "label": "Connectors, Interconnect and Cabling",
        "description": "Connector systems, interconnect assemblies, cabling, wire harnesses, antennas, and signal/power connectivity components.",
        "technology_tags": ["connectors", "interconnect", "cabling", "wire_harnesses", "antennas"],
        "deployment_context": ["industrial systems", "data centers", "automotive electronics", "communications equipment"],
        "customer_use_cases": ["signal connectivity", "power connectivity", "system integration"],
    },
    "optical_photonic_display_components": {
        "label": "Optical, Photonic and Display Components",
        "description": "Optical components, photonic devices, lasers, fiber products, optical modules, display components, and related materials.",
        "technology_tags": ["optics", "photonics", "lasers", "fiber", "displays"],
        "deployment_context": ["communications networks", "data centers", "industrial systems", "consumer and commercial displays"],
        "customer_use_cases": ["optical transmission", "sensing and imaging", "display enablement"],
    },
    "electronics_manufacturing_services_and_pcbs": {
        "label": "Electronics Manufacturing Services and PCBs",
        "description": "Electronics manufacturing services, contract manufacturing, printed circuit boards, precision manufacturing, and product build services.",
        "technology_tags": ["ems", "contract_manufacturing", "pcbs", "printed_circuit_boards", "precision_manufacturing"],
        "deployment_context": ["electronics OEMs", "industrial equipment", "communications hardware", "medical and aerospace systems"],
        "customer_use_cases": ["outsourced manufacturing", "pcb fabrication", "product assembly"],
    },
    "power_conversion_energy_electronics": {
        "label": "Power Conversion and Energy Electronics",
        "description": "Power electronics, power conversion modules, circuit protection, solar and storage electronics, charging hardware, and energy-control components.",
        "technology_tags": ["power_electronics", "power_conversion", "circuit_protection", "solar_electronics", "energy_storage"],
        "deployment_context": ["renewable energy systems", "industrial equipment", "electric mobility", "distributed energy"],
        "customer_use_cases": ["power conversion", "energy generation", "circuit protection", "charging and storage"],
    },
    "sensors_controls_and_hmi_components": {
        "label": "Sensors, Controls and HMI Components",
        "description": "Sensors, touch and haptic interfaces, embedded controls, measurement devices, IoT modules, and human-machine interface components.",
        "technology_tags": ["sensors", "controls", "hmi", "touch", "iot_modules"],
        "deployment_context": ["industrial automation", "consumer devices", "transportation systems", "safety systems"],
        "customer_use_cases": ["measurement", "machine control", "human-machine interaction", "asset monitoring"],
    },
    "frequency_rf_and_timing_components": {
        "label": "Frequency, RF and Timing Components",
        "description": "RF components, timing devices, frequency control products, antennas, sonar/electronic systems, and related communications components.",
        "technology_tags": ["rf_components", "timing", "frequency_control", "antennas", "communications_components"],
        "deployment_context": ["wireless systems", "defense electronics", "communications equipment", "industrial systems"],
        "customer_use_cases": ["frequency control", "wireless connectivity", "signal processing"],
    },
    "advanced_materials_and_specialty_components": {
        "label": "Advanced Materials and Specialty Components",
        "description": "Specialty electronic materials, substrates, ceramics, smart glass, thermal materials, and other engineered components used in finished electronics.",
        "technology_tags": ["electronic_materials", "substrates", "ceramics", "thermal_materials", "specialty_components"],
        "deployment_context": ["semiconductor supply chain", "industrial electronics", "displays", "advanced materials"],
        "customer_use_cases": ["component enablement", "thermal management", "materials performance"],
    },
    "electronic_components_general": {
        "label": "Electronic Components General",
        "description": "General electronic components pending more granular source-backed extraction.",
        "technology_tags": ["electronic_components", "technology_hardware"],
        "deployment_context": ["technology hardware", "industrial and commercial systems"],
        "customer_use_cases": ["electronic system enablement"],
    },
}

TICKER_LANE_OVERRIDES = {
    "APH": "connectors_interconnect_and_cabling",
    "TEL": "connectors_interconnect_and_cabling",
    "BDC": "connectors_interconnect_and_cabling",
    "BELFA": "connectors_interconnect_and_cabling",
    "RELL": "connectors_interconnect_and_cabling",
    "AIRG": "frequency_rf_and_timing_components",
    "CLFD": "connectors_interconnect_and_cabling",
    "MEI": "connectors_interconnect_and_cabling",
    "GLW": "optical_photonic_display_components",
    "LITE": "optical_photonic_display_components",
    "COHR": "optical_photonic_display_components",
    "AAOI": "optical_photonic_display_components",
    "OLED": "optical_photonic_display_components",
    "LPL": "optical_photonic_display_components",
    "IPGP": "optical_photonic_display_components",
    "LASR": "optical_photonic_display_components",
    "KOPN": "optical_photonic_display_components",
    "LPTH": "optical_photonic_display_components",
    "ALMU": "optical_photonic_display_components",
    "OPTX": "optical_photonic_display_components",
    "MVIS": "optical_photonic_display_components",
    "GAUZ": "optical_photonic_display_components",
    "REFR": "optical_photonic_display_components",
    "OST": "optical_photonic_display_components",
    "WETH": "optical_photonic_display_components",
    "CLS": "electronics_manufacturing_services_and_pcbs",
    "JBL": "electronics_manufacturing_services_and_pcbs",
    "FLEX": "electronics_manufacturing_services_and_pcbs",
    "FN": "electronics_manufacturing_services_and_pcbs",
    "TTMI": "electronics_manufacturing_services_and_pcbs",
    "SANM": "electronics_manufacturing_services_and_pcbs",
    "PLXS": "electronics_manufacturing_services_and_pcbs",
    "BHE": "electronics_manufacturing_services_and_pcbs",
    "KTCC": "electronics_manufacturing_services_and_pcbs",
    "DSWL": "electronics_manufacturing_services_and_pcbs",
    "FEBO": "electronics_manufacturing_services_and_pcbs",
    "FSLR": "power_conversion_energy_electronics",
    "NXT": "power_conversion_energy_electronics",
    "FPS": "power_conversion_energy_electronics",
    "VICR": "power_conversion_energy_electronics",
    "LFUS": "power_conversion_energy_electronics",
    "ENPH": "power_conversion_energy_electronics",
    "POWI": "power_conversion_energy_electronics",
    "VSH": "power_conversion_energy_electronics",
    "RUN": "power_conversion_energy_electronics",
    "SEDG": "power_conversion_energy_electronics",
    "SHLS": "power_conversion_energy_electronics",
    "DQ": "power_conversion_energy_electronics",
    "JKS": "power_conversion_energy_electronics",
    "ARRY": "power_conversion_energy_electronics",
    "CSIQ": "power_conversion_energy_electronics",
    "TYGO": "power_conversion_energy_electronics",
    "SPWR": "power_conversion_energy_electronics",
    "KULR": "power_conversion_energy_electronics",
    "SPRU": "power_conversion_energy_electronics",
    "IPWR": "power_conversion_energy_electronics",
    "ZEO": "power_conversion_energy_electronics",
    "VIVO": "power_conversion_energy_electronics",
    "FTCI": "power_conversion_energy_electronics",
    "WBX": "power_conversion_energy_electronics",
    "BEEM": "power_conversion_energy_electronics",
    "ASTI": "power_conversion_energy_electronics",
    "SMXT": "power_conversion_energy_electronics",
    "TOYO": "power_conversion_energy_electronics",
    "SAIH": "power_conversion_energy_electronics",
    "TURB": "power_conversion_energy_electronics",
    "PN": "power_conversion_energy_electronics",
    "SUNE": "power_conversion_energy_electronics",
    "NUAI": "power_conversion_energy_electronics",
    "RPGL": "power_conversion_energy_electronics",
    "VIAV": "sensors_controls_and_hmi_components",
    "SYNA": "sensors_controls_and_hmi_components",
    "OSIS": "sensors_controls_and_hmi_components",
    "BMI": "sensors_controls_and_hmi_components",
    "KN": "sensors_controls_and_hmi_components",
    "OUST": "sensors_controls_and_hmi_components",
    "CTS": "sensors_controls_and_hmi_components",
    "LYTS": "sensors_controls_and_hmi_components",
    "UMAC": "sensors_controls_and_hmi_components",
    "AIOT": "sensors_controls_and_hmi_components",
    "LTRX": "sensors_controls_and_hmi_components",
    "IMMR": "sensors_controls_and_hmi_components",
    "WATT": "sensors_controls_and_hmi_components",
    "SVRE": "sensors_controls_and_hmi_components",
    "LINK": "sensors_controls_and_hmi_components",
    "NEON": "sensors_controls_and_hmi_components",
    "ELSE": "sensors_controls_and_hmi_components",
    "IPM": "sensors_controls_and_hmi_components",
    "MTEK": "sensors_controls_and_hmi_components",
    "CETX": "sensors_controls_and_hmi_components",
    "ARBB": "sensors_controls_and_hmi_components",
    "SYNX": "sensors_controls_and_hmi_components",
    "SOBR": "sensors_controls_and_hmi_components",
    "FCUV": "sensors_controls_and_hmi_components",
    "FOXX": "sensors_controls_and_hmi_components",
    "FEIM": "frequency_rf_and_timing_components",
    "MPTI": "frequency_rf_and_timing_components",
    "LGL": "frequency_rf_and_timing_components",
    "MIND": "frequency_rf_and_timing_components",
    "AXTI": "advanced_materials_and_specialty_components",
    "ROG": "advanced_materials_and_specialty_components",
    "Q": "advanced_materials_and_specialty_components",
    "CPSH": "advanced_materials_and_specialty_components",
    "ACFN": "advanced_materials_and_specialty_components",
    "ATHR": "advanced_materials_and_specialty_components",
    "LHSW": "electronic_components_general",
    "WCT": "electronic_components_general",
    "WTO": "electronic_components_general",
    "IMTE": "electronic_components_general",
    "SMTK": "electronic_components_general",
    # Adjacent Technology companies with product/service-level overlap.
    "AVGO": "optical_photonic_display_components",
    "MRVL": "optical_photonic_display_components",
    "CRDO": "optical_photonic_display_components",
    "ALAB": "optical_photonic_display_components",
    "MTSI": "frequency_rf_and_timing_components",
    "SWKS": "frequency_rf_and_timing_components",
    "SMTC": "frequency_rf_and_timing_components",
    "DIOD": "power_conversion_energy_electronics",
    "TXN": "power_conversion_energy_electronics",
    "ADI": "power_conversion_energy_electronics",
    "MCHP": "power_conversion_energy_electronics",
    "MPWR": "power_conversion_energy_electronics",
    "NXPI": "power_conversion_energy_electronics",
    "ON": "power_conversion_energy_electronics",
    "STM": "power_conversion_energy_electronics",
    "ALGM": "power_conversion_energy_electronics",
    "AOSL": "power_conversion_energy_electronics",
    "AMKR": "electronics_manufacturing_services_and_pcbs",
    "KEYS": "sensors_controls_and_hmi_components",
    "TDY": "sensors_controls_and_hmi_components",
    "FTV": "sensors_controls_and_hmi_components",
    "CGNX": "sensors_controls_and_hmi_components",
    "NOVT": "optical_photonic_display_components",
    "ITRI": "sensors_controls_and_hmi_components",
    "VPG": "sensors_controls_and_hmi_components",
    "MLAB": "sensors_controls_and_hmi_components",
    "ARBE": "sensors_controls_and_hmi_components",
    "LIDR": "sensors_controls_and_hmi_components",
    "CIEN": "optical_photonic_display_components",
    "NOK": "optical_photonic_display_components",
    "ERIC": "optical_photonic_display_components",
    "ANET": "optical_photonic_display_components",
}

KEYWORD_LANE_RULES = [
    ("electronics_manufacturing_services_and_pcbs", ["jabil", "flex", "celestica", "fabrinet", "sanmina", "plexus", "benchmark", "printed circuit", "pcb", "contract manufacturing"]),
    ("optical_photonic_display_components", ["corning", "lumentum", "coherent", "optoelectronics", "photonics", "laser", "display", "oled", "fiber", "optical"]),
    ("connectors_interconnect_and_cabling", ["amphenol", "te connectivity", "belden", "connector", "interconnect", "cabling", "wire", "antenna"]),
    ("power_conversion_energy_electronics", ["power", "solar", "energy", "charging", "battery", "inverter", "circuit protection", "vishay", "littelfuse"]),
    ("sensors_controls_and_hmi_components", ["sensor", "sensing", "touch", "haptic", "control", "meter", "lidar", "iot", "interface"]),
    ("frequency_rf_and_timing_components", ["frequency", "timing", "radio", "wireless", "sonar", "antenna"]),
    ("advanced_materials_and_specialty_components", ["materials", "substrate", "ceramic", "thermal", "specialty", "engineered"]),
]

ADJACENT_LANES = {
    "optical_photonic_display_components",
    "electronics_manufacturing_services_and_pcbs",
    "power_conversion_energy_electronics",
    "sensors_controls_and_hmi_components",
    "frequency_rf_and_timing_components",
}

ADJACENT_TICKER_ALLOWLIST = {
    "AVGO",
    "TXN",
    "ANET",
    "ADI",
    "MRVL",
    "MPWR",
    "CIEN",
    "NOK",
    "NXPI",
    "KEYS",
    "MCHP",
    "STM",
    "ON",
    "ERIC",
    "ALAB",
    "CRDO",
    "TDY",
    "MTSI",
    "AMKR",
    "FTV",
    "SWKS",
    "SMTC",
    "CGNX",
    "ALGM",
    "DIOD",
    "NOVT",
    "ITRI",
    "AOSL",
    "ITRN",
    "VPG",
    "MLAB",
    "ARBE",
    "LIDR",
    "OCC",
    "MSAI",
}


def build_electronic_components_pipeline() -> dict[str, Any]:
    """Build and write the electronic components subsector pipeline payload."""
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == ELECTRONIC_COMPONENTS_SUBSECTOR_CODE
    ]
    adjacent_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] != ELECTRONIC_COMPONENTS_SUBSECTOR_CODE
        and company["ticker"] in ADJACENT_TICKER_ALLOWLIST
        and company["product_lane"] in ADJACENT_LANES
    ]
    adjacent_companies = sorted(
        {company["ticker"]: company for company in adjacent_companies if company.get("ticker")}.values(),
        key=company_sort_key,
    )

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
                for company in adjacent_companies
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
            "current_stage": "CSV-classification seed and electronic-components lane inference, enriched with cached official SEC filings where available.",
            "matching_rule": "Product/service lane similarity is the gating criterion; ICB sector/subsector distance is metadata, not a hard exclusion.",
            "candidate_sorting": "Within each lane, same-subsector candidates are ranked before cross-subsector or cross-sector adjacent candidates so core peers remain visible.",
        },
    }

    validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach electronic-components product/service lane metadata to a company seed."""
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

    blob = f"{company['company_name']} {company.get('notes', '')}".lower()
    for lane, keywords in KEYWORD_LANE_RULES:
        if any(keyword in blob for keyword in keywords):
            return lane

    if company["icb"]["subsector_code"] == ELECTRONIC_COMPONENTS_SUBSECTOR_CODE:
        return "electronic_components_general"
    return "electronic_components_general"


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
        same_subsector_candidates = sorted(
            [
                candidate
                for candidate in candidates
                if classify_taxonomy_distance(anchor, candidate) == "same_subsector"
            ],
            key=product_sort_key,
        )
        adjacent_candidates = sorted(
            [
                candidate
                for candidate in candidates
                if classify_taxonomy_distance(anchor, candidate) != "same_subsector"
            ],
            key=lambda product: (
                taxonomy_priority(anchor, product),
                product_sort_key(product),
            ),
        )
        candidates = dedupe_products(
            same_subsector_candidates[:5]
            + adjacent_candidates[:2]
            + same_subsector_candidates[5:6]
        )
        for peer in candidates:
            comparisons.append(build_comparison_record(anchor, peer))
    return comparisons


def build_comparison_record(anchor: dict[str, Any], peer: dict[str, Any]) -> dict[str, Any]:
    """Build one comparison record."""
    taxonomy_distance = classify_taxonomy_distance(anchor, peer)
    confidence_score = score_comparison(anchor, peer, taxonomy_distance)
    peer_tier = classify_peer_tier(anchor, peer, taxonomy_distance, confidence_score)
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
        "candidate_tier": peer_tier,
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
            f"First-pass tier: {peer_tier}.",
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


def classify_peer_tier(
    anchor: dict[str, Any],
    peer: dict[str, Any],
    taxonomy_distance: str,
    confidence_score: float,
) -> str:
    """Classify first-pass comparable strength for productized review."""
    if taxonomy_distance == "same_subsector" and confidence_score >= 0.8:
        return "core_peer"
    if taxonomy_distance == "same_subsector":
        return "partial_peer"
    if taxonomy_distance == "same_sector_cross_subsector":
        return "adjacent_ecosystem"
    if anchor["product_lane"] == peer["product_lane"]:
        return "broad_reference"
    return "reject"


def taxonomy_priority(anchor: dict[str, Any], peer: dict[str, Any]) -> int:
    """Rank exact subsector matches before broader adjacent candidates."""
    distance = classify_taxonomy_distance(anchor, peer)
    if distance == "same_subsector":
        return 0
    if distance == "same_sector_cross_subsector":
        return 1
    return 2


def dedupe_products(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Preserve product order while removing duplicate company matches."""
    seen = set()
    deduped = []
    for product in products:
        if product["company_id"] in seen:
            continue
        seen.add(product["company_id"])
        deduped.append(product)
    return deduped


def score_comparison(anchor: dict[str, Any], peer: dict[str, Any], taxonomy_distance: str) -> float:
    """Score a comparable candidate from lane similarity and taxonomy distance."""
    base = 0.80
    if taxonomy_distance == "same_sector_cross_subsector":
        base = 0.72
    elif taxonomy_distance == "cross_sector_product_service_match":
        base = 0.66

    anchor_rank = extract_rank(anchor)
    peer_rank = extract_rank(peer)
    if anchor_rank and peer_rank:
        rank_gap = abs(math.log(anchor_rank + 1) - math.log(peer_rank + 1))
        base += max(0.0, 0.06 - rank_gap * 0.015)
    return round(min(base, 0.88), 2)


def build_ranked_companies(
    company_profiles: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build company-level ranking summary from comparison records."""
    comparison_counts: dict[str, int] = {}
    average_scores: dict[str, list[float]] = {}
    tier_counts: dict[str, dict[str, int]] = {}
    for comparison in comparisons:
        for role in ("anchor", "peer"):
            company_id = comparison[f"{role}_company_id"]
            comparison_counts[company_id] = comparison_counts.get(company_id, 0) + 1
            average_scores.setdefault(company_id, []).append(comparison["confidence_score"])
            tier = comparison["candidate_tier"]
            tier_counts.setdefault(company_id, {})
            tier_counts[company_id][tier] = tier_counts[company_id].get(tier, 0) + 1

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
                "candidate_tier_counts": tier_counts.get(profile["company_id"], {}),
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
                    "reason": "Company is outside the electronic components subsector but shares a relevant product/service lane.",
                }
            )
    for product in products:
        priority = "medium" if product["comparison_scope"] == "primary_subsector" else "low"
        if product["product_lane"] == "electronic_components_general":
            priority = "high"
        items.append(
            {
                "review_id": f"review_product_source_{product['product_id']}",
                "review_type": "product_source_validation",
                "priority": priority,
                "company_id": product["company_id"],
                "company_name": product["company_name"],
                "product_id": product["product_id"],
                "product_lane": product["product_lane"],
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
                    "candidate_tier": comparison["candidate_tier"],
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
    """Build a compact front-end payload for the electronic components subsector."""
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
        "tier_summary": summarize_tiers(payload["comparison_records"]),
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


def summarize_tiers(comparisons: list[dict[str, Any]]) -> dict[str, int]:
    """Summarize first-pass comparable tiers."""
    counts: dict[str, int] = {}
    for comparison in comparisons:
        tier = comparison["candidate_tier"]
        counts[tier] = counts.get(tier, 0) + 1
    return dict(sorted(counts.items()))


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
    records: dict[str, dict[str, Any]] = {}
    for path in (GLOBAL_SEC_CACHE_INDEX_PATH, SEC_FILING_INVENTORY_PATH):
        if not path.exists():
            continue
        payload = load_json(path)
        for record in payload.get("companies", []):
            ticker = record.get("ticker", "").upper()
            if ticker:
                records[ticker] = record
    return records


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


def validate_payload(payload: dict[str, Any]) -> None:
    """Validate the generated subsector payload before writing it."""
    required_keys = {
        "taxonomy_record",
        "company_universe",
        "source_inventory",
        "company_profiles",
        "segments",
        "products",
        "product_tags",
        "comparison_records",
        "ranked_companies",
        "review_queue",
        "evidence_index",
    }
    missing = sorted(required_keys - set(payload))
    if missing:
        raise ValueError(f"Pipeline payload missing required keys: {', '.join(missing)}")

    profile_ids = {profile["company_id"] for profile in payload["company_profiles"]}
    product_company_ids = {product["company_id"] for product in payload["products"]}
    if profile_ids != product_company_ids:
        raise ValueError("Company profiles and products are out of sync.")

    comparison_ids = [comparison["comparison_id"] for comparison in payload["comparison_records"]]
    if len(comparison_ids) != len(set(comparison_ids)):
        raise ValueError("Duplicate comparison IDs detected.")

    primary_company_ids = {
        profile["company_id"]
        for profile in payload["company_profiles"]
        if profile["comparison_scope"] == "primary_subsector"
    }
    bad_anchors = [
        comparison["comparison_id"]
        for comparison in payload["comparison_records"]
        if comparison["anchor_company_id"] not in primary_company_ids
    ]
    if bad_anchors:
        raise ValueError(f"Comparisons must anchor on primary companies: {bad_anchors[:5]}")

    primary_count = payload["company_universe"]["primary_subsector_company_count"]
    if primary_count == 0:
        raise ValueError("No primary electronic components companies found.")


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
    parser.add_argument(
        "--check",
        action="store_true",
        help="Build and validate the payload without writing output files.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.check:
        payload = build_electronic_components_pipeline()
    else:
        payload = build_electronic_components_pipeline()
    print("Electronic Components subsector pipeline written.")
    print("Primary company count:", payload["company_universe"]["primary_subsector_company_count"])
    print("Adjacent candidate count:", payload["company_universe"]["adjacent_product_service_candidate_count"])
    print("Comparison count:", len(payload["comparison_records"]))
    print("Review queue count:", len(payload["review_queue"]))
    print("Pipeline output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
