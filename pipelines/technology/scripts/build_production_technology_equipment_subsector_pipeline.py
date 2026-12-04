"""Build the ICB Technology subsector pipeline for Production Technology Equipment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_subsector_pipeline as shared_pipeline
from build_technology_company_mappings import (
    MASTER_COMPANY_UNIVERSE_PATH,
    write_company_mappings,
)
from icb_technology_taxonomy import BASE_DIR

PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE = "10102020"
PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102020_production_technology_equipment"
)
PIPELINE_CONFIG_PATH = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "pipeline_config.json"
OUTPUTS_DIR = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "outputs"
REVIEW_DIR = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "production_technology_equipment_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "production_technology_equipment_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "production_technology_equipment_review_queue.json"
SEC_FILING_INVENTORY_PATH = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "inputs" / "sec_company_profiles.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10102020_production_technology_equipment_pipeline.json"
)
MANUAL_ACCURACY_REGISTRY_PATH = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "manual_accuracy_review_registry.json"
)

LANE_DEFINITIONS = {
    "semiconductor_process_equipment": {
        "label": "Semiconductor Process Equipment",
        "description": "Wafer fabrication, cleaning, deposition, etch, implant, lithography, and other process tools used to manufacture semiconductors.",
        "technology_tags": ["semicap_equipment", "wafer_processing", "deposition", "etch", "lithography"],
        "deployment_context": ["semiconductor fabs", "wafer fabrication", "advanced packaging"],
        "customer_use_cases": ["chip manufacturing", "wafer processing", "process-node scaling"],
    },
    "metrology_inspection_and_test_equipment": {
        "label": "Metrology, Inspection and Test Equipment",
        "description": "Metrology, inspection, process-control, semiconductor test, imaging, and quality-control systems used in high-technology production.",
        "technology_tags": ["metrology", "inspection", "test_equipment", "process_control", "quality_control"],
        "deployment_context": ["semiconductor fabs", "electronics production", "laboratories", "advanced manufacturing"],
        "customer_use_cases": ["yield improvement", "device test", "process validation", "quality assurance"],
    },
    "electronic_test_measurement_and_design_validation": {
        "label": "Electronic Test, Measurement and Design Validation",
        "description": "Electronic design validation, oscilloscopes, network analyzers, signal analyzers, simulation tools, and lab instrumentation.",
        "technology_tags": ["test_measurement", "design_validation", "oscilloscopes", "analyzers", "instrumentation"],
        "deployment_context": ["electronics labs", "communications equipment development", "semiconductor validation"],
        "customer_use_cases": ["R&D validation", "production test", "signal analysis", "device characterization"],
    },
    "photonics_laser_and_precision_motion_equipment": {
        "label": "Photonics, Laser and Precision Motion Equipment",
        "description": "Laser, photonics, optical, precision motion, and subsystem equipment used in high-technology production workflows.",
        "technology_tags": ["photonics", "lasers", "optics", "precision_motion", "subsystems"],
        "deployment_context": ["photonics manufacturing", "medical and industrial OEMs", "semiconductor tools"],
        "customer_use_cases": ["laser processing", "optical production", "precision positioning", "machine subsystems"],
    },
    "machine_vision_and_factory_automation": {
        "label": "Machine Vision and Factory Automation",
        "description": "Machine vision, barcode reading, industrial automation, and factory inspection systems used to automate high-technology production.",
        "technology_tags": ["machine_vision", "factory_automation", "barcode_reading", "industrial_inspection"],
        "deployment_context": ["factories", "electronics manufacturing", "logistics automation", "quality inspection"],
        "customer_use_cases": ["visual inspection", "automation control", "traceability", "defect detection"],
    },
    "additive_manufacturing_and_digital_production": {
        "label": "Additive Manufacturing and Digital Production",
        "description": "3D printing, additive manufacturing systems, additive materials, digital manufacturing software, and electronics-production printers.",
        "technology_tags": ["additive_manufacturing", "3d_printing", "digital_production", "materials", "manufacturing_software"],
        "deployment_context": ["advanced manufacturing", "aerospace and defense production", "electronics prototyping"],
        "customer_use_cases": ["rapid prototyping", "production tooling", "printed electronics", "digital manufacturing"],
    },
    "precision_sensing_positioning_and_control": {
        "label": "Precision Sensing, Positioning and Control",
        "description": "Precision sensors, weighing, positioning, geospatial measurement, control, and monitoring systems used in production or technical field workflows.",
        "technology_tags": ["precision_sensors", "positioning", "control_systems", "monitoring", "measurement"],
        "deployment_context": ["industrial systems", "utilities", "field engineering", "technical operations"],
        "customer_use_cases": ["measurement", "positioning", "process monitoring", "technical control"],
    },
    "robotics_autonomous_and_simulation_review": {
        "label": "Robotics, Autonomous Systems and Simulation Review",
        "description": "Robotics, autonomous-system hardware, perception systems, and simulation/training products retained for review because the ICB fit may be adjacent rather than core.",
        "technology_tags": ["robotics", "autonomy", "simulation", "perception", "review_required"],
        "deployment_context": ["industrial robotics", "autonomous systems", "training systems"],
        "customer_use_cases": ["automation", "robot control", "perception", "simulation"],
    },
    "software_or_services_fit_review": {
        "label": "Software or Services Fit Review",
        "description": "Software, IT services, or platform businesses that appear in the source company list but need manual review before being treated as Production Technology Equipment.",
        "technology_tags": ["software", "services", "manual_review", "possible_out_of_scope"],
        "deployment_context": ["enterprise software", "IT services", "platform services"],
        "customer_use_cases": ["workflow software", "managed services", "platform operations"],
    },
    "production_technology_equipment_general_review": {
        "label": "Production Technology Equipment General Review",
        "description": "General production technology equipment pending more granular source-backed extraction and subsector-fit validation.",
        "technology_tags": ["production_equipment", "technology_hardware", "review_required"],
        "deployment_context": ["high-technology production", "advanced manufacturing"],
        "customer_use_cases": ["production enablement", "manufacturing support"],
    },
}

TICKER_LANE_OVERRIDES = {
    "ASML": "semiconductor_process_equipment",
    "LRCX": "semiconductor_process_equipment",
    "AMAT": "semiconductor_process_equipment",
    "ACMR": "semiconductor_process_equipment",
    "ACLS": "semiconductor_process_equipment",
    "UCTT": "semiconductor_process_equipment",
    "VECO": "semiconductor_process_equipment",
    "AEHR": "metrology_inspection_and_test_equipment",
    "COHU": "metrology_inspection_and_test_equipment",
    "FORM": "metrology_inspection_and_test_equipment",
    "KLAC": "metrology_inspection_and_test_equipment",
    "NVMI": "metrology_inspection_and_test_equipment",
    "ONTO": "metrology_inspection_and_test_equipment",
    "TER": "metrology_inspection_and_test_equipment",
    "MKSI": "photonics_laser_and_precision_motion_equipment",
    "KEYS": "electronic_test_measurement_and_design_validation",
    "TDY": "metrology_inspection_and_test_equipment",
    "FTV": "electronic_test_measurement_and_design_validation",
    "TRMB": "precision_sensing_positioning_and_control",
    "CGNX": "machine_vision_and_factory_automation",
    "RAL": "electronic_test_measurement_and_design_validation",
    "NOVT": "photonics_laser_and_precision_motion_equipment",
    "ITRI": "precision_sensing_positioning_and_control",
    "ALNT": "precision_sensing_positioning_and_control",
    "VPG": "precision_sensing_positioning_and_control",
    "SSYS": "additive_manufacturing_and_digital_production",
    "MLAB": "metrology_inspection_and_test_equipment",
    "VELO": "additive_manufacturing_and_digital_production",
    "NNDM": "additive_manufacturing_and_digital_production",
    "DDD": "additive_manufacturing_and_digital_production",
    "MTLS": "additive_manufacturing_and_digital_production",
    "SOTK": "semiconductor_process_equipment",
    "PDYN": "robotics_autonomous_and_simulation_review",
    "AMCI": "robotics_autonomous_and_simulation_review",
    "ARBE": "robotics_autonomous_and_simulation_review",
    "MCRP": "robotics_autonomous_and_simulation_review",
    "LIDR": "robotics_autonomous_and_simulation_review",
    "ODYS": "metrology_inspection_and_test_equipment",
    "WETO": "robotics_autonomous_and_simulation_review",
    "ARAI": "robotics_autonomous_and_simulation_review",
    "MSAI": "metrology_inspection_and_test_equipment",
    "ASTC": "metrology_inspection_and_test_equipment",
    "GMEX": "robotics_autonomous_and_simulation_review",
    "BLND": "software_or_services_fit_review",
    "WYY": "software_or_services_fit_review",
    "CTM": "software_or_services_fit_review",
    "VTSI": "software_or_services_fit_review",
}

KEYWORD_LANE_RULES = [
    ("semiconductor_process_equipment", ["lithography", "lam research", "applied materials", "wafer", "etch", "deposition", "implant", "cleaning"]),
    ("metrology_inspection_and_test_equipment", ["kla", "metrology", "inspection", "test", "laboratories", "teledyne", "quality", "measurement"]),
    ("electronic_test_measurement_and_design_validation", ["keysight", "fortive", "test", "measurement", "validation", "instrument"]),
    ("photonics_laser_and_precision_motion_equipment", ["photonics", "laser", "optical", "precision motion", "novanta", "mks"]),
    ("machine_vision_and_factory_automation", ["cognex", "machine vision", "barcode", "factory automation", "automation"]),
    ("additive_manufacturing_and_digital_production", ["3d systems", "stratasys", "materialise", "nano dimension", "velo3d", "additive", "3d printing"]),
    ("precision_sensing_positioning_and_control", ["trimble", "itron", "precision", "sensor", "positioning", "control", "weighing"]),
    ("robotics_autonomous_and_simulation_review", ["robotics", "robot", "autonomous", "lidar", "simulation", "training"]),
    ("software_or_services_fit_review", ["software", "managed services", "cyber", "blend", "castellum", "widepoint"]),
]

ADJACENT_TICKER_ALLOWLIST = {
    "ASML",
    "LRCX",
    "AMAT",
    "KLAC",
    "TER",
    "MKSI",
    "NVMI",
    "ONTO",
    "FORM",
    "ACLS",
    "UCTT",
    "VECO",
    "AEHR",
    "COHU",
    "ACMR",
    "IPGP",
    "COHR",
    "LITE",
    "LASR",
    "OSIS",
}


def build_production_technology_equipment_pipeline() -> dict[str, Any]:
    """Build and write the Production Technology Equipment pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]
    manual_inbound_tickers = load_manual_inbound_tickers()

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE
        or company["ticker"] in manual_inbound_tickers
    ]
    adjacent_companies = [
        company
        for company in enriched
        if company["ticker"] in ADJACENT_TICKER_ALLOWLIST
        and company["ticker"] not in {item["ticker"] for item in primary_companies}
    ]
    adjacent_companies = sorted(
        {company["ticker"]: company for company in adjacent_companies if company.get("ticker")}.values(),
        key=shared_pipeline.company_sort_key,
    )

    official_filings_by_ticker = shared_pipeline.load_official_filings_by_ticker()

    company_profiles = [
        shared_pipeline.build_company_profile(company, "primary_subsector", official_filings_by_ticker)
        for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
    ]
    company_profiles.extend(
        shared_pipeline.build_company_profile(company, "adjacent_product_service_candidate", official_filings_by_ticker)
        for company in adjacent_companies
    )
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
            "adjacent_product_service_candidate_count": len(adjacent_companies),
            "manual_reclassified_inbound_count": len(manual_inbound_tickers),
            "primary_subsector_companies": [
                shared_pipeline.summarize_company(company)
                for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
            ],
            "adjacent_product_service_candidates": [
                shared_pipeline.summarize_company(company)
                for company in adjacent_companies
            ],
            "comparable_policy": "Comparable companies do not have to come from the same sector. Product/service lane similarity is the gating criterion; ICB distance is retained as metadata.",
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
            "current_stage": "CSV-classification seed plus manual inbound corrections and product-lane inference, enriched with cached official SEC filings where available.",
            "matching_rule": "Product/service lane similarity is the gating criterion. Production Technology Equipment is interpreted narrowly for high-technology production tools and flagged when the company is general software, IT services, robotics, or non-production equipment.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Production Technology Equipment settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach production-technology product/service lane metadata to a company seed."""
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
    """Infer a first-pass product/service lane from ticker and company text."""
    ticker = company["ticker"].upper()
    if ticker in TICKER_LANE_OVERRIDES:
        return TICKER_LANE_OVERRIDES[ticker]

    blob = f"{company['company_name']} {company.get('notes', '')}".lower()
    for lane, keywords in KEYWORD_LANE_RULES:
        if any(keyword in blob for keyword in keywords):
            return lane

    if company["icb"]["subsector_code"] == PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE:
        return "production_technology_equipment_general_review"
    return "production_technology_equipment_general_review"


def load_manual_inbound_tickers() -> set[str]:
    """Load manually reclassified companies whose corrected subsector is 10102020."""
    if not MANUAL_ACCURACY_REGISTRY_PATH.exists():
        return set()
    payload = load_json(MANUAL_ACCURACY_REGISTRY_PATH)
    tickers = set()
    for record in payload.get("records", []):
        corrected_code = (
            record.get("third_pass_final_subsector_code")
            or record.get("corrected_subsector_code")
            or ""
        )
        decision = (
            record.get("third_pass_final_decision")
            or record.get("manual_accuracy_decision")
            or ""
        )
        if corrected_code == PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE and "reclassify" in decision:
            ticker = record.get("ticker", "").upper()
            if ticker:
                tickers.add(ticker)
    return tickers


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build the analyst review queue with production-equipment specific flags."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for item in items:
        item["reason"] = str(item.get("reason", "")).replace(
            "electronic components",
            "production technology equipment",
        )
    for product in products:
        if product["product_lane"] in {"software_or_services_fit_review", "robotics_autonomous_and_simulation_review"}:
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
                    "review_type": "production_technology_fit_validation",
                    "priority": "high",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": product["product_lane"],
                    "reason": "Manual validation required: this lane may be adjacent or out-of-scope under the narrow 10102020 definition.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for Production Technology Equipment."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Production Technology Equipment"
    app_payload["scope_note"] = (
        "Narrow ICB 10102020 scope: tools/devices used to create semiconductors, lasers, photonics, wafers, "
        "and other high-technology components; general software/IT/robotics lanes are retained for review."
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
    payload = build_production_technology_equipment_pipeline()
    print("Production Technology Equipment pipeline written.")
    print("Primary companies:", payload["company_universe"]["primary_subsector_company_count"])
    print("Adjacent candidates:", payload["company_universe"]["adjacent_product_service_candidate_count"])
    print("Comparisons:", len(payload["comparison_records"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
