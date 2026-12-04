"""Build the ICB Technology subsector pipeline for Computer Hardware."""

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

COMPUTER_HARDWARE_SUBSECTOR_CODE = "10102030"
COMPUTER_HARDWARE_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102030_computer_hardware"
)
PIPELINE_CONFIG_PATH = COMPUTER_HARDWARE_DIR / "pipeline_config.json"
OUTPUTS_DIR = COMPUTER_HARDWARE_DIR / "outputs"
REVIEW_DIR = COMPUTER_HARDWARE_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "computer_hardware_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "computer_hardware_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "computer_hardware_review_queue.json"
SEC_FILING_INVENTORY_PATH = COMPUTER_HARDWARE_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = COMPUTER_HARDWARE_DIR / "inputs" / "sec_company_profiles.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10102030_computer_hardware_pipeline.json"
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
    "personal_computing_devices_and_peripherals": {
        "label": "Personal Computing Devices and Peripherals",
        "description": "Personal computers, notebooks, tablets, mobile computing devices, printers, keyboards, mice, cameras, headsets, and other end-user hardware.",
        "technology_tags": ["personal_computing", "peripherals", "printers", "consumer_hardware", "input_output_devices"],
        "deployment_context": ["consumer devices", "enterprise endpoints", "creative workflows", "gaming"],
        "customer_use_cases": ["personal computing", "printing", "input/output", "content creation", "gaming"],
    },
    "enterprise_servers_and_data_center_systems": {
        "label": "Enterprise Servers and Data Center Systems",
        "description": "Servers, workstations, mainframes, data-center systems, converged infrastructure, AI servers, and specialized compute systems.",
        "technology_tags": ["servers", "workstations", "data_center", "ai_infrastructure", "specialized_compute"],
        "deployment_context": ["data centers", "enterprise IT", "cloud infrastructure", "AI infrastructure"],
        "customer_use_cases": ["compute infrastructure", "AI training and inference", "enterprise workloads", "cloud services"],
    },
    "networking_hardware_and_appliances": {
        "label": "Networking Hardware and Appliances",
        "description": "Routers, Ethernet switches, wireless access points, firewalls, application delivery controllers, network appliances, and edge networking hardware.",
        "technology_tags": ["networking_hardware", "switching", "routing", "wireless", "network_appliances"],
        "deployment_context": ["data centers", "enterprise networks", "carrier networks", "edge sites"],
        "customer_use_cases": ["network connectivity", "traffic routing", "wireless access", "application delivery", "network security"],
    },
    "storage_hardware_and_subsystems": {
        "label": "Storage Hardware and Subsystems",
        "description": "Hard disk drives, SSDs, storage arrays, memory-storage systems, backup appliances, mass-storage drives, and related subsystems.",
        "technology_tags": ["storage_hardware", "hard_drives", "ssds", "storage_arrays", "backup_appliances"],
        "deployment_context": ["data centers", "enterprise storage", "consumer storage", "cloud infrastructure"],
        "customer_use_cases": ["data storage", "backup", "data protection", "high-capacity storage", "flash storage"],
    },
    "communications_network_and_satellite_hardware": {
        "label": "Communications Network and Satellite Hardware",
        "description": "Optical networking systems, telecom network hardware, satellite communications terminals, radios, broadband access systems, and transport equipment.",
        "technology_tags": ["communications_hardware", "optical_networking", "satellite", "broadband_access", "telecom_equipment"],
        "deployment_context": ["carrier networks", "satellite networks", "broadband access", "public safety networks"],
        "customer_use_cases": ["network transport", "broadband connectivity", "satellite communications", "radio communications"],
    },
    "quantum_and_specialized_compute_hardware": {
        "label": "Quantum and Specialized Compute Hardware",
        "description": "Quantum computers, quantum processing systems, control systems, specialized accelerators, and other emerging compute hardware.",
        "technology_tags": ["quantum_computing", "specialized_compute", "accelerators", "emerging_compute"],
        "deployment_context": ["research computing", "cloud quantum access", "specialized computing labs"],
        "customer_use_cases": ["quantum computing", "specialized simulation", "research workloads", "accelerated compute"],
    },
    "drone_wearable_and_edge_device_review": {
        "label": "Drone, Wearable and Edge Device Review",
        "description": "Drones, wearable devices, edge devices, consumer electronics, or adjacent hardware companies retained for review when the ICB Computer Hardware fit is not yet clean.",
        "technology_tags": ["drones", "wearables", "edge_devices", "review_required"],
        "deployment_context": ["field operations", "consumer electronics", "edge environments"],
        "customer_use_cases": ["sensing", "imaging", "wearable interaction", "edge connectivity"],
    },
    "computer_hardware_general_review": {
        "label": "Computer Hardware General Review",
        "description": "General computer hardware companies pending more granular source-backed extraction and subsector-fit validation.",
        "technology_tags": ["computer_hardware", "technology_hardware", "review_required"],
        "deployment_context": ["technology hardware", "enterprise and consumer systems"],
        "customer_use_cases": ["hardware enablement", "computing", "connectivity"],
    },
}

TICKER_LANE_OVERRIDES = {
    "AAPL": "personal_computing_devices_and_peripherals",
    "HPQ": "personal_computing_devices_and_peripherals",
    "LOGI": "personal_computing_devices_and_peripherals",
    "CRSR": "personal_computing_devices_and_peripherals",
    "TBCH": "personal_computing_devices_and_peripherals",
    "GPRO": "personal_computing_devices_and_peripherals",
    "SONO": "personal_computing_devices_and_peripherals",
    "KOSS": "personal_computing_devices_and_peripherals",
    "UEIC": "personal_computing_devices_and_peripherals",
    "CLRO": "personal_computing_devices_and_peripherals",
    "SONY": "personal_computing_devices_and_peripherals",
    "DELL": "enterprise_servers_and_data_center_systems",
    "HPE": "enterprise_servers_and_data_center_systems",
    "SMCI": "enterprise_servers_and_data_center_systems",
    "OSS": "enterprise_servers_and_data_center_systems",
    "AGPU": "enterprise_servers_and_data_center_systems",
    "CSCO": "networking_hardware_and_appliances",
    "ANET": "networking_hardware_and_appliances",
    "UI": "networking_hardware_and_appliances",
    "FFIV": "networking_hardware_and_appliances",
    "EXTR": "networking_hardware_and_appliances",
    "CALX": "networking_hardware_and_appliances",
    "NTGR": "networking_hardware_and_appliances",
    "ATEN": "networking_hardware_and_appliances",
    "DGII": "networking_hardware_and_appliances",
    "FATN": "networking_hardware_and_appliances",
    "FKWL": "networking_hardware_and_appliances",
    "VEEA": "networking_hardware_and_appliances",
    "SNDK": "storage_hardware_and_subsystems",
    "STX": "storage_hardware_and_subsystems",
    "WDC": "storage_hardware_and_subsystems",
    "NTAP": "storage_hardware_and_subsystems",
    "QMCO": "storage_hardware_and_subsystems",
    "DTST": "storage_hardware_and_subsystems",
    "EBON": "storage_hardware_and_subsystems",
    "CIEN": "communications_network_and_satellite_hardware",
    "NOK": "communications_network_and_satellite_hardware",
    "ERIC": "communications_network_and_satellite_hardware",
    "VSAT": "communications_network_and_satellite_hardware",
    "ASTS": "communications_network_and_satellite_hardware",
    "TSAT": "communications_network_and_satellite_hardware",
    "GILT": "communications_network_and_satellite_hardware",
    "ADTN": "communications_network_and_satellite_hardware",
    "CRNT": "communications_network_and_satellite_hardware",
    "AVNW": "communications_network_and_satellite_hardware",
    "AUDC": "communications_network_and_satellite_hardware",
    "CMTL": "communications_network_and_satellite_hardware",
    "RBBN": "communications_network_and_satellite_hardware",
    "BKTI": "communications_network_and_satellite_hardware",
    "GNSS": "communications_network_and_satellite_hardware",
    "OCC": "communications_network_and_satellite_hardware",
    "MSI": "communications_network_and_satellite_hardware",
    "IONQ": "quantum_and_specialized_compute_hardware",
    "QBTS": "quantum_and_specialized_compute_hardware",
    "RGTI": "quantum_and_specialized_compute_hardware",
    "QUBT": "quantum_and_specialized_compute_hardware",
    "XNDU": "quantum_and_specialized_compute_hardware",
    "INFQ": "quantum_and_specialized_compute_hardware",
    "HQ": "quantum_and_specialized_compute_hardware",
    "QXL": "quantum_and_specialized_compute_hardware",
    "VUZI": "drone_wearable_and_edge_device_review",
    "ZEPP": "drone_wearable_and_edge_device_review",
    "WLDS": "drone_wearable_and_edge_device_review",
    "DPRO": "drone_wearable_and_edge_device_review",
    "UAVS": "drone_wearable_and_edge_device_review",
    "AXIL": "drone_wearable_and_edge_device_review",
}

KEYWORD_LANE_RULES = [
    ("enterprise_servers_and_data_center_systems", ["server", "super micro", "data center", "workstation", "compute"]),
    ("networking_hardware_and_appliances", ["network", "router", "switch", "wireless", "firewall", "appliance", "ethernet"]),
    ("storage_hardware_and_subsystems", ["storage", "disk", "ssd", "seagate", "sandisk", "western digital", "quantum"]),
    ("communications_network_and_satellite_hardware", ["satellite", "telecom", "communications", "optical", "broadband", "radio"]),
    ("quantum_and_specialized_compute_hardware", ["quantum", "specialized compute", "accelerator"]),
    ("personal_computing_devices_and_peripherals", ["computer", "printer", "peripheral", "gaming", "audio", "camera", "wearable"]),
    ("drone_wearable_and_edge_device_review", ["drone", "wearable", "edge device", "smart glasses"]),
]

ADJACENT_TICKER_ALLOWLIST = {
    "NVDA",
    "AMD",
    "INTC",
    "AVGO",
    "MRVL",
    "QCOM",
    "LITE",
    "COHR",
    "SMCI",
    "DELL",
    "HPE",
    "CIEN",
    "CSCO",
    "ANET",
}


def build_computer_hardware_pipeline() -> dict[str, Any]:
    """Build and write the Computer Hardware pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]
    manual_inbound_tickers = load_manual_inbound_tickers()

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == COMPUTER_HARDWARE_SUBSECTOR_CODE
        or company["ticker"] in manual_inbound_tickers
    ]
    primary_tickers = {item["ticker"] for item in primary_companies}
    adjacent_companies = [
        company
        for company in enriched
        if company["ticker"] in ADJACENT_TICKER_ALLOWLIST
        and company["ticker"] not in primary_tickers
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
            "matching_rule": "Product/service lane similarity is the gating criterion. Computer Hardware covers computing systems, network hardware, storage subsystems, peripherals, and specialized compute while flagging adjacent consumer, drone, wearable, or software-heavy cases for review.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Computer Hardware settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = COMPUTER_HARDWARE_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach Computer Hardware product/service lane metadata to a company seed."""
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

    if company["icb"]["subsector_code"] == COMPUTER_HARDWARE_SUBSECTOR_CODE:
        return "computer_hardware_general_review"
    return "computer_hardware_general_review"


def load_manual_inbound_tickers() -> set[str]:
    """Load manually reclassified companies whose corrected subsector is 10102030."""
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
        if corrected_code == COMPUTER_HARDWARE_SUBSECTOR_CODE and "reclassify" in decision:
            ticker = record.get("ticker", "").upper()
            if ticker:
                tickers.add(ticker)
    return tickers


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build the analyst review queue with Computer Hardware specific flags."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for item in items:
        item["reason"] = str(item.get("reason", "")).replace(
            "electronic components",
            "computer hardware",
        )
    for product in products:
        if product["product_lane"] in {"drone_wearable_and_edge_device_review", "computer_hardware_general_review"}:
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
                    "review_type": "computer_hardware_fit_validation",
                    "priority": "medium" if product["product_lane"] == "computer_hardware_general_review" else "high",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": product["product_lane"],
                    "reason": "Manual validation recommended: this lane may be adjacent, broad, or less clearly inside the narrow 10102030 Computer Hardware definition.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for Computer Hardware."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Computer Hardware"
    app_payload["scope_note"] = (
        "ICB 10102030 scope: computers, servers, workstations, storage drives/subsystems, peripherals, "
        "networking appliances, and specialized compute hardware; broad consumer electronics, drones, and wearable lanes remain reviewable."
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
    payload = build_computer_hardware_pipeline()
    print("Computer Hardware pipeline written.")
    print("Primary companies:", payload["company_universe"]["primary_subsector_company_count"])
    print("Adjacent candidates:", payload["company_universe"]["adjacent_product_service_candidate_count"])
    print("Comparisons:", len(payload["comparison_records"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
