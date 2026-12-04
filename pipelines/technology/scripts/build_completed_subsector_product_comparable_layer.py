"""Build product-level comparable layers for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import ssl
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from import_completed_subsector_manual_accuracy_review import (
    load_manual_accuracy_index,
    manual_allows_anchor_in_subsector,
    manual_allows_peer_candidate,
    manual_record_for_subsector,
)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
WEB_CACHE_DIR = BASE_DIR / "data" / "raw" / "web" / "product_pages"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
    },
]

CSV_FIELDS = [
    "anchor_subsector_code",
    "anchor_subsector_label",
    "anchor_ticker",
    "anchor_company_name",
    "anchor_company_id",
    "anchor_revenue_source_rank",
    "anchor_revenue_source_name",
    "anchor_revenue_display",
    "anchor_revenue_percent",
    "anchor_revenue_percent_raw",
    "anchor_revenue_percent_calculated",
    "anchor_revenue_percent_source",
    "anchor_product_name",
    "anchor_product_description",
    "anchor_product_lane",
    "anchor_product_lane_label",
    "anchor_product_granularity",
    "anchor_product_categories",
    "peer_ticker",
    "peer_company_name",
    "peer_company_id",
    "peer_is_external_reference",
    "peer_revenue_source_rank",
    "peer_revenue_source_name",
    "peer_revenue_display",
    "peer_revenue_percent",
    "peer_revenue_percent_raw",
    "peer_revenue_percent_calculated",
    "peer_revenue_percent_source",
    "peer_product_name",
    "peer_product_description",
    "peer_product_lane",
    "peer_product_lane_label",
    "peer_product_granularity",
    "peer_product_categories",
    "product_similarity_score",
    "confidence_label",
    "comparison_type",
    "peer_tier",
    "peer_tier_rank",
    "company_pair_signal_source",
    "company_pair_score",
    "shared_categories",
    "shared_terms",
    "match_reason",
    "reasoning_method",
    "product_relationship_tier",
    "reasoning_decision",
    "reasoning_confidence",
    "reasoning_summary",
    "review_status",
    "review_flag",
    "anchor_evidence_path",
    "anchor_evidence_snippet",
    "peer_evidence_path",
    "peer_evidence_snippet",
    "peer_source_url",
    "company_pair_review_reason",
]

PRODUCT_CATEGORY_KEYWORDS = {
    "ai_accelerator": [
        "ai accelerator",
        "accelerator",
        "instinct",
        "blackwell",
        "h100",
        "h200",
        "b200",
        "gb200",
        "wse",
        "wafer scale",
        "cs-3",
        "ai training",
        "inference",
        "accelerated computing",
        "data center acceleration",
        "compute chip",
        "custom silicon",
    ],
    "gpu": ["gpu", "gpus", "graphics", "geforce", "radeon", "data center gpu"],
    "server_cpu": ["server cpu", "epyc", "xeon", "grace cpu", "cpus", "server processor"],
    "client_cpu_gpu": ["ryzen", "radeon", "client cpu", "gaming gpu", "consumer gpu", "graphics"],
    "soc_embedded": ["soc", "socs", "embedded", "adaptive soc", "versal", "automotive platform", "microcontroller"],
    "memory_storage": ["dram", "nand", "ssd", "ssds", "storage", "memory", "high bandwidth memory", "hbm"],
    "networking_switch": ["ethernet switch", "switching", "switches", "teralynx", "prestera", "spectrum-x"],
    "nic_phy_controller": ["nic", "smartnic", "phy", "ethernet controller", "network controller", "connectx", "fastlinq"],
    "rf_front_end": ["rf front", "front-end module", "fem", "fifem", "rf component", "wireless connectivity", "filter"],
    "optical_photonic": ["optical", "photonic", "laser", "transceiver", "coherent", "fiber optic", "oled"],
    "foundry_packaging": ["foundry", "wafer fabrication", "advanced packaging", "process technology", "test services"],
    "semicap_equipment": ["lithography", "process tool", "metrology", "inspection", "etch", "deposition", "ion implantation"],
    "semicap_process_tools": ["wafer cleaning", "wet processing", "electrochemical plating", "deposition systems", "etch systems", "process tools"],
    "test_measurement_instruments": ["oscilloscope", "network analyzer", "signal analyzer", "spectrum analyzer", "test and measurement", "design validation"],
    "metrology_inspection_systems": ["metrology system", "inspection system", "process-control", "quality-control", "semiconductor test equipment"],
    "machine_vision_automation": ["machine vision", "barcode reader", "factory automation", "industrial inspection", "vision software"],
    "additive_manufacturing": ["3d printer", "3d printing", "additive manufacturing", "printed electronics", "digital manufacturing"],
    "precision_motion_photonics": ["precision motion", "laser system", "beam delivery", "photonics subsystem", "optical production"],
    "precision_sensing_control": ["precision sensor", "positioning system", "smart meter", "weighing system", "control system"],
    "robotics_autonomy_review": ["robotics", "robot", "autonomous", "lidar perception", "simulation training"],
    "eda_ip": ["eda", "verification software", "design automation", "semiconductor ip", "simulation software"],
    "connectors_interconnect": ["connector", "connectors", "interconnect", "cable assembly", "wire harness", "fiber optic connector"],
    "antenna": ["antenna", "antennas"],
    "sensors_controls": ["sensor", "sensors", "control", "controls", "hmi", "touch", "haptic", "lidar", "iot module"],
    "pcb_ems": ["printed circuit board", "pcb", "pcb assembly", "electronics manufacturing", "contract manufacturing"],
    "power_conversion": ["power module", "power management", "inverter", "microinverter", "fuse", "circuit protection", "ev charging"],
    "solar_tracker": ["solar tracker", "tracker", "fixed tilt", "utility scale solar"],
    "timing_frequency": ["oscillator", "crystal", "timing", "frequency", "microwave"],
    "advanced_materials": ["substrate", "ceramic", "thermal material", "smart glass", "electronic material", "specialty glass"],
    "software_platform": ["software platform", "rocm", "cuda", "enterprise software", "developer software", "infrastructure software"],
    "simulation_training_systems": ["training simulator", "simulation training", "virtual training", "simulator", "fats"],
    "digital_asset_infrastructure": ["tokenization", "tokenized", "rwa", "validator", "blockchain", "chainlink", "ccip", "onchain", "oracle infrastructure", "digital asset"],
    "personal_computing": ["personal computer", "pc", "notebook", "desktop", "tablet", "ipad", "mac", "printer", "peripheral", "keyboard", "mouse", "webcam", "headset"],
    "enterprise_server_systems": ["server", "servers", "workstation", "workstations", "poweredge", "proliant", "rack", "gpu system", "ai server", "data center system"],
    "network_hardware": ["router", "routers", "ethernet switch", "switches", "wireless access point", "network appliance", "firewall", "application delivery controller"],
    "storage_hardware": ["hard disk drive", "hdd", "solid state drive", "ssd", "storage array", "flash storage", "backup appliance", "mass storage"],
    "communications_hardware": ["optical networking", "packet optical", "satellite communications", "broadband access", "radio communications", "telecom equipment"],
    "quantum_compute_hardware": ["quantum computer", "quantum computing", "quantum processing", "qubit", "trapped ion", "quantum annealing", "quantum control"],
    "drone_wearable_edge": ["drone", "wearable", "smart glasses", "edge device", "head mounted", "sensor device"],
    "aidc_data_capture": ["barcode", "scanner", "barcode scanner", "rfid", "mobile computer", "data capture", "label printer", "durascan"],
    "pos_atm_self_service": ["point of sale", "pos", "atm", "self-service", "self checkout", "payment terminal", "kiosk", "smart cart", "checkout"],
    "printing_labeling_output": ["printer", "label printer", "receipt printer", "toner", "imaging supplies", "printing", "labeling", "quicklabel"],
    "digital_signage_display": ["digital signage", "led display", "display system", "interactive display", "scoreboard", "presentation system", "classroom display"],
    "desktop_creation_devices": ["cutting machine", "heat press", "cricut", "creative hardware", "desktop office", "small office electronics"],
}

LANE_FALLBACK_CATEGORY = {
    "processors_and_accelerators": "lane_processors_accelerators_broad",
    "ai_accelerators_and_data_center_compute": "lane_ai_compute_broad",
    "embedded_and_adaptive_soc": "lane_embedded_soc_broad",
    "memory_and_storage_semiconductors": "lane_memory_storage_broad",
    "foundry_and_manufacturing_services": "lane_foundry_packaging_broad",
    "analog_mixed_signal_power": "lane_analog_power_broad",
    "connectivity_rf_optical_semiconductors": "lane_connectivity_rf_optical_broad",
    "semiconductor_manufacturing_equipment": "lane_semicap_equipment_broad",
    "eda_and_semiconductor_ip": "lane_eda_ip_broad",
    "connectors_interconnect_and_cabling": "lane_connectors_interconnect_broad",
    "optical_photonic_display_components": "lane_optical_photonic_broad",
    "electronics_manufacturing_services_and_pcbs": "lane_pcb_ems_broad",
    "power_conversion_energy_electronics": "lane_power_conversion_broad",
    "sensors_controls_and_hmi_components": "lane_sensors_controls_broad",
    "frequency_rf_and_timing_components": "lane_timing_frequency_broad",
    "advanced_materials_and_specialty_components": "lane_advanced_materials_broad",
    "semiconductor_process_equipment": "lane_semicap_process_equipment_broad",
    "metrology_inspection_and_test_equipment": "lane_metrology_inspection_test_broad",
    "electronic_test_measurement_and_design_validation": "lane_test_measurement_validation_broad",
    "photonics_laser_and_precision_motion_equipment": "lane_photonics_laser_motion_broad",
    "machine_vision_and_factory_automation": "lane_machine_vision_automation_broad",
    "additive_manufacturing_and_digital_production": "lane_additive_digital_production_broad",
    "precision_sensing_positioning_and_control": "lane_precision_sensing_control_broad",
    "robotics_autonomous_and_simulation_review": "lane_robotics_autonomy_review_broad",
    "software_or_services_fit_review": "lane_software_services_review_broad",
    "production_technology_equipment_general_review": "lane_production_equipment_general_broad",
    "personal_computing_devices_and_peripherals": "lane_personal_computing_peripherals_broad",
    "enterprise_servers_and_data_center_systems": "lane_enterprise_servers_data_center_broad",
    "networking_hardware_and_appliances": "lane_networking_hardware_broad",
    "storage_hardware_and_subsystems": "lane_storage_hardware_broad",
    "communications_network_and_satellite_hardware": "lane_communications_network_hardware_broad",
    "quantum_and_specialized_compute_hardware": "lane_quantum_specialized_compute_broad",
    "drone_wearable_and_edge_device_review": "lane_drone_wearable_edge_review_broad",
    "computer_hardware_general_review": "lane_computer_hardware_general_broad",
    "aidc_barcode_rfid_and_mobile_office_devices": "lane_aidc_data_capture_broad",
    "pos_atm_self_service_and_payment_terminals": "lane_pos_atm_self_service_broad",
    "printing_labeling_and_output_devices": "lane_printing_labeling_output_broad",
    "digital_signage_interactive_display_and_presentation_systems": "lane_digital_signage_display_broad",
    "consumer_creation_and_desktop_office_devices": "lane_desktop_creation_devices_broad",
    "electronic_office_equipment_general_review": "lane_electronic_office_equipment_general_broad",
}

EXTERNAL_PRODUCT_SOURCE_SEEDS = [
    {
        "ticker": "CEREBRAS",
        "company_name": "Cerebras Systems",
        "product_name": "CS-3 system",
        "product_lane": "processors_and_accelerators",
        "product_lane_label": "Processors and Accelerators",
        "source_url": "https://www.cerebras.ai/system/",
        "keywords": ["CS-3", "Wafer Scale Engine", "AI workloads", "900,000 cores"],
        "product_description": "Cerebras CS-3 system is a wafer-scale AI accelerator system for large-scale AI training and inference.",
    },
    {
        "ticker": "CEREBRAS",
        "company_name": "Cerebras Systems",
        "product_name": "Wafer Scale Engine 3",
        "product_lane": "processors_and_accelerators",
        "product_lane_label": "Processors and Accelerators",
        "source_url": "https://www.cerebras.ai/product-chip",
        "keywords": ["Wafer Scale Engine 3", "WSE-3", "AI chip"],
        "product_description": "Cerebras Wafer Scale Engine 3 is an AI processor used in the CS-3 system.",
    },
    {
        "ticker": "AMD",
        "company_name": "Advanced Micro Devices, Inc.",
        "product_name": "AMD Instinct accelerators",
        "product_lane": "processors_and_accelerators",
        "product_lane_label": "Processors and Accelerators",
        "source_url": "https://www.amd.com/en/products/accelerators.html",
        "keywords": ["Instinct GPUs", "GPU Accelerators", "AI", "HPC"],
        "product_description": "AMD Instinct accelerators are data center GPU accelerators for AI and HPC workloads.",
    },
    {
        "ticker": "AMD",
        "company_name": "Advanced Micro Devices, Inc.",
        "product_name": "AMD EPYC server CPUs",
        "product_lane": "processors_and_accelerators",
        "product_lane_label": "Processors and Accelerators",
        "source_url": "https://www.amd.com/epyc",
        "keywords": ["EPYC", "Server CPUs", "data centers", "AI"],
        "product_description": "AMD EPYC server CPUs are data center processors for cloud, AI, enterprise and high-performance computing workloads.",
    },
    {
        "ticker": "NVDA",
        "company_name": "NVIDIA Corporation",
        "product_name": "NVIDIA Blackwell GPU Architecture",
        "product_lane": "processors_and_accelerators",
        "product_lane_label": "Processors and Accelerators",
        "source_url": "https://www.nvidia.com/en-us/data-center/",
        "keywords": ["Blackwell", "GPU Architecture", "accelerated computing"],
        "product_description": "NVIDIA Blackwell GPU Architecture is a data center GPU architecture for generative AI and accelerated computing.",
    },
    {
        "ticker": "NVDA",
        "company_name": "NVIDIA Corporation",
        "product_name": "NVIDIA Spectrum-X Networking Architecture",
        "product_lane": "connectivity_rf_optical_semiconductors",
        "product_lane_label": "Connectivity, RF and Optical Semiconductors",
        "source_url": "https://www.nvidia.com/en-us/data-center/",
        "keywords": ["Spectrum-X", "Ethernet switch", "SuperNIC", "AI training"],
        "product_description": "NVIDIA Spectrum-X combines Ethernet switching and SuperNIC products for AI data center networking.",
    },
    {
        "ticker": "MRVL",
        "company_name": "Marvell Technology, Inc.",
        "product_name": "Marvell Teralynx Ethernet switches",
        "product_lane": "connectivity_rf_optical_semiconductors",
        "product_lane_label": "Connectivity, RF and Optical Semiconductors",
        "source_url": "https://www.marvell.com/products/data-center-switches.html",
        "keywords": ["Teralynx", "Ethernet switch", "AI cloud", "data center"],
        "product_description": "Marvell Teralynx Ethernet switch devices target cloud, AI cluster and data center interconnect applications.",
    },
    {
        "ticker": "MRVL",
        "company_name": "Marvell Technology, Inc.",
        "product_name": "Marvell FastLinQ Ethernet controllers",
        "product_lane": "connectivity_rf_optical_semiconductors",
        "product_lane_label": "Connectivity, RF and Optical Semiconductors",
        "source_url": "https://www.marvell.com/products/ethernet-adapters-and-controllers/41000-ethernet-controllers.html",
        "keywords": ["FastLinQ", "Ethernet controllers", "25GbE", "10GbE"],
        "product_description": "Marvell FastLinQ Ethernet controllers support converged enterprise, cloud, telco and storage networking deployments.",
    },
    {
        "ticker": "AVGO",
        "company_name": "Broadcom Inc.",
        "product_name": "Broadcom RF front-end modules",
        "product_lane": "connectivity_rf_optical_semiconductors",
        "product_lane_label": "Connectivity, RF and Optical Semiconductors",
        "source_url": "https://investors.broadcom.com/news-releases/news-release-details/broadcom-introduces-fifem-worlds-first-wi-fi-rf-fem-filter",
        "keywords": ["RF front end module", "FiFEM", "Wi-Fi", "FBAR"],
        "product_description": "Broadcom RF front-end modules integrate filtering and RF front-end functions for Wi-Fi access point applications.",
    },
    {
        "ticker": "AVGO",
        "company_name": "Broadcom Inc.",
        "product_name": "Broadcom Ethernet switching silicon",
        "product_lane": "connectivity_rf_optical_semiconductors",
        "product_lane_label": "Connectivity, RF and Optical Semiconductors",
        "source_url": "https://docs.broadcom.com/doc/BC-0503EN",
        "keywords": ["RoboSwitch", "switches", "Fast Ethernet", "PHY"],
        "product_description": "Broadcom Ethernet switching silicon includes switch and PHY products for Ethernet connectivity.",
    },
    {
        "ticker": "SAMSUNG",
        "company_name": "Samsung Electronics",
        "product_name": "Samsung HBM and DRAM memory",
        "product_lane": "memory_and_storage_semiconductors",
        "product_lane_label": "Memory and Storage Semiconductors",
        "source_url": "https://semiconductor.samsung.com/dram/",
        "keywords": ["HBM", "DRAM", "memory", "data center"],
        "product_description": "Samsung HBM and DRAM memory products serve data center, AI, mobile and computing memory workloads.",
    },
    {
        "ticker": "SAMSUNG",
        "company_name": "Samsung Electronics",
        "product_name": "Samsung V-NAND SSDs",
        "product_lane": "memory_and_storage_semiconductors",
        "product_lane_label": "Memory and Storage Semiconductors",
        "source_url": "https://semiconductor.samsung.com/ssd/",
        "keywords": ["SSD", "V-NAND", "storage", "enterprise"],
        "product_description": "Samsung V-NAND SSDs are storage products based on NAND flash memory for enterprise and client workloads.",
    },
    {
        "ticker": "SKHYNIX",
        "company_name": "SK hynix Inc.",
        "product_name": "SK hynix HBM and DRAM memory",
        "product_lane": "memory_and_storage_semiconductors",
        "product_lane_label": "Memory and Storage Semiconductors",
        "source_url": "https://www.skhynix.com/",
        "keywords": ["HBM", "DRAM", "memory", "NAND"],
        "product_description": "SK hynix HBM and DRAM products are memory semiconductors for AI, data center and computing systems.",
    },
    {
        "ticker": "SKHYNIX",
        "company_name": "SK hynix Inc.",
        "product_name": "SK hynix NAND flash and SSDs",
        "product_lane": "memory_and_storage_semiconductors",
        "product_lane_label": "Memory and Storage Semiconductors",
        "source_url": "https://www.skhynix.com/",
        "keywords": ["NAND", "SSD", "storage", "memory"],
        "product_description": "SK hynix NAND flash and SSD products address data storage applications.",
    },
    {
        "ticker": "CHAINLINK",
        "company_name": "Chainlink Labs",
        "product_name": "Chainlink tokenized asset infrastructure",
        "product_lane": "ai_blockchain_infrastructure_software",
        "product_lane_label": "AI / Blockchain Infrastructure Software",
        "source_url": "https://chain.link/use-cases/tokenized-assets",
        "keywords": ["tokenized assets", "RWA", "blockchain", "CCIP"],
        "product_description": "Chainlink tokenized asset infrastructure supports tokenized asset workflows, cross-chain connectivity and blockchain oracle services.",
    },
    {
        "ticker": "CHAINLINK",
        "company_name": "Chainlink Labs",
        "product_name": "Chainlink CCIP",
        "product_lane": "ai_blockchain_infrastructure_software",
        "product_lane_label": "AI / Blockchain Infrastructure Software",
        "source_url": "https://chain.link/cross-chain",
        "keywords": ["CCIP", "cross-chain", "token", "blockchain"],
        "product_description": "Chainlink CCIP provides cross-chain messaging and token transfer infrastructure for blockchain applications.",
    },
    {
        "ticker": "INVERIS",
        "company_name": "InVeris Training Solutions",
        "product_name": "InVeris FATS virtual training simulators",
        "product_lane": "semiconductor_manufacturing_equipment",
        "product_lane_label": "Simulation and Training Systems",
        "source_url": "https://www.inveristraining.com/virtual-training/",
        "keywords": ["virtual training", "simulation", "simulator", "training"],
        "product_description": "InVeris virtual training simulators are simulation systems used for firearms and tactical training.",
    },
]

PEER_TIER_RANK = {
    "core_peer": 1,
    "partial_peer": 2,
    "adjacent_ecosystem": 3,
    "broad_reference": 4,
    "product_retrieval_candidate": 4,
    "external_reference": 4,
    "reject": 5,
}

EXTERNAL_REFERENCE_ONLY_TICKERS = {"CEREBRAS", "SAMSUNG", "SKHYNIX", "CHAINLINK", "INVERIS"}
LLM_REASONING_OVERRIDES: dict[str, dict[str, str]] | None = None

STRONG_RELATIONSHIP_TIERS = {
    "core_product_peer",
    "partial_product_peer",
    "official_reference_peer",
}
REVIEW_REFERENCE_RELATIONSHIP_TIERS = {
    "adjacent_ecosystem",
    "broad_reference_or_review",
    "reject_or_manual_review",
    "no_candidate",
}


def build_product_comparable_layers(fetch_external_sources: bool = True) -> dict[str, Any]:
    """Build product-comparable layer files."""
    products_by_subsector, all_products = load_named_products()
    manual_index = load_manual_accuracy_index()
    supplemental_products, source_manifest = build_supplemental_product_catalog(fetch_external_sources)
    official_site_products, official_site_summary = load_official_company_product_page_products()
    peer_products = [
        product
        for product in all_products
        if manual_allows_peer_candidate(product.get("ticker", ""), manual_index, product.get("subsector_code", ""))
    ]
    product_index = enrich_products(peer_products + supplemental_products + official_site_products)
    pair_index = build_company_pair_index()

    combined_records: list[dict[str, str]] = []
    combined_review_items: list[dict[str, Any]] = []
    summaries = []
    for config in SUBSECTORS:
        anchors = enrich_products(
            [
                product
                for product in all_products
                if manual_routes_anchor_to_subsector(product, config["code"], manual_index)
            ]
        )
        records, coverage, review_items = build_subsector_records(config, anchors, product_index, pair_index)
        hierarchy = build_hierarchy(anchors, records)
        payload = build_payload(config, anchors, records, coverage, review_items, hierarchy)

        write_json(config["dir"] / "outputs" / "product_comparable_layer.json", payload)
        write_csv(config["dir"] / "outputs" / "product_comparable_layer.csv", records, CSV_FIELDS)
        write_csv(
            config["dir"] / "outputs" / "product_comparable_strong_peer_layer.csv",
            strong_peer_records(records),
            CSV_FIELDS,
        )
        write_csv(
            config["dir"] / "outputs" / "product_comparable_review_reference_layer.csv",
            review_reference_records(records),
            CSV_FIELDS,
        )
        write_json(config["dir"] / "review" / "product_comparable_layer_review_queue.json", payload["review_queue"])
        write_csv(
            config["dir"] / "review" / "product_comparable_layer_review_queue.csv",
            flatten_review_items(review_items),
            ["ticker", "company_name", "revenue_source_name", "product_name", "review_type", "priority", "reason", "current_top_match"],
        )

        summaries.append({key: value for key, value in payload.items() if key not in {"records", "hierarchy", "review_queue"}})
        combined_records.extend(records)
        combined_review_items.extend(review_items)

    combined_hierarchy = build_hierarchy([product for product in product_index if not product.get("is_external_reference")], combined_records)
    combined_payload = {
        "layer_id": "technology_hardware_completed_subsectors_product_comparable_layer_v1",
        "status": "generated",
        "subsector_count": len(SUBSECTORS),
        "anchor_company_count": len({product["ticker"] for product in all_products}),
        "anchor_product_count": len(all_products),
        "manual_accuracy_peer_excluded_product_count": len(all_products) - len(peer_products),
        "supplemental_external_product_count": len(supplemental_products),
        "official_site_product_count": len(official_site_products),
        "product_comparable_record_count": len(combined_records),
        "strong_peer_product_comparable_record_count": len(strong_peer_records(combined_records)),
        "review_reference_product_comparable_record_count": len(review_reference_records(combined_records)),
        "subsector_summaries": summaries,
        "external_source_manifest": source_manifest,
        "official_site_product_catalog_summary": official_site_summary,
        "records": combined_records,
        "hierarchy": combined_hierarchy,
        "review_queue": {
            "queue_id": "technology_hardware_completed_subsectors_product_comparable_review_queue_v1",
            "status": "generated",
            "review_count": len(combined_review_items),
            "items": combined_review_items,
        },
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_layer.json", combined_payload)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_layer.csv", combined_records, CSV_FIELDS)
    write_csv(
        SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_strong_peer_layer.csv",
        strong_peer_records(combined_records),
        CSV_FIELDS,
    )
    write_csv(
        SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_review_reference_layer.csv",
        review_reference_records(combined_records),
        CSV_FIELDS,
    )
    write_json(SECTOR_DIR / "outputs" / "official_product_source_cache_manifest.json", source_manifest)
    write_json(SECTOR_DIR / "outputs" / "supplemental_external_product_catalog.json", {"products": supplemental_products})
    write_json(SECTOR_DIR / "outputs" / "official_site_product_supplement_catalog.json", {"products": official_site_products, "summary": official_site_summary})
    return combined_payload


def load_named_products() -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Load named-product layers for completed subsectors."""
    by_subsector: dict[str, list[dict[str, Any]]] = {}
    all_products = []
    for config in SUBSECTORS:
        payload = load_json(config["dir"] / "outputs" / "named_product_layer.json")
        records = [
            normalize_product_record(record, is_external_reference=False)
            for record in payload.get("records", [])
            if record.get("ticker") and record.get("product_name")
        ]
        by_subsector[config["code"]] = records
        all_products.extend(records)
    return by_subsector, all_products


def manual_routes_anchor_to_subsector(
    product: dict[str, Any],
    target_subsector_code: str,
    manual_index: dict[str, dict[str, str]],
) -> bool:
    """Return whether a product should anchor a target subsector after manual rerouting."""
    ticker = product.get("ticker", "").upper()
    source_code = str(product.get("subsector_code", ""))
    record = manual_record_for_subsector(ticker, source_code, manual_index)
    if source_code == target_subsector_code:
        return manual_allows_anchor_in_subsector(ticker, target_subsector_code, manual_index)
    if not record:
        return False
    return (
        record.get("manual_effective_scope_status") == "reclassify_to_technology_hardware_subsector"
        and record.get("corrected_subsector_code") == target_subsector_code
    )


def normalize_product_record(record: dict[str, Any], is_external_reference: bool) -> dict[str, Any]:
    """Normalize product records from named layer or external catalog."""
    product = dict(record)
    product["ticker"] = product.get("ticker", "").upper()
    product["normalized_product_name"] = normalize_text(product.get("product_name", ""))
    product["is_external_reference"] = is_external_reference
    product["product_uid"] = product.get("product_uid") or product_uid(product)
    return product


def build_supplemental_product_catalog(fetch_external_sources: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build official/external product supplement records with cache metadata."""
    products = []
    manifest_records = []
    for seed in EXTERNAL_PRODUCT_SOURCE_SEEDS:
        source_payload = fetch_source(seed) if fetch_external_sources else skipped_source(seed)
        manifest_records.append(source_payload)
        product = external_product_from_seed(seed, source_payload)
        products.append(product)
    manifest = {
        "manifest_id": "technology_hardware_official_product_source_cache_manifest_v1",
        "status": "generated",
        "source_count": len(manifest_records),
        "fetched_count": sum(1 for item in manifest_records if str(item.get("fetch_status", "")).startswith("fetched")),
        "cached_count": sum(1 for item in manifest_records if item.get("fetch_status") == "cached"),
        "failed_count": sum(1 for item in manifest_records if item.get("fetch_status") == "fetch_failed"),
        "sources": manifest_records,
    }
    return [normalize_product_record(product, is_external_reference=True) for product in products], manifest


def load_official_company_product_page_products() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load crawler-discovered official product pages as supplemental product records."""
    catalog_path = SECTOR_DIR / "outputs" / "official_company_product_page_catalog.json"
    if not catalog_path.exists():
        return [], {"status": "missing", "product_count": 0, "source_record_count": 0}

    catalog = load_json(catalog_path)
    products = []
    for record in catalog.get("records", []):
        candidates = split_field(record.get("product_name_candidates", ""))
        if not candidates:
            candidates = split_field(record.get("matched_existing_products", ""))
        for candidate in candidates[:4]:
            product_name = clean_official_candidate_name(candidate)
            if not product_name:
                continue
            products.append(
                normalize_product_record(
                    {
                        "subsector_code": first_split(record.get("subsector_codes", "")),
                        "subsector_label": first_split(record.get("subsector_labels", "")),
                        "ticker": record.get("ticker", ""),
                        "company_name": record.get("company_name", ""),
                        "company_id": record.get("company_id", ""),
                        "comparison_scope": "official_company_product_page_supplement",
                        "product_lane": "",
                        "product_lane_label": record.get("matched_categories", ""),
                        "revenue_source_rank": "",
                        "revenue_source_name": "Official product/solution page",
                        "product_name": product_name,
                        "product_description": record.get("evidence_snippet", "") or record.get("page_title", ""),
                        "granularity_level": official_product_granularity(product_name),
                        "coverage_status": "official_site_crawler_supplement",
                        "source_type": "official_company_product_page",
                        "extraction_method": "official_company_product_page_crawler",
                        "confidence": official_page_confidence(record),
                        "mapped_revenue_display": "",
                        "mapped_revenue_percent": "",
                        "evidence_source_id": f"official_site_{record.get('ticker', '').lower()}_{slugify(product_name)}",
                        "evidence_path": record.get("cache_text_path", ""),
                        "evidence_snippet": record.get("evidence_snippet", ""),
                        "source_url": record.get("source_url", ""),
                        "matched_terms": record.get("matched_terms", ""),
                        "review_flag": "official_site_product_page_crawler",
                    },
                    is_external_reference=False,
                )
            )
    products = list(dedupe_official_products(products).values())
    summary = {
        "status": "loaded",
        "source_record_count": len(catalog.get("records", [])),
        "company_count": catalog.get("company_count", 0),
        "companies_with_kept_product_pages": catalog.get("companies_with_kept_product_pages", 0),
        "product_count": len(products),
    }
    return products, summary


def clean_official_candidate_name(value: str) -> str:
    """Clean and filter official crawler product-name candidates."""
    clean = " ".join(str(value or "").split()).strip(" .,:;")
    if len(clean) < 4 or len(clean) > 110:
        return ""
    normalized = normalize_text(clean)
    if normalized in {"products", "solutions", "applications", "technologies", "services", "portfolio", "support"}:
        return ""
    return clean


def official_product_granularity(product_name: str) -> str:
    """Classify official crawler product granularity."""
    normalized = normalize_text(product_name)
    if any(token in normalized for token in ["platform", "system", "architecture", "software", "suite"]):
        return "named_product_or_platform"
    return "product_family"


def official_page_confidence(record: dict[str, Any]) -> str:
    """Return confidence for official crawler product records."""
    score = float(record.get("page_score") or 0)
    if score >= 0.8:
        return "0.86"
    if score >= 0.5:
        return "0.76"
    return "0.66"


def dedupe_official_products(products: list[dict[str, Any]]) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Dedupe official crawler product records."""
    output: dict[tuple[str, str, str], dict[str, Any]] = {}
    for product in products:
        key = (product.get("ticker", ""), product.get("normalized_product_name", ""), product.get("source_url", ""))
        current = output.get(key)
        if current is None or float(product.get("confidence") or 0) > float(current.get("confidence") or 0):
            output[key] = product
    return output


def split_field(value: str) -> list[str]:
    """Split pipe-delimited text fields."""
    return [part.strip() for part in str(value or "").split("|") if part.strip()]


def first_split(value: str) -> str:
    """Return first pipe-delimited value."""
    parts = split_field(value)
    return parts[0] if parts else ""


def fetch_source(seed: dict[str, Any]) -> dict[str, Any]:
    """Fetch a product page into local cache and return a compact source payload."""
    ticker = seed["ticker"].upper()
    slug = slugify(seed["product_name"])
    cache_dir = WEB_CACHE_DIR / ticker
    html_path = cache_dir / f"{slug}.html"
    text_path = cache_dir / f"{slug}.txt"

    if html_path.exists() and text_path.exists():
        text = text_path.read_text(encoding="utf-8", errors="ignore")
        return source_payload(seed, "cached", html_path, text_path, text, "")

    cache_dir.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        seed["source_url"],
        headers={
            "User-Agent": "Mozilla/5.0 product-mapping-research/1.0",
            "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.8,*/*;q=0.5",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=18) as response:
            raw = response.read()
            content_type = response.headers.get("content-type", "")
        html_path.write_bytes(raw)
        text = extract_text(raw, content_type)
        text_path.write_text(text, encoding="utf-8")
        return source_payload(seed, "fetched", html_path, text_path, text, "")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc) and "self-signed certificate" not in str(exc):
            return source_payload(seed, "fetch_failed", html_path, text_path, "", str(exc))
        try:
            with urllib.request.urlopen(request, timeout=18, context=ssl._create_unverified_context()) as response:
                raw = response.read()
                content_type = response.headers.get("content-type", "")
            html_path.write_bytes(raw)
            text = extract_text(raw, content_type)
            text_path.write_text(text, encoding="utf-8")
            return source_payload(seed, "fetched_unverified_ssl", html_path, text_path, text, str(exc))
        except (urllib.error.URLError, TimeoutError, OSError) as retry_exc:
            return source_payload(seed, "fetch_failed", html_path, text_path, "", f"{exc}; retry_without_ssl_verification={retry_exc}")


def skipped_source(seed: dict[str, Any]) -> dict[str, Any]:
    """Return a source payload when network fetching is disabled."""
    return {
        "ticker": seed["ticker"].upper(),
        "company_name": seed["company_name"],
        "product_name": seed["product_name"],
        "source_url": seed["source_url"],
        "fetch_status": "skipped",
        "cache_html_path": "",
        "cache_text_path": "",
        "matched_keyword": "",
        "evidence_snippet": "",
        "fetch_error": "",
    }


def source_payload(
    seed: dict[str, Any],
    status: str,
    html_path: Path,
    text_path: Path,
    text: str,
    error: str,
) -> dict[str, Any]:
    """Build a source payload from fetched/cached text."""
    matched_keyword, snippet = find_snippet(text, seed.get("keywords", []))
    return {
        "ticker": seed["ticker"].upper(),
        "company_name": seed["company_name"],
        "product_name": seed["product_name"],
        "source_url": seed["source_url"],
        "fetch_status": status,
        "cache_html_path": str(html_path.relative_to(BASE_DIR)) if html_path.exists() else "",
        "cache_text_path": str(text_path.relative_to(BASE_DIR)) if text_path.exists() else "",
        "matched_keyword": matched_keyword,
        "evidence_snippet": snippet,
        "fetch_error": error,
    }


def external_product_from_seed(seed: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """Convert one external source seed into a product record."""
    return {
        "subsector_code": "external",
        "subsector_label": "External Product Reference",
        "ticker": seed["ticker"].upper(),
        "company_name": seed["company_name"],
        "company_id": f"external_{seed['ticker'].lower()}",
        "comparison_scope": "external_official_product_reference",
        "product_lane": seed.get("product_lane", ""),
        "product_lane_label": seed.get("product_lane_label", ""),
        "revenue_source_rank": "",
        "revenue_source_name": "Official product page",
        "product_name": seed["product_name"],
        "product_description": source.get("evidence_snippet") or seed.get("product_description", ""),
        "granularity_level": "named_product_or_platform",
        "coverage_status": "official_external_reference",
        "source_type": "official_product_page",
        "extraction_method": "official_product_page_seed_fetch",
        "confidence": "0.84" if source.get("fetch_status") in {"fetched", "cached"} else "0.68",
        "mapped_revenue_display": "",
        "mapped_revenue_percent": "",
        "evidence_source_id": f"external_{seed['ticker'].lower()}_{slugify(seed['product_name'])}",
        "evidence_path": source.get("cache_text_path", ""),
        "evidence_snippet": source.get("evidence_snippet", ""),
        "source_url": seed["source_url"],
        "matched_terms": " | ".join(seed.get("keywords", [])),
        "review_flag": "external_official_product_reference",
    }


def enrich_products(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach categories and token sets to product records."""
    enriched = []
    for product in products:
        item = dict(product)
        categories = categorize_product(item)
        item["_categories"] = sorted(categories)
        item["_tokens"] = product_tokens(item)
        item["_product_quality"] = product_quality(item)
        enriched.append(item)
    return enriched


def build_company_pair_index() -> dict[tuple[str, str], dict[str, Any]]:
    """Build undirected company pair signals from human, NLP, and source-backed comparisons."""
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for config in SUBSECTORS:
        base = config["dir"]
        add_human_pairs(index, load_optional_json(base / "outputs" / "human_validated_comparable_map.json"))
        add_nlp_pairs(index, load_optional_json(base / "outputs" / "nlp_comparable_candidates.json"))
        add_source_backed_pairs(index, load_optional_json(base / "outputs" / "source_backed_full_pipeline.json"))
    return index


def add_human_pairs(index: dict[tuple[str, str], dict[str, Any]], payload: dict[str, Any]) -> None:
    """Add human-validated pairs."""
    for pair in payload.get("pair_records", []):
        ticker_a = pair.get("ticker_a", "").upper()
        ticker_b = pair.get("ticker_b", "").upper()
        if not ticker_a or not ticker_b or pair.get("peer_tier") == "reject":
            continue
        signal = {
            "source": "human_validated_comparable_map",
            "score": float(pair.get("pipeline_weight") or 0.7),
            "peer_tier": pair.get("peer_tier", ""),
            "peer_tier_rank": int(pair.get("peer_tier_rank") or PEER_TIER_RANK.get(pair.get("peer_tier", ""), 4)),
            "product_peer_eligible": bool(pair.get("product_peer_eligible")),
            "review_reason": pair.get("review_reason", ""),
            "relationship_strength": pair.get("relationship_strength", ""),
        }
        merge_pair_signal(index, ticker_a, ticker_b, signal)


def add_nlp_pairs(index: dict[tuple[str, str], dict[str, Any]], payload: dict[str, Any]) -> None:
    """Add NLP comparable pairs."""
    for candidate in payload.get("candidate_records", []):
        ticker_a = candidate.get("anchor_ticker", "").upper()
        ticker_b = candidate.get("peer_ticker", "").upper()
        if not ticker_a or not ticker_b:
            continue
        if candidate.get("peer_tier") == "reject" or candidate.get("product_peer_eligible_after_human_review") is False:
            continue
        score = float(candidate.get("hybrid_score") or 0)
        if score < 0.40 and not candidate.get("matches_existing_rule_candidate"):
            continue
        signal = {
            "source": "nlp_comparable_candidates",
            "score": min(1.0, score),
            "peer_tier": candidate.get("peer_tier", "product_retrieval_candidate"),
            "peer_tier_rank": int(candidate.get("peer_tier_rank") or PEER_TIER_RANK.get(candidate.get("peer_tier", ""), 4)),
            "product_peer_eligible": candidate.get("product_peer_eligible_after_human_review") is not False,
            "review_reason": first_text(candidate.get("rationale", [])) or candidate.get("comparison_basis", ""),
            "relationship_strength": candidate.get("human_relationship_strength", ""),
        }
        merge_pair_signal(index, ticker_a, ticker_b, signal)


def add_source_backed_pairs(index: dict[tuple[str, str], dict[str, Any]], payload: dict[str, Any]) -> None:
    """Add source-backed first-pass comparison pairs."""
    for record in payload.get("comparison_records", []):
        anchor_ticker = ticker_from_company_id(record.get("anchor_company_id", ""))
        peer_ticker = ticker_from_company_id(record.get("peer_company_id", ""))
        if not anchor_ticker or not peer_ticker:
            continue
        score = float(record.get("confidence_score") or 0.45)
        signal = {
            "source": "source_backed_full_pipeline",
            "score": min(1.0, score),
            "peer_tier": record.get("candidate_tier", "") or "product_retrieval_candidate",
            "peer_tier_rank": PEER_TIER_RANK.get(record.get("candidate_tier", ""), 4),
            "product_peer_eligible": True,
            "review_reason": record.get("rationale", ""),
            "relationship_strength": "",
        }
        merge_pair_signal(index, anchor_ticker, peer_ticker, signal)


def merge_pair_signal(index: dict[tuple[str, str], dict[str, Any]], ticker_a: str, ticker_b: str, signal: dict[str, Any]) -> None:
    """Merge an undirected company pair signal, keeping the strongest one."""
    key = tuple(sorted((ticker_a.upper(), ticker_b.upper())))
    current = index.get(key)
    if current is None or pair_signal_rank(signal) < pair_signal_rank(current):
        index[key] = signal


def pair_signal_rank(signal: dict[str, Any]) -> tuple[int, int, float]:
    """Rank pair signals by human/source strength."""
    source_rank = {
        "human_validated_comparable_map": 1,
        "nlp_comparable_candidates": 2,
        "source_backed_full_pipeline": 3,
    }.get(signal.get("source", ""), 9)
    return (source_rank, int(signal.get("peer_tier_rank") or 9), -float(signal.get("score") or 0))


def build_subsector_records(
    config: dict[str, Any],
    anchors: list[dict[str, Any]],
    product_index: list[dict[str, Any]],
    pair_index: dict[tuple[str, str], dict[str, Any]],
) -> tuple[list[dict[str, str]], dict[str, Any], list[dict[str, Any]]]:
    """Build product comparable rows for one anchor subsector."""
    candidate_lookup = build_candidate_lookup(product_index)
    records = []
    review_items = []
    covered_products = set()
    products_with_valid_peer = set()
    for anchor in anchors:
        anchor_uid = anchor["product_uid"]
        candidates = candidate_products_for(anchor, candidate_lookup, product_index, pair_index)
        scored = [
            build_scored_pair(anchor, peer, pair_index)
            for peer in candidates
            if peer["ticker"] != anchor["ticker"]
        ]
        scored = [item for item in scored if item["score"] >= min_score_for(item)]
        scored.sort(key=lambda item: (-item["score"], item["peer"]["ticker"], item["peer"]["product_name"]))
        top = dedupe_scored_pairs(scored)[:8]
        if top:
            covered_products.add(anchor_uid)
            products_with_valid_peer.add(anchor_uid)
            for item in top:
                records.append(build_output_record(config, anchor, item))
            if top[0]["review_status"] != "human_validated" and top[0]["score"] < 0.58:
                review_items.append(review_item(anchor, "low_confidence_top_match", "medium", top[0]))
        else:
            covered_products.add(anchor_uid)
            no_peer = build_no_peer_record(config, anchor)
            records.append(no_peer)
            review_items.append(review_item(anchor, "no_product_peer_candidate", "high", None))

    coverage = {
        "anchor_product_count": len(anchors),
        "anchor_products_with_output_rows": len(covered_products),
        "anchor_products_with_valid_peer_candidates": len(products_with_valid_peer),
        "anchor_product_output_coverage_rate": round(len(covered_products) / len(anchors), 6) if anchors else 0,
        "anchor_product_valid_peer_candidate_rate": round(len(products_with_valid_peer) / len(anchors), 6) if anchors else 0,
    }
    return records, coverage, review_items


def build_candidate_lookup(products: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Build lane/category/ticker lookup for candidate retrieval."""
    lookup = {"category": defaultdict(list), "lane": defaultdict(list), "ticker": defaultdict(list)}
    for product in products:
        lookup["ticker"][product["ticker"]].append(product)
        if product.get("product_lane"):
            lookup["lane"][product["product_lane"]].append(product)
        for category in product.get("_categories", []):
            lookup["category"][category].append(product)
    return lookup


def candidate_products_for(
    anchor: dict[str, Any],
    lookup: dict[str, dict[str, list[dict[str, Any]]]],
    product_index: list[dict[str, Any]],
    pair_index: dict[tuple[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return candidate peer product records for an anchor product."""
    candidates: dict[str, dict[str, Any]] = {}
    for category in anchor.get("_categories", []):
        for product in lookup["category"].get(category, []):
            candidates[product["product_uid"]] = product
    for product in lookup["lane"].get(anchor.get("product_lane", ""), []):
        candidates[product["product_uid"]] = product

    paired_tickers = {
        ticker_b if ticker_a == anchor["ticker"] else ticker_a
        for ticker_a, ticker_b in pair_index
        if anchor["ticker"] in {ticker_a, ticker_b}
    }
    for ticker in paired_tickers:
        for product in lookup["ticker"].get(ticker, []):
            candidates[product["product_uid"]] = product

    if len(candidates) < 10:
        for product in product_index:
            if product.get("_categories") and set(product["_categories"]) & set(anchor.get("_categories", [])):
                candidates[product["product_uid"]] = product
    return [product for uid, product in candidates.items() if uid != anchor["product_uid"]]


def build_scored_pair(anchor: dict[str, Any], peer: dict[str, Any], pair_index: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    """Score one product-to-product candidate."""
    pair_signal = pair_index.get(tuple(sorted((anchor["ticker"], peer["ticker"]))))
    shared_categories = sorted(set(anchor.get("_categories", [])) & set(peer.get("_categories", [])))
    shared_terms = sorted(anchor.get("_tokens", set()) & peer.get("_tokens", set()))
    category_score = category_similarity(anchor, peer)
    token_score = token_similarity(anchor, peer)
    lane_score = lane_similarity(anchor, peer)
    company_score = float(pair_signal.get("score") or 0) if pair_signal else 0.0
    external_bonus = 0.10 if peer.get("is_external_reference") else 0.0
    exact_bonus = 0.08 if anchor.get("normalized_product_name") == peer.get("normalized_product_name") else 0.0
    quality_score = min(anchor.get("_product_quality", 0.5), peer.get("_product_quality", 0.5))
    score = (
        0.46 * category_score
        + 0.22 * token_score
        + 0.08 * lane_score
        + 0.14 * company_score
        + 0.10 * quality_score
        + min(external_bonus, 0.06)
        + exact_bonus
    )
    if pair_signal and pair_signal.get("source") == "human_validated_comparable_map" and pair_signal.get("product_peer_eligible"):
        score += 0.06
    if not shared_categories and token_score < 0.18:
        score *= 0.68
    if anchor.get("granularity_level") == "business_line_or_generic_product" or peer.get("granularity_level") == "business_line_or_generic_product":
        score -= 0.04
    score += source_specificity_adjustment(anchor, peer)
    score = min(0.98, round(score, 4))
    comparison_type = comparison_type_for(peer, pair_signal)
    review_status = review_status_for(score, comparison_type, pair_signal)
    return {
        "anchor": anchor,
        "peer": peer,
        "pair_signal": pair_signal or {},
        "score": score,
        "shared_categories": shared_categories,
        "shared_terms": shared_terms[:12],
        "comparison_type": comparison_type,
        "review_status": review_status,
    }


def min_score_for(scored: dict[str, Any]) -> float:
    """Return minimum product-pair score threshold."""
    if not scored["shared_categories"] and len(scored["shared_terms"]) < 2:
        return 0.62
    if scored["peer"].get("is_external_reference"):
        return 0.42
    if scored["pair_signal"].get("source") == "human_validated_comparable_map":
        return 0.38
    if scored["pair_signal"].get("source") == "nlp_comparable_candidates":
        return 0.42
    return 0.48


def source_specificity_adjustment(anchor: dict[str, Any], peer: dict[str, Any]) -> float:
    """Down-rank generated catalog products versus filing/official named products."""
    adjustment = 0.0
    for side in (anchor, peer):
        source_type = side.get("source_type", "")
        if source_type == "official_product_page":
            adjustment += 0.04
        elif source_type in {"revenue_product_record", "important_product_name"}:
            adjustment += 0.03
        elif source_type == "matched_term_expansion":
            adjustment -= 0.03
        elif source_type == "source_backed_lane_catalog":
            adjustment -= 0.14
        elif source_type == "lane_definition_fallback":
            adjustment -= 0.20
    if (
        anchor.get("source_type") == "source_backed_lane_catalog"
        and peer.get("source_type") == "source_backed_lane_catalog"
        and anchor.get("normalized_product_name") == peer.get("normalized_product_name")
    ):
        adjustment += 0.10
    return adjustment


def dedupe_scored_pairs(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dedupe top matches by peer ticker and product name."""
    output = []
    seen = set()
    for item in scored:
        key = (item["peer"]["ticker"], item["peer"]["normalized_product_name"])
        if key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


def build_output_record(config: dict[str, Any], anchor: dict[str, Any], item: dict[str, Any]) -> dict[str, str]:
    """Build one flat product-comparable row."""
    peer = item["peer"]
    pair_signal = item["pair_signal"]
    reasoning = reason_product_pair(anchor, peer, item)
    review_flag = build_review_flag(item)
    return {
        "anchor_subsector_code": config["code"],
        "anchor_subsector_label": config["label"],
        "anchor_ticker": anchor.get("ticker", ""),
        "anchor_company_name": anchor.get("company_name", ""),
        "anchor_company_id": anchor.get("company_id", ""),
        "anchor_revenue_source_rank": anchor.get("revenue_source_rank", ""),
        "anchor_revenue_source_name": anchor.get("revenue_source_name", ""),
        "anchor_revenue_display": anchor.get("mapped_revenue_display", ""),
        "anchor_revenue_percent": anchor.get("mapped_revenue_percent", ""),
        "anchor_revenue_percent_raw": anchor.get("mapped_revenue_percent_raw", ""),
        "anchor_revenue_percent_calculated": anchor.get("mapped_revenue_percent_calculated", ""),
        "anchor_revenue_percent_source": anchor.get("mapped_revenue_percent_source", ""),
        "anchor_product_name": anchor.get("product_name", ""),
        "anchor_product_description": anchor.get("product_description", ""),
        "anchor_product_lane": anchor.get("product_lane", ""),
        "anchor_product_lane_label": anchor.get("product_lane_label", ""),
        "anchor_product_granularity": anchor.get("granularity_level", ""),
        "anchor_product_categories": join_list(anchor.get("_categories", [])),
        "peer_ticker": peer.get("ticker", ""),
        "peer_company_name": peer.get("company_name", ""),
        "peer_company_id": peer.get("company_id", ""),
        "peer_is_external_reference": str(bool(peer.get("is_external_reference"))),
        "peer_revenue_source_rank": peer.get("revenue_source_rank", ""),
        "peer_revenue_source_name": peer.get("revenue_source_name", ""),
        "peer_revenue_display": peer.get("mapped_revenue_display", ""),
        "peer_revenue_percent": peer.get("mapped_revenue_percent", ""),
        "peer_revenue_percent_raw": peer.get("mapped_revenue_percent_raw", ""),
        "peer_revenue_percent_calculated": peer.get("mapped_revenue_percent_calculated", ""),
        "peer_revenue_percent_source": peer.get("mapped_revenue_percent_source", ""),
        "peer_product_name": peer.get("product_name", ""),
        "peer_product_description": peer.get("product_description", ""),
        "peer_product_lane": peer.get("product_lane", ""),
        "peer_product_lane_label": peer.get("product_lane_label", ""),
        "peer_product_granularity": peer.get("granularity_level", ""),
        "peer_product_categories": join_list(peer.get("_categories", [])),
        "product_similarity_score": f"{item['score']:.4f}",
        "confidence_label": confidence_label(item["score"]),
        "comparison_type": item["comparison_type"],
        "peer_tier": pair_signal.get("peer_tier", "external_reference" if peer.get("is_external_reference") else "product_retrieval_candidate"),
        "peer_tier_rank": str(pair_signal.get("peer_tier_rank", PEER_TIER_RANK.get(pair_signal.get("peer_tier", ""), 4))),
        "company_pair_signal_source": pair_signal.get("source", "official_external_product_reference" if peer.get("is_external_reference") else "product_category_retrieval"),
        "company_pair_score": f"{float(pair_signal.get('score') or 0):.4f}" if pair_signal else "",
        "shared_categories": join_list(item["shared_categories"]),
        "shared_terms": join_list(item["shared_terms"]),
        "match_reason": match_reason(anchor, peer, item),
        "reasoning_method": reasoning["reasoning_method"],
        "product_relationship_tier": reasoning["product_relationship_tier"],
        "reasoning_decision": reasoning["reasoning_decision"],
        "reasoning_confidence": reasoning["reasoning_confidence"],
        "reasoning_summary": reasoning["reasoning_summary"],
        "review_status": item["review_status"],
        "review_flag": review_flag,
        "anchor_evidence_path": anchor.get("evidence_path", ""),
        "anchor_evidence_snippet": anchor.get("evidence_snippet", ""),
        "peer_evidence_path": peer.get("evidence_path", ""),
        "peer_evidence_snippet": peer.get("evidence_snippet", ""),
        "peer_source_url": peer.get("source_url", ""),
        "company_pair_review_reason": pair_signal.get("review_reason", ""),
    }


def build_no_peer_record(config: dict[str, Any], anchor: dict[str, Any]) -> dict[str, str]:
    """Build a no-peer row so every product is visible in the output."""
    row = {field: "" for field in CSV_FIELDS}
    row.update(
        {
            "anchor_subsector_code": config["code"],
            "anchor_subsector_label": config["label"],
            "anchor_ticker": anchor.get("ticker", ""),
            "anchor_company_name": anchor.get("company_name", ""),
            "anchor_company_id": anchor.get("company_id", ""),
            "anchor_revenue_source_rank": anchor.get("revenue_source_rank", ""),
            "anchor_revenue_source_name": anchor.get("revenue_source_name", ""),
            "anchor_revenue_display": anchor.get("mapped_revenue_display", ""),
            "anchor_revenue_percent": anchor.get("mapped_revenue_percent", ""),
            "anchor_revenue_percent_raw": anchor.get("mapped_revenue_percent_raw", ""),
            "anchor_revenue_percent_calculated": anchor.get("mapped_revenue_percent_calculated", ""),
            "anchor_revenue_percent_source": anchor.get("mapped_revenue_percent_source", ""),
            "anchor_product_name": anchor.get("product_name", ""),
            "anchor_product_description": anchor.get("product_description", ""),
            "anchor_product_lane": anchor.get("product_lane", ""),
            "anchor_product_lane_label": anchor.get("product_lane_label", ""),
            "anchor_product_granularity": anchor.get("granularity_level", ""),
            "anchor_product_categories": join_list(anchor.get("_categories", [])),
            "comparison_type": "no_product_peer_candidate",
            "reasoning_method": reasoning_method_label(),
            "product_relationship_tier": "no_candidate",
            "reasoning_decision": "manual_peer_needed",
            "reasoning_confidence": "0.00",
            "reasoning_summary": "No product-level peer candidate passed the current similarity threshold.",
            "review_status": "human_review_required",
            "review_flag": "no_product_peer_candidate",
            "match_reason": "No product-level peer candidate passed the current similarity threshold.",
            "anchor_evidence_path": anchor.get("evidence_path", ""),
            "anchor_evidence_snippet": anchor.get("evidence_snippet", ""),
        }
    )
    return row


def build_payload(
    config: dict[str, Any],
    anchors: list[dict[str, Any]],
    records: list[dict[str, str]],
    coverage: dict[str, Any],
    review_items: list[dict[str, Any]],
    hierarchy: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a subsector JSON payload."""
    comparison_counts = Counter(row.get("comparison_type", "") for row in records)
    confidence_counts = Counter(row.get("confidence_label", "") for row in records)
    relationship_counts = Counter(row.get("product_relationship_tier", "") for row in records)
    return {
        "layer_id": f"{config['code']}_{slugify(config['label'])}_product_comparable_layer_v1",
        "status": "generated",
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "anchor_company_count": len({product["ticker"] for product in anchors}),
        **coverage,
        "product_comparable_record_count": len(records),
        "strong_peer_product_comparable_record_count": len(strong_peer_records(records)),
        "review_reference_product_comparable_record_count": len(review_reference_records(records)),
        "comparison_type_counts": dict(sorted(comparison_counts.items())),
        "confidence_label_counts": dict(sorted(confidence_counts.items())),
        "product_relationship_tier_counts": dict(sorted(relationship_counts.items())),
        "review_count": len(review_items),
        "records": records,
        "hierarchy": hierarchy,
        "review_queue": {
            "queue_id": f"{config['code']}_{slugify(config['label'])}_product_comparable_review_queue_v1",
            "status": "generated",
            "review_count": len(review_items),
            "items": review_items,
        },
    }


def build_hierarchy(anchors: list[dict[str, Any]], records: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Build Company -> Revenue Source -> Product -> Comparable Products hierarchy."""
    comparable_by_anchor: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in records:
        key = (
            row.get("anchor_ticker", ""),
            row.get("anchor_revenue_source_rank", ""),
            normalize_text(row.get("anchor_product_name", "")),
        )
        comparable_by_anchor[key].append(row)

    companies: dict[str, dict[str, Any]] = {}
    for anchor in anchors:
        ticker = anchor["ticker"]
        company = companies.setdefault(
            ticker,
            {
                "ticker": ticker,
                "company_name": anchor.get("company_name", ""),
                "company_id": anchor.get("company_id", ""),
                "revenue_sources": {},
            },
        )
        source_key = anchor.get("revenue_source_rank", "") or anchor.get("revenue_source_name", "")
        revenue_source = company["revenue_sources"].setdefault(
            source_key,
            {
                "rank": anchor.get("revenue_source_rank", ""),
                "name": anchor.get("revenue_source_name", ""),
                "revenue_display": anchor.get("mapped_revenue_display", ""),
                "revenue_percent": anchor.get("mapped_revenue_percent", ""),
                "revenue_percent_raw": anchor.get("mapped_revenue_percent_raw", ""),
                "revenue_percent_calculated": anchor.get("mapped_revenue_percent_calculated", ""),
                "revenue_percent_source": anchor.get("mapped_revenue_percent_source", ""),
                "products": [],
            },
        )
        key = (ticker, anchor.get("revenue_source_rank", ""), normalize_text(anchor.get("product_name", "")))
        comparable_products = [
            {
                "peer_ticker": row.get("peer_ticker", ""),
                "peer_company_name": row.get("peer_company_name", ""),
                "peer_product_name": row.get("peer_product_name", ""),
                "score": row.get("product_similarity_score", ""),
                "confidence_label": row.get("confidence_label", ""),
                "comparison_type": row.get("comparison_type", ""),
                "review_status": row.get("review_status", ""),
            }
            for row in comparable_by_anchor.get(key, [])
            if row.get("peer_product_name")
        ]
        revenue_source["products"].append(
            {
                "product_name": anchor.get("product_name", ""),
                "product_description": anchor.get("product_description", ""),
                "product_granularity": anchor.get("granularity_level", ""),
                "product_categories": anchor.get("_categories", []),
                "comparable_products": comparable_products,
            }
        )

    output = []
    for company in sorted(companies.values(), key=lambda item: item["ticker"]):
        revenue_sources = list(company["revenue_sources"].values())
        revenue_sources.sort(key=lambda item: int(item["rank"]) if str(item["rank"]).isdigit() else 99)
        company["revenue_sources"] = revenue_sources
        output.append(company)
    return output


def review_item(anchor: dict[str, Any], review_type: str, priority: str, top_match: dict[str, Any] | None) -> dict[str, Any]:
    """Build one product-comparable review queue item."""
    return {
        "ticker": anchor.get("ticker", ""),
        "company_name": anchor.get("company_name", ""),
        "revenue_source_rank": anchor.get("revenue_source_rank", ""),
        "revenue_source_name": anchor.get("revenue_source_name", ""),
        "product_name": anchor.get("product_name", ""),
        "product_categories": anchor.get("_categories", []),
        "review_type": review_type,
        "priority": priority,
        "reason": review_reason_text(review_type, top_match),
        "current_top_match": top_match_label(top_match),
    }


def flatten_review_items(items: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Flatten review items for CSV output."""
    return [
        {
            "ticker": item.get("ticker", ""),
            "company_name": item.get("company_name", ""),
            "revenue_source_name": item.get("revenue_source_name", ""),
            "product_name": item.get("product_name", ""),
            "review_type": item.get("review_type", ""),
            "priority": item.get("priority", ""),
            "reason": item.get("reason", ""),
            "current_top_match": item.get("current_top_match", ""),
        }
        for item in items
    ]


def categorize_product(product: dict[str, Any]) -> set[str]:
    """Assign one or more product-function categories."""
    parts = [product.get("product_name", ""), product.get("matched_terms", "")]
    if product.get("is_external_reference"):
        parts.extend([product.get("product_description", ""), product.get("evidence_snippet", "")])
    text = " ".join(parts).lower()
    categories = {
        category
        for category, keywords in PRODUCT_CATEGORY_KEYWORDS.items()
        if any(keyword_matches(text, keyword) for keyword in keywords)
    }
    if not categories:
        categories.add(LANE_FALLBACK_CATEGORY.get(product.get("product_lane", ""), product.get("product_lane", "") or "uncategorized_product"))
    if not categories:
        categories.add(product.get("product_lane", "") or "uncategorized_product")
    return categories


def keyword_matches(text: str, keyword: str) -> bool:
    """Return whether a category keyword matches product text."""
    if re.fullmatch(r"[a-z0-9]+", keyword):
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
    return keyword in text


def product_tokens(product: dict[str, Any]) -> set[str]:
    """Build product token set."""
    parts = [product.get("product_name", ""), product.get("matched_terms", "")]
    if product.get("is_external_reference"):
        parts.append(product.get("product_description", ""))
    text = " ".join(parts).lower()
    return {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9+\-]{1,}", text)
        if token not in {"and", "the", "for", "with", "into", "from", "that", "this", "are", "its", "products", "offerings"}
    }


def product_quality(product: dict[str, Any]) -> float:
    """Return a quality score for product-name specificity."""
    granularity = product.get("granularity_level", "")
    source_type = product.get("source_type", "")
    score = {
        "named_product_or_platform": 0.95,
        "product_family": 0.78,
        "service_line": 0.70,
        "business_line_or_generic_product": 0.48,
        "lane_definition_fallback": 0.42,
    }.get(granularity, 0.60)
    if source_type == "official_product_page":
        score = max(score, 0.90)
    elif source_type in {"revenue_product_record", "important_product_name"}:
        score = max(score, 0.84)
    elif source_type == "matched_term_expansion":
        score = min(score, 0.72)
    elif source_type == "source_backed_lane_catalog":
        score = min(score, 0.52)
    elif source_type == "lane_definition_fallback":
        score = min(score, 0.42)
    return score


def category_similarity(anchor: dict[str, Any], peer: dict[str, Any]) -> float:
    """Return category Jaccard similarity."""
    a = set(anchor.get("_categories", []))
    b = set(peer.get("_categories", []))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def token_similarity(anchor: dict[str, Any], peer: dict[str, Any]) -> float:
    """Return token Jaccard similarity with cap."""
    a = set(anchor.get("_tokens", set()))
    b = set(peer.get("_tokens", set()))
    if not a or not b:
        return 0.0
    return min(1.0, len(a & b) / max(1, min(len(a), len(b))))


def lane_similarity(anchor: dict[str, Any], peer: dict[str, Any]) -> float:
    """Return lane compatibility score."""
    if anchor.get("product_lane") and anchor.get("product_lane") == peer.get("product_lane"):
        return 1.0 if set(anchor.get("_categories", [])) & set(peer.get("_categories", [])) else 0.35
    if set(anchor.get("_categories", [])) & set(peer.get("_categories", [])):
        return 0.55
    return 0.0


def comparison_type_for(peer: dict[str, Any], pair_signal: dict[str, Any] | None) -> str:
    """Classify comparison source type."""
    if pair_signal and pair_signal.get("source") == "human_validated_comparable_map" and pair_signal.get("product_peer_eligible"):
        return "human_validated_product_peer"
    if pair_signal and pair_signal.get("source") == "nlp_comparable_candidates":
        return "nlp_supported_product_peer"
    if pair_signal and pair_signal.get("source") == "source_backed_full_pipeline":
        return "source_backed_company_pair_product_match"
    if peer.get("is_external_reference"):
        return "official_external_product_reference"
    return "product_category_retrieval_candidate"


def review_status_for(score: float, comparison_type: str, pair_signal: dict[str, Any] | None) -> str:
    """Classify review status."""
    if comparison_type == "human_validated_product_peer" and score >= 0.45:
        return "human_validated"
    if comparison_type in {"nlp_supported_product_peer", "source_backed_company_pair_product_match"} and score >= 0.60:
        return "model_supported"
    if score >= 0.72:
        return "high_confidence_model_supported"
    return "human_review_recommended"


def build_review_flag(item: dict[str, Any]) -> str:
    """Return product-comparable row review flag."""
    flags = []
    if item["review_status"] == "human_review_recommended":
        flags.append("human_review_recommended")
    if item["score"] < 0.50:
        flags.append("low_product_similarity_score")
    if item["comparison_type"] == "product_category_retrieval_candidate":
        flags.append("retrieval_only_no_company_pair_signal")
    concrete_categories = {category for category in item["shared_categories"] if not category.startswith("lane_")}
    if concrete_categories == {"software_platform"} and item["comparison_type"] == "product_category_retrieval_candidate":
        flags.append("broad_software_platform_match")
    if item["peer"].get("is_external_reference"):
        flags.append("official_product_page_supplement")
        if item["peer"].get("ticker") in EXTERNAL_REFERENCE_ONLY_TICKERS:
            flags.append("external_reference_not_in_company_universe")
    if item["anchor"].get("source_type") == "source_backed_lane_catalog" or item["peer"].get("source_type") == "source_backed_lane_catalog":
        flags.append("generated_product_catalog_match")
    if not item["shared_categories"]:
        flags.append("no_shared_product_category")
    return " | ".join(flags)


def reason_product_pair(anchor: dict[str, Any], peer: dict[str, Any], item: dict[str, Any]) -> dict[str, str]:
    """Apply deterministic structured reasoning to a product pair."""
    override = get_llm_reasoning_override(anchor, peer)
    if override:
        return {
            "reasoning_method": override.get("reasoning_method", "openai_llm_reasoning_override"),
            "product_relationship_tier": override.get("product_relationship_tier", ""),
            "reasoning_decision": override.get("reasoning_decision", ""),
            "reasoning_confidence": override.get("reasoning_confidence", ""),
            "reasoning_summary": override.get("reasoning_summary", ""),
        }

    shared_categories = set(item.get("shared_categories", []))
    concrete_categories = {category for category in shared_categories if not category.startswith("lane_")}
    score = float(item.get("score") or 0)
    comparison_type = item.get("comparison_type", "")
    retrieval_only = comparison_type == "product_category_retrieval_candidate"
    official = peer.get("source_type") in {"official_product_page", "official_company_product_page"}
    generated_catalog = (
        anchor.get("source_type") in {"source_backed_lane_catalog", "lane_definition_fallback"}
        or peer.get("source_type") in {"source_backed_lane_catalog", "lane_definition_fallback"}
    )
    same_lane = anchor.get("product_lane") and anchor.get("product_lane") == peer.get("product_lane")
    broad_software_only = concrete_categories == {"software_platform"} and retrieval_only
    specific_enough_pair = not (
        anchor.get("granularity_level") in {"business_line_or_generic_product", "lane_definition_fallback"}
        or peer.get("granularity_level") in {"business_line_or_generic_product", "lane_definition_fallback"}
    )

    if not shared_categories and score < 0.55:
        tier = "reject_or_manual_review"
        decision = "review_or_reject"
        confidence = min(0.60, score)
        reason = "No shared product-function category and similarity score is low."
    elif broad_software_only:
        tier = "broad_reference_or_review"
        decision = "manual_review"
        confidence = min(0.68, score)
        reason = "Software/platform category overlap is too broad without company-pair or exact product evidence."
    elif concrete_categories and score >= 0.74 and not generated_catalog and not retrieval_only and specific_enough_pair:
        tier = "core_product_peer"
        decision = "keep_core"
        confidence = min(0.94, score + 0.08)
        reason = "Shared concrete product category, strong score, and supported by company-pair or official evidence."
    elif concrete_categories and score >= 0.62 and not generated_catalog:
        tier = "partial_product_peer"
        decision = "keep_partial"
        confidence = min(0.88, score + 0.04)
        reason = "Shared concrete product category, but product scope or evidence strength is not enough for core peer."
    elif concrete_categories and official and score >= 0.50:
        tier = "official_reference_peer"
        decision = "use_as_reference"
        confidence = min(0.82, score + 0.08)
        reason = "Official product-page evidence supports product-function overlap; use as a reference unless manually promoted."
    elif same_lane and score >= 0.50:
        tier = "adjacent_ecosystem"
        decision = "keep_adjacent_or_review"
        confidence = min(0.76, score + 0.03)
        reason = "Same product lane but match is broad or generated from catalog/fallback products."
    else:
        tier = "broad_reference_or_review"
        decision = "manual_review"
        confidence = min(0.68, score)
        reason = "Product overlap exists, but evidence is retrieval-only, broad, or low-confidence."

    if retrieval_only and decision.startswith("keep"):
        decision = "manual_review_before_keep"
        reason += " Retrieval-only match has no company-pair signal."
    if generated_catalog and tier in {"core_product_peer", "partial_product_peer"}:
        tier = "partial_product_peer"
        decision = "manual_review_before_keep"
        reason += " At least one side is generated catalog product-family coverage."

    return {
        "reasoning_method": reasoning_method_label(),
        "product_relationship_tier": tier,
        "reasoning_decision": decision,
        "reasoning_confidence": f"{confidence:.2f}",
        "reasoning_summary": reason,
    }


def get_llm_reasoning_override(anchor: dict[str, Any], peer: dict[str, Any]) -> dict[str, str]:
    """Return cached LLM reasoning override for a product pair if available."""
    overrides = load_llm_reasoning_overrides()
    return overrides.get(product_pair_key(anchor, peer), {})


def load_llm_reasoning_overrides() -> dict[str, dict[str, str]]:
    """Load LLM reasoning override records once."""
    global LLM_REASONING_OVERRIDES
    if LLM_REASONING_OVERRIDES is not None:
        return LLM_REASONING_OVERRIDES
    path = SECTOR_DIR / "outputs" / "product_comparable_llm_reasoning_overrides.json"
    if not path.exists():
        LLM_REASONING_OVERRIDES = {}
        return LLM_REASONING_OVERRIDES
    payload = load_json(path)
    LLM_REASONING_OVERRIDES = {
        record.get("product_pair_key", ""): record
        for record in payload.get("records", [])
        if record.get("product_pair_key")
    }
    return LLM_REASONING_OVERRIDES


def product_pair_key(anchor: dict[str, Any], peer: dict[str, Any]) -> str:
    """Build stable key for one anchor product to peer product pair."""
    parts = [
        anchor.get("ticker", ""),
        anchor.get("revenue_source_rank", ""),
        anchor.get("revenue_source_name", ""),
        anchor.get("product_name", ""),
        peer.get("ticker", ""),
        peer.get("product_name", ""),
        peer.get("source_url", ""),
    ]
    normalized = "|".join(normalize_text(part) for part in parts)
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


def reasoning_method_label() -> str:
    """Return active product reasoning method label."""
    return "local_structured_product_reasoner"


def strong_peer_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows suitable for the primary product peer view."""
    return [
        row
        for row in records
        if row.get("peer_ticker")
        and row.get("product_relationship_tier") in STRONG_RELATIONSHIP_TIERS
        and row.get("reasoning_decision") in {"keep_core", "keep_partial", "use_as_reference"}
    ]


def review_reference_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows that should remain visible but not treated as strong peers."""
    return [
        row
        for row in records
        if row.get("product_relationship_tier") in REVIEW_REFERENCE_RELATIONSHIP_TIERS
        or row.get("review_status") in {"human_review_recommended", "human_review_required"}
        or "manual_review" in row.get("reasoning_decision", "")
    ]


def match_reason(anchor: dict[str, Any], peer: dict[str, Any], item: dict[str, Any]) -> str:
    """Build compact match reason."""
    pieces = []
    if item["shared_categories"]:
        pieces.append(f"shared product categories: {', '.join(item['shared_categories'][:5])}")
    if item["shared_terms"]:
        pieces.append(f"shared terms: {', '.join(item['shared_terms'][:6])}")
    if anchor.get("product_lane") == peer.get("product_lane"):
        pieces.append(f"same product lane: {anchor.get('product_lane_label')}")
    if item["pair_signal"].get("source"):
        pieces.append(f"company pair signal: {item['pair_signal'].get('source')}")
    if peer.get("is_external_reference"):
        pieces.append("peer product comes from official external product page supplement")
    return "; ".join(pieces) or "matched by product category retrieval"


def review_reason_text(review_type: str, top_match: dict[str, Any] | None) -> str:
    """Build queue reason text."""
    if review_type == "no_product_peer_candidate":
        return "No product-level peer passed the current threshold; add official product-page evidence or manually assign a peer."
    if top_match:
        return f"Top match score is {top_match['score']:.4f}; review because it is not yet human-validated."
    return "Review required."


def top_match_label(top_match: dict[str, Any] | None) -> str:
    """Return compact top match label."""
    if not top_match:
        return ""
    peer = top_match["peer"]
    return f"{peer.get('ticker')} - {peer.get('product_name')} ({top_match['score']:.4f})"


def confidence_label(score: float) -> str:
    """Return confidence label from product similarity score."""
    if score >= 0.75:
        return "high"
    if score >= 0.58:
        return "medium"
    return "low"


def extract_text(raw: bytes, content_type: str) -> str:
    """Extract compact text from fetched HTML/text/PDF-ish content."""
    if "pdf" in content_type.lower():
        return compact_text(raw[:200000].decode("latin-1", errors="ignore"))
    text = raw.decode("utf-8", errors="ignore")
    text = re.sub(r"(?is)<script.*?</script>", " ", text)
    text = re.sub(r"(?is)<style.*?</style>", " ", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    return compact_text(html.unescape(text))


def find_snippet(text: str, keywords: list[str]) -> tuple[str, str]:
    """Find a compact evidence snippet around any keyword."""
    lower = text.lower()
    for keyword in keywords:
        index = lower.find(keyword.lower())
        if index >= 0:
            start = max(0, index - 220)
            end = min(len(text), index + 360)
            return keyword, compact_text(text[start:end])
    return "", compact_text(text[:450])


def ticker_from_company_id(company_id: str) -> str:
    """Infer ticker from company_id convention."""
    return str(company_id or "").split("_", 1)[0].upper()


def product_uid(product: dict[str, Any]) -> str:
    """Build a stable product uid."""
    raw = "|".join(
        [
            product.get("subsector_code", ""),
            product.get("ticker", ""),
            product.get("revenue_source_rank", ""),
            product.get("revenue_source_name", ""),
            product.get("product_name", ""),
            product.get("source_url", ""),
        ]
    )
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"{product.get('ticker', 'UNK').lower()}_{slugify(product.get('product_name', 'product'))}_{digest}"


def normalize_text(value: str) -> str:
    """Normalize product names/text for dedupe."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).split())


def compact_text(value: Any) -> str:
    """Return compact one-line text."""
    return " ".join(str(value or "").split())


def first_text(value: Any) -> str:
    """Return first text from a list or scalar."""
    if isinstance(value, list):
        return compact_text(value[0]) if value else ""
    return compact_text(value)


def join_list(values: Any) -> str:
    """Join non-empty strings with stable delimiter."""
    output = []
    seen = set()
    for value in values or []:
        clean = compact_text(value)
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return " | ".join(output)


def slugify(value: str) -> str:
    """Make a stable slug."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_optional_json(path: Path) -> dict[str, Any]:
    """Load JSON if it exists."""
    if not path.exists():
        return {}
    return load_json(path)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-fetch", action="store_true", help="Do not fetch official product pages; use seed metadata only.")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_product_comparable_layers(fetch_external_sources=not args.skip_fetch)
    print("Product comparable layers written.")
    for summary in payload["subsector_summaries"]:
        print(
            f"{summary['subsector_code']} {summary['subsector_label']}: "
            f"{summary['anchor_products_with_valid_peer_candidates']}/{summary['anchor_product_count']} products with valid peer candidates, "
            f"{summary['product_comparable_record_count']} rows, "
            f"{summary['strong_peer_product_comparable_record_count']} strong peer rows, "
            f"{summary['review_reference_product_comparable_record_count']} review/reference rows"
        )
    print(
        f"External official product sources: {payload['external_source_manifest']['fetched_count']} fetched, "
        f"{payload['external_source_manifest']['cached_count']} cached, "
        f"{payload['external_source_manifest']['failed_count']} failed"
    )


if __name__ == "__main__":
    main()
