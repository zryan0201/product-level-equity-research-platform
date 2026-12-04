"""Build named-product layers for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = SECTOR_DIR / "outputs" / "manual_product_review_overrides.json"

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
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "company_id",
    "comparison_scope",
    "product_lane",
    "product_lane_label",
    "revenue_source_rank",
    "revenue_source_name",
    "product_name",
    "normalized_product_name",
    "product_description",
    "granularity_level",
    "coverage_status",
    "source_type",
    "extraction_method",
    "confidence",
    "mapped_revenue_display",
    "mapped_revenue_percent",
    "mapped_revenue_percent_raw",
    "mapped_revenue_percent_calculated",
    "mapped_revenue_percent_source",
    "evidence_source_id",
    "source_url",
    "evidence_path",
    "evidence_snippet",
    "matched_terms",
    "review_flag",
]

GENERIC_NAME_MARKERS = {
    "offerings",
    "products",
    "services",
    "solutions",
    "business",
    "segment",
    "operations",
}

NON_PRODUCT_NAME_NOISE_PATTERN = re.compile(
    r"borrowings?|debt|liabilit|assets?|cash flows?|shareholder|stockholder|common stock|"
    r"preferred stock|warrant|dividend|interest expense|interest income|other income|other expense|"
    r"income tax|restructuring|depreciation|amortization|operating income|net income|loss from|"
    r"cost of revenue|cost of sales|sales and marketing|general and administrative|research and development|"
    r"customer deposits?|current portion|non-current portion|sales and maturities|short-term investments?|"
    r"spend volume|bitcoin earned|redemption of cryptocurrency|future contracts?|"
    r"fast-moving consumer goods|fmcg|customer concentration|related[- ]party|"
    r"distributions from equity method investments|technology and infrastructure|"
    r"geographic revenue only|not product-line split|no product-line split|"
    r"non-service revenue|interest on funds|not independent product source|strategic-customer revenue|"
    r"revenue type disaggregation|not a peer lane|separate from service revenue|"
    r"\b(?:rmb|usd|eur|gbp)\s?\d+(?:\.\d+)?\b|"
    r"keep as|do not treat|do not use|machine source|machine output|machine product|"
    r"source_[123]|source [123]|not revenue|not a reportable|kpi,? not|"
    r"replace_extracted_sources|replace_old_values|usable_after_normalization|usable_with_caution",
    re.IGNORECASE,
)

GRANULARITY_ORDER = {
    "named_product_or_platform": 1,
    "product_family": 2,
    "service_line": 3,
    "business_line_or_generic_product": 4,
    "lane_definition_fallback": 5,
}

SOURCE_TYPE_ORDER = {
    "revenue_product_record": 1,
    "important_product_name": 2,
    "matched_term_expansion": 3,
    "source_backed_lane_catalog": 4,
    "lane_definition_fallback": 5,
}

LANE_PRODUCT_CATALOG = {
    "processors_and_accelerators": [
        "CPUs",
        "GPUs",
        "AI accelerators",
        "processor IP",
        "compute chips",
        "data center acceleration platforms",
    ],
    "ai_accelerators_and_data_center_compute": [
        "AI accelerators",
        "data center accelerated computing platforms",
        "GPUs",
        "networking platforms",
        "AI inference accelerators",
    ],
    "embedded_and_adaptive_soc": [
        "SoCs",
        "embedded processors",
        "adaptive SoCs",
        "automotive platforms",
        "microcontrollers",
    ],
    "memory_and_storage_semiconductors": [
        "DRAM",
        "NAND flash",
        "SSDs",
        "high-bandwidth memory",
        "memory controllers",
    ],
    "foundry_and_manufacturing_services": [
        "wafer fabrication services",
        "foundry services",
        "advanced packaging",
        "semiconductor test services",
        "process technologies",
    ],
    "analog_mixed_signal_power": [
        "analog ICs",
        "mixed-signal ICs",
        "power management ICs",
        "microcontrollers",
        "sensors",
        "RF ICs",
    ],
    "connectivity_rf_optical_semiconductors": [
        "Ethernet switches",
        "PHYs",
        "NICs",
        "RF front-end modules",
        "wireless connectivity chips",
        "optical semiconductors",
    ],
    "semiconductor_manufacturing_equipment": [
        "lithography systems",
        "process tools",
        "inspection systems",
        "metrology systems",
        "semiconductor test equipment",
    ],
    "eda_and_semiconductor_ip": [
        "EDA software",
        "verification software",
        "semiconductor IP",
        "design automation software",
        "simulation software",
    ],
    "semiconductor_products_integrated_chips": [
        "integrated circuits",
        "semiconductor devices",
        "chips",
        "modules",
        "electronic components",
    ],
    "ai_blockchain_infrastructure_software": [
        "AI infrastructure software",
        "blockchain infrastructure software",
        "tokenization platforms",
        "digital asset infrastructure software",
    ],
    "connectors_interconnect_and_cabling": [
        "connectors",
        "interconnect systems",
        "cable assemblies",
        "wire harnesses",
        "antennas",
        "fiber optic connectors",
    ],
    "optical_photonic_display_components": [
        "optical components",
        "photonic devices",
        "lasers",
        "optical modules",
        "display components",
        "OLED materials",
        "specialty glass",
    ],
    "electronics_manufacturing_services_and_pcbs": [
        "electronics manufacturing services",
        "printed circuit boards",
        "PCB assemblies",
        "contract manufacturing",
        "precision manufacturing",
        "systems integration services",
    ],
    "power_conversion_energy_electronics": [
        "inverters",
        "microinverters",
        "power modules",
        "circuit protection devices",
        "fuses",
        "solar trackers",
        "EV charging hardware",
    ],
    "sensors_controls_and_hmi_components": [
        "sensors",
        "controls",
        "HMI components",
        "touch interfaces",
        "haptic interfaces",
        "LiDAR sensors",
        "IoT modules",
    ],
    "frequency_rf_and_timing_components": [
        "oscillators",
        "crystals",
        "RF components",
        "antennas",
        "timing devices",
        "microwave components",
    ],
    "advanced_materials_and_specialty_components": [
        "substrates",
        "ceramics",
        "thermal materials",
        "smart glass",
        "electronic materials",
        "specialty components",
    ],
    "electronic_components_general": [
        "electronic components",
        "electronic devices",
        "modules",
        "assemblies",
    ],
    "semiconductor_process_equipment": [
        "lithography systems",
        "deposition systems",
        "etch systems",
        "wafer cleaning tools",
        "ion implantation systems",
        "semiconductor process tools",
    ],
    "metrology_inspection_and_test_equipment": [
        "inspection systems",
        "metrology systems",
        "semiconductor test equipment",
        "process-control systems",
        "quality-control instruments",
    ],
    "electronic_test_measurement_and_design_validation": [
        "oscilloscopes",
        "network analyzers",
        "signal analyzers",
        "design validation software",
        "electronic test instruments",
    ],
    "photonics_laser_and_precision_motion_equipment": [
        "laser systems",
        "photonics subsystems",
        "optical production equipment",
        "precision motion systems",
        "beam delivery systems",
    ],
    "machine_vision_and_factory_automation": [
        "machine vision systems",
        "barcode readers",
        "factory automation systems",
        "industrial inspection systems",
        "vision software",
    ],
    "additive_manufacturing_and_digital_production": [
        "3D printers",
        "additive manufacturing systems",
        "3D printing materials",
        "printed electronics systems",
        "digital manufacturing software",
    ],
    "precision_sensing_positioning_and_control": [
        "precision sensors",
        "positioning systems",
        "smart meters",
        "weighing systems",
        "control systems",
    ],
    "robotics_autonomous_and_simulation_review": [
        "robotics systems",
        "autonomous systems",
        "LiDAR perception systems",
        "training simulation systems",
        "robot control software",
    ],
    "software_or_services_fit_review": [
        "workflow software",
        "managed services",
        "cybersecurity services",
        "digital platform services",
    ],
    "production_technology_equipment_general_review": [
        "production equipment",
        "manufacturing tools",
        "technical systems",
        "high-technology production devices",
    ],
    "personal_computing_devices_and_peripherals": [
        "personal computers",
        "notebooks",
        "tablets",
        "printers",
        "keyboards and mice",
        "headsets and webcams",
    ],
    "enterprise_servers_and_data_center_systems": [
        "servers",
        "workstations",
        "AI servers",
        "data center systems",
        "converged infrastructure",
        "specialized compute systems",
    ],
    "networking_hardware_and_appliances": [
        "Ethernet switches",
        "routers",
        "wireless access points",
        "network appliances",
        "firewalls",
        "application delivery controllers",
    ],
    "storage_hardware_and_subsystems": [
        "hard disk drives",
        "solid-state drives",
        "storage arrays",
        "backup appliances",
        "mass-storage drives",
        "flash storage products",
    ],
    "communications_network_and_satellite_hardware": [
        "optical networking systems",
        "packet-optical platforms",
        "satellite communications terminals",
        "broadband access systems",
        "radio communications hardware",
    ],
    "quantum_and_specialized_compute_hardware": [
        "quantum computers",
        "quantum processing systems",
        "quantum control systems",
        "specialized compute accelerators",
    ],
    "drone_wearable_and_edge_device_review": [
        "drones",
        "wearable devices",
        "smart glasses",
        "edge devices",
        "sensor devices",
    ],
    "computer_hardware_general_review": [
        "computer hardware",
        "hardware systems",
        "hardware devices",
        "technology hardware",
    ],
    "aidc_barcode_rfid_and_mobile_office_devices": [
        "barcode scanners",
        "RFID readers",
        "mobile computers",
        "label printers",
        "data capture terminals",
    ],
    "pos_atm_self_service_and_payment_terminals": [
        "ATMs",
        "point-of-sale systems",
        "self-checkout terminals",
        "payment terminals",
        "retail kiosks",
    ],
    "printing_labeling_and_output_devices": [
        "specialty printers",
        "label printers",
        "receipt printers",
        "toner cartridges",
        "imaging supplies",
    ],
    "digital_signage_interactive_display_and_presentation_systems": [
        "LED displays",
        "digital signage systems",
        "interactive displays",
        "scoreboards",
        "presentation systems",
    ],
    "consumer_creation_and_desktop_office_devices": [
        "desktop cutting machines",
        "heat presses",
        "creative printers",
        "small office electronics",
        "desktop office devices",
    ],
    "electronic_office_equipment_general_review": [
        "electronic office equipment",
        "commercial devices",
        "office hardware",
        "transaction devices",
    ],
}

TERM_PRODUCT_MAP = {
    "accelerated_computing": "accelerated computing platforms",
    "ai_inference": "AI inference accelerators",
    "ai_training": "AI training accelerators",
    "analog": "analog ICs",
    "antenna": "antennas",
    "antennas": "antennas",
    "automotive": "automotive platforms",
    "cabling": "cable assemblies",
    "chip": "chips",
    "chips": "chips",
    "circuit_protection": "circuit protection devices",
    "connector": "connectors",
    "connectors": "connectors",
    "barcode": "barcode scanners",
    "rfid": "RFID readers",
    "scanner": "barcode scanners",
    "scanners": "barcode scanners",
    "pos": "point-of-sale systems",
    "atm": "ATMs",
    "kiosk": "retail kiosks",
    "terminal": "transaction terminals",
    "payment": "payment terminals",
    "printer": "printers",
    "printers": "printers",
    "label": "label printers",
    "signage": "digital signage systems",
    "scoreboard": "scoreboards",
    "display": "electronic displays",
    "crystals": "crystals",
    "display": "display components",
    "eda": "EDA software",
    "ethernet": "Ethernet switches",
    "fiber_optic": "fiber optic connectors",
    "foundry": "foundry services",
    "frequency": "frequency control components",
    "gpu": "GPUs",
    "haptic": "haptic interfaces",
    "hmi": "HMI components",
    "interconnect": "interconnect systems",
    "inverters": "inverters",
    "lidar": "LiDAR sensors",
    "memory": "memory chips",
    "microcontrollers": "microcontrollers",
    "microinverters": "microinverters",
    "mixed_signal": "mixed-signal ICs",
    "modules": "modules",
    "networking": "networking chips and platforms",
    "optical": "optical components",
    "oscillators": "oscillators",
    "pcbs": "printed circuit boards",
    "pcb": "printed circuit boards",
    "photonic": "photonic devices",
    "power": "power modules",
    "power_management": "power management ICs",
    "processor": "processors",
    "processors": "processors",
    "rf": "RF components",
    "sensors": "sensors",
    "soc": "SoCs",
    "software": "software",
    "solar_trackers": "solar trackers",
    "storage": "storage devices",
    "timing": "timing devices",
    "touch": "touch interfaces",
    "wafer": "wafer fabrication services",
    "wire_harnesses": "wire harnesses",
    "wireless": "wireless connectivity chips",
    "additive": "additive manufacturing systems",
    "analyzer": "signal analyzers",
    "automation": "factory automation systems",
    "barcode": "barcode readers",
    "coating": "coating systems",
    "deposition": "deposition systems",
    "etch": "etch systems",
    "inspection": "inspection systems",
    "instrumentation": "test and measurement instruments",
    "lithography": "lithography systems",
    "metrology": "metrology systems",
    "oscilloscope": "oscilloscopes",
    "printer": "3D printers",
    "robotics": "robotics systems",
    "test_equipment": "semiconductor test equipment",
    "tools": "production tools",
    "vision": "machine vision systems",
    "access_point": "wireless access points",
    "backup": "backup appliances",
    "data_center": "data center systems",
    "firewall": "network appliances",
    "hard_drive": "hard disk drives",
    "hdd": "hard disk drives",
    "keyboard": "keyboards and mice",
    "mainframe": "mainframes",
    "notebook": "notebooks",
    "peripheral": "peripherals",
    "quantum": "quantum computers",
    "router": "routers",
    "satellite": "satellite communications terminals",
    "server": "servers",
    "servers": "servers",
    "ssd": "solid-state drives",
    "switch": "Ethernet switches",
    "tablet": "tablets",
    "workstation": "workstations",
}


def build_named_product_layers() -> dict[str, Any]:
    """Build named-product layer files for completed subsectors."""
    combined_records: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []
    for config in SUBSECTORS:
        payload = build_subsector_layer(config)
        records = payload["records"]
        review_items = payload["review_queue"]["items"]
        output_dir = config["dir"] / "outputs"
        review_dir = config["dir"] / "review"

        write_json(output_dir / "named_product_layer.json", payload)
        write_csv(output_dir / "named_product_layer.csv", records, CSV_FIELDS)
        write_json(review_dir / "named_product_layer_review_queue.json", payload["review_queue"])

        summaries.append({key: value for key, value in payload.items() if key not in {"records", "review_queue"}})
        summaries[-1]["review_count"] = len(review_items)
        combined_records.extend(records)

    combined_payload = {
        "layer_id": "technology_hardware_completed_subsectors_named_product_layer_v1",
        "status": "generated",
        "subsector_count": len(SUBSECTORS),
        "company_count": sum(summary["company_count"] for summary in summaries),
        "named_product_record_count": len(combined_records),
        "subsector_summaries": summaries,
        "records": combined_records,
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsectors_named_product_layer.json", combined_payload)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_named_product_layer.csv", combined_records, CSV_FIELDS)
    return combined_payload


def build_subsector_layer(config: dict[str, Any]) -> dict[str, Any]:
    """Build one subsector's named-product layer."""
    base = config["dir"]
    full = load_json(base / "outputs" / "source_backed_full_pipeline.json")
    revenue_map = load_json(base / "outputs" / "revenue_product_map.json")
    full_products_payload = load_json(base / "outputs" / "source_backed_full_products.json")
    manual_product_reviews = load_optional_json(MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH).get("records", [])
    manual_product_reviews_by_ticker = group_manual_product_reviews(manual_product_reviews).get(config["code"], {})

    profiles = sorted(full.get("company_profiles", []), key=profile_sort_key)
    revenue_by_ticker = {
        record["ticker"].upper(): record
        for record in revenue_map.get("company_records", [])
        if record.get("ticker")
    }
    full_products_by_company = {
        product["company_id"]: product
        for product in full_products_payload.get("products", full.get("products", []))
        if product.get("company_id")
    }

    records: list[dict[str, str]] = []
    review_items: list[dict[str, Any]] = []
    company_statuses: dict[str, str] = {}
    for profile in profiles:
        ticker = profile.get("ticker", "").upper()
        revenue = revenue_by_ticker.get(ticker, {})
        full_product = full_products_by_company.get(profile.get("company_id"), {})
        company_records = build_company_product_records(config, profile, revenue, full_product)
        company_records = apply_manual_product_review_filters(
            company_records,
            manual_product_reviews_by_ticker.get(ticker, []),
        )
        if not company_records:
            company_records = [build_lane_fallback_record(config, profile, revenue, full_product)]

        status = determine_coverage_status(company_records)
        company_statuses[ticker] = status
        for record in company_records:
            record["coverage_status"] = status
            record["review_flag"] = build_review_flag(record, status)
        records.extend(company_records)

        if should_review_company(company_records, status):
            review_items.append(build_review_item(profile, company_records, status))

    granularity_counts = Counter(record["granularity_level"] for record in records)
    coverage_status_counts = Counter(company_statuses.values())
    companies_with_named_product_records = len({record["ticker"] for record in records if record.get("product_name")})
    companies_with_named_product_or_platform = len(
        {
            record["ticker"]
            for record in records
            if record.get("granularity_level") == "named_product_or_platform"
        }
    )

    return {
        "layer_id": f"{config['code']}_{slugify(config['label'])}_named_product_layer_v1",
        "status": "generated",
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "company_count": len(profiles),
        "companies_with_named_product_records": companies_with_named_product_records,
        "coverage_rate": round(companies_with_named_product_records / len(profiles), 6) if profiles else 0,
        "companies_with_named_product_or_platform": companies_with_named_product_or_platform,
        "named_product_record_count": len(records),
        "granularity_counts": dict(sorted(granularity_counts.items())),
        "coverage_status_counts": dict(sorted(coverage_status_counts.items())),
        "review_count": len(review_items),
        "records": records,
        "review_queue": {
            "queue_id": f"{config['code']}_{slugify(config['label'])}_named_product_layer_review_queue_v1",
            "status": "generated",
            "review_count": len(review_items),
            "items": review_items,
        },
    }


def group_manual_product_reviews(records: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Group manual product review overrides by subsector and ticker."""
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for record in records:
        code = str(record.get("source_subsector_code", ""))
        ticker = str(record.get("ticker", "")).upper()
        if not code or not ticker:
            continue
        grouped.setdefault(code, {}).setdefault(ticker, []).append(record)
    return grouped


def apply_manual_product_review_filters(
    records: list[dict[str, str]],
    reviews: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Remove product rows explicitly rejected by manual review."""
    removal_names = {
        normalized_name
        for review in reviews
        for name in split_manual_review_entities(review.get("manual_product_entity_removals", ""))
        for normalized_name in expanded_manual_removal_names(name)
    }
    if not removal_names:
        return records
    return [
        record
        for record in records
        if normalize_product_name(record.get("product_name", "")) not in removal_names
    ]


def split_manual_review_entities(value: Any) -> list[str]:
    """Split pipe/semicolon-delimited manual product entity fields."""
    return [part.strip() for part in re.split(r"[|;]", str(value or "")) if part.strip()]


def expanded_manual_removal_names(value: Any) -> set[str]:
    """Return normalized removal terms, including parenthetical-stripped variants."""
    raw = str(value or "").strip()
    if not raw:
        return set()
    stripped = re.sub(r"\s*\([^)]*\)", "", raw).strip()
    return {normalize_product_name(item) for item in {raw, stripped} if item}


def build_company_product_records(
    config: dict[str, Any],
    profile: dict[str, Any],
    revenue: dict[str, Any],
    full_product: dict[str, Any],
) -> list[dict[str, str]]:
    """Build product-name rows for one company."""
    records: list[dict[str, str]] = []
    revenue = enrich_revenue_percent_fields(revenue)
    top_sources = revenue.get("top_revenue_sources", [])
    for source in top_sources[:3]:
        product_records = source.get("important_product_records", [])
        for product_record in product_records:
            records.append(build_record_from_product_record(config, profile, source, product_record))
            records.extend(build_matched_term_records(config, profile, source, product_record))

        for product_name in source.get("important_products", []):
            if not product_name:
                continue
            records.append(
                build_record(
                    config=config,
                    profile=profile,
                    source=source,
                    product_name=product_name,
                    description=build_product_description(product_name, profile, source),
                    granularity_level=classify_granularity(product_name, source.get("source_name", "")),
                    source_type="important_product_name",
                    extraction_method=source.get("extraction_method", ""),
                    confidence=confidence_for("important_product_name", product_name),
                    evidence=first_evidence(source.get("evidence", [])),
                    matched_terms=[],
                )
            )

    records.extend(build_lane_catalog_records(config, profile, revenue, full_product))
    return sorted(dedupe_records(records).values(), key=record_sort_key)


def build_record_from_product_record(
    config: dict[str, Any],
    profile: dict[str, Any],
    source: dict[str, Any],
    product_record: dict[str, Any],
) -> dict[str, str]:
    """Convert one revenue-product-map product record to a named-product row."""
    product_name = product_record.get("product_name", "")
    evidence = first_evidence(product_record.get("evidence", [])) or first_evidence(source.get("evidence", []))
    return build_record(
        config=config,
        profile=profile,
        source=source,
        product_name=product_name,
        description=product_record.get("product_description", "") or build_product_description(product_name, profile, source),
        granularity_level=classify_granularity(product_name, source.get("source_name", "")),
        source_type="revenue_product_record",
        extraction_method=source.get("extraction_method", ""),
        confidence=confidence_for("revenue_product_record", product_name),
        evidence=evidence,
        matched_terms=product_record.get("matched_terms", []),
    )


def build_matched_term_records(
    config: dict[str, Any],
    profile: dict[str, Any],
    source: dict[str, Any],
    product_record: dict[str, Any],
) -> list[dict[str, str]]:
    """Expand matched terms into product-family names."""
    rows = []
    evidence = first_evidence(product_record.get("evidence", [])) or first_evidence(source.get("evidence", []))
    for term in product_record.get("matched_terms", []):
        product_name = TERM_PRODUCT_MAP.get(str(term).lower().strip())
        if not product_name:
            continue
        rows.append(
            build_record(
                config=config,
                profile=profile,
                source=source,
                product_name=product_name,
                description=build_product_description(product_name, profile, source),
                granularity_level="product_family",
                source_type="matched_term_expansion",
                extraction_method="matched_term_expansion",
                confidence=confidence_for("matched_term_expansion", product_name),
                evidence=evidence,
                matched_terms=[term],
            )
        )
    return rows


def build_lane_catalog_records(
    config: dict[str, Any],
    profile: dict[str, Any],
    revenue: dict[str, Any],
    full_product: dict[str, Any],
) -> list[dict[str, str]]:
    """Add source-backed product-family catalog records for the company's lane."""
    lane = profile.get("product_lane", "") or full_product.get("product_lane", "")
    product_names = LANE_PRODUCT_CATALOG.get(lane, [])
    if not product_names:
        return []

    source = first_source(revenue)
    evidence = first_evidence(full_product.get("evidence", [])) or first_evidence(source.get("evidence", []))
    source_type = "source_backed_lane_catalog" if evidence else "lane_definition_fallback"
    granularity = "product_family" if evidence else "lane_definition_fallback"
    return [
        build_record(
            config=config,
            profile=profile,
            source=source,
            product_name=product_name,
            description=build_product_description(product_name, profile, source),
            granularity_level=granularity,
            source_type=source_type,
            extraction_method=source_type,
            confidence=confidence_for(source_type, product_name),
            evidence=evidence,
            matched_terms=[],
        )
        for product_name in product_names
    ]


def build_lane_fallback_record(
    config: dict[str, Any],
    profile: dict[str, Any],
    revenue: dict[str, Any],
    full_product: dict[str, Any],
) -> dict[str, str]:
    """Build a last-resort product-family row so every company is covered."""
    source = first_source(revenue)
    lane = profile.get("product_lane", "") or full_product.get("product_lane", "")
    product_name = (LANE_PRODUCT_CATALOG.get(lane) or [profile.get("product_lane_label", "") or "technology products"])[0]
    return build_record(
        config=config,
        profile=profile,
        source=source,
        product_name=product_name,
        description=build_product_description(product_name, profile, source),
        granularity_level="lane_definition_fallback",
        source_type="lane_definition_fallback",
        extraction_method="lane_definition_fallback",
        confidence=confidence_for("lane_definition_fallback", product_name),
        evidence=first_evidence(full_product.get("evidence", [])),
        matched_terms=[],
    )


def build_record(
    *,
    config: dict[str, Any],
    profile: dict[str, Any],
    source: dict[str, Any],
    product_name: str,
    description: str,
    granularity_level: str,
    source_type: str,
    extraction_method: str,
    confidence: float,
    evidence: dict[str, Any],
    matched_terms: list[Any],
) -> dict[str, str]:
    """Build one normalized product-name row."""
    clean_name = clean_product_name(product_name)
    return {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "ticker": profile.get("ticker", "").upper(),
        "company_name": profile.get("company_name", ""),
        "company_id": profile.get("company_id", ""),
        "comparison_scope": profile.get("comparison_scope", ""),
        "product_lane": profile.get("product_lane", ""),
        "product_lane_label": profile.get("product_lane_label", ""),
        "revenue_source_rank": str(source.get("rank", "")),
        "revenue_source_name": source.get("source_name", ""),
        "product_name": clean_name,
        "normalized_product_name": normalize_product_name(clean_name),
        "product_description": compact_text(description),
        "granularity_level": granularity_level,
        "coverage_status": "",
        "source_type": source_type,
        "extraction_method": extraction_method,
        "confidence": f"{confidence:.2f}",
        "mapped_revenue_display": source.get("revenue_display", ""),
        "mapped_revenue_percent": str(source.get("revenue_percent_best", "") or ""),
        "mapped_revenue_percent_raw": str(source.get("revenue_percent_raw", "") or ""),
        "mapped_revenue_percent_calculated": str(source.get("revenue_percent_calculated", "") or ""),
        "mapped_revenue_percent_source": source.get("revenue_percent_source", ""),
        "evidence_source_id": evidence.get("source_id", ""),
        "source_url": evidence.get("source_url", ""),
        "evidence_path": evidence.get("local_text_path", ""),
        "evidence_snippet": compact_text(evidence.get("snippet", "")),
        "matched_terms": join_list(matched_terms),
        "review_flag": "",
    }


def dedupe_records(records: list[dict[str, str]]) -> dict[tuple[str, str, str], dict[str, str]]:
    """Dedupe product rows while keeping the strongest source."""
    output: dict[tuple[str, str, str], dict[str, str]] = {}
    for record in records:
        if not record.get("product_name"):
            continue
        if is_non_product_name_noise(record.get("product_name", "")):
            continue
        key = (
            record.get("ticker", ""),
            record.get("normalized_product_name", ""),
            record.get("revenue_source_name", ""),
        )
        current = output.get(key)
        if current is None or record_sort_key(record) < record_sort_key(current):
            output[key] = record
    return output


def is_non_product_name_noise(value: str) -> bool:
    """Return whether a named-product candidate is disclosure/accounting noise."""
    return bool(NON_PRODUCT_NAME_NOISE_PATTERN.search(str(value or "")))


def determine_coverage_status(records: list[dict[str, str]]) -> str:
    """Determine company-level product-name coverage status."""
    non_fallback = [record for record in records if record.get("source_type") != "lane_definition_fallback"]
    precise = [
        record
        for record in records
        if record.get("granularity_level") in {"named_product_or_platform", "product_family", "service_line"}
        and record.get("source_type") in {"revenue_product_record", "important_product_name", "matched_term_expansion"}
    ]
    source_backed_catalog = [record for record in records if record.get("source_type") == "source_backed_lane_catalog"]
    generic = [record for record in records if record.get("granularity_level") == "business_line_or_generic_product"]
    if precise:
        return "source_named_or_family"
    if source_backed_catalog and non_fallback:
        return "source_backed_lane_family"
    if generic:
        return "business_line_generic_only"
    return "lane_definition_fallback_only"


def build_review_flag(record: dict[str, str], status: str) -> str:
    """Flag records that need product-name granularity review."""
    flags = []
    if status == "source_backed_lane_family":
        flags.append("source_backed_lane_family_only")
    if status in {"lane_definition_fallback_only", "business_line_generic_only"}:
        flags.append(status)
    if record.get("granularity_level") in {"business_line_or_generic_product", "lane_definition_fallback"}:
        flags.append(record["granularity_level"])
    if not record.get("evidence_path"):
        flags.append("missing_product_evidence_path")
    return " | ".join(sorted(set(flags)))


def should_review_company(records: list[dict[str, str]], status: str) -> bool:
    """Return whether a company should be in the product-name review queue."""
    if status == "source_backed_lane_family":
        return True
    if status in {"lane_definition_fallback_only", "business_line_generic_only"}:
        return True
    return all(record.get("granularity_level") in {"business_line_or_generic_product", "lane_definition_fallback"} for record in records)


def build_review_item(profile: dict[str, Any], records: list[dict[str, str]], status: str) -> dict[str, Any]:
    """Build one review queue item."""
    return {
        "ticker": profile.get("ticker", "").upper(),
        "company_name": profile.get("company_name", ""),
        "product_lane": profile.get("product_lane", ""),
        "product_lane_label": profile.get("product_lane_label", ""),
        "coverage_status": status,
        "review_type": "named_product_granularity",
        "priority": "medium" if status in {"business_line_generic_only", "lane_definition_fallback_only"} else "low",
        "current_products": [record.get("product_name", "") for record in records[:12]],
        "recommended_action": "Add company-specific product names or confirm lane-level product families are sufficient.",
    }


def classify_granularity(product_name: str, source_name: str = "") -> str:
    """Classify a product row's granularity."""
    name = clean_product_name(product_name)
    normalized = normalize_product_name(name)
    source_normalized = normalize_product_name(source_name)
    tokens = set(normalized.split())
    if not normalized:
        return "lane_definition_fallback"
    if "offerings" in tokens or normalized == source_normalized:
        return "business_line_or_generic_product"
    if len(tokens & GENERIC_NAME_MARKERS) >= 2:
        return "business_line_or_generic_product"
    if any(marker in normalized for marker in ["platform", "software", "system", "suite", "solution"]):
        return "named_product_or_platform"
    if any(marker in name for marker in ["EPYC", "Instinct", "GeForce", "Ryzen", "Xeon", "CUDA", "Snapdragon", "Versal", "Virtex"]):
        return "named_product_or_platform"
    if any(
        marker in normalized
        for marker in [
            "accelerator",
            "accelerators",
            "custom silicon",
            "ethernet",
            "front end",
            "module",
            "modules",
            "ic",
            "ics",
            "chip",
            "chips",
            "cpu",
            "cpus",
            "gpu",
            "gpus",
            "connector",
            "connectors",
            "sensor",
            "sensors",
            "antenna",
            "antennas",
            "pcb",
            "boards",
            "inverter",
            "inverters",
            "fuses",
            "crystals",
            "oscillators",
            "lasers",
        ]
    ):
        return "product_family"
    return "service_line" if "service" in normalized else "product_family"


def confidence_for(source_type: str, product_name: str) -> float:
    """Return a compact confidence score for product-name layer rows."""
    granularity = classify_granularity(product_name)
    base = {
        "revenue_product_record": 0.90,
        "important_product_name": 0.86,
        "matched_term_expansion": 0.82,
        "source_backed_lane_catalog": 0.75,
        "lane_definition_fallback": 0.55,
    }.get(source_type, 0.70)
    if granularity == "business_line_or_generic_product":
        base -= 0.12
    if granularity == "lane_definition_fallback":
        base -= 0.10
    return max(0.40, min(0.95, base))


def enrich_revenue_percent_fields(revenue: dict[str, Any]) -> dict[str, Any]:
    """Add raw/calculated revenue-share percent fields to revenue sources."""
    enriched = dict(revenue or {})
    sources = [dict(source) for source in enriched.get("top_revenue_sources", [])]
    numeric_sources = [
        source
        for source in sources
        if source.get("revenue") is not None and is_number(source.get("revenue"))
    ]
    total = sum(float(source.get("revenue")) for source in numeric_sources)
    raw_percents = [
        float(source.get("revenue_percent"))
        for source in sources
        if source.get("revenue_percent") is not None and is_number(source.get("revenue_percent"))
    ]
    raw_percent_sum = sum(raw_percents)
    raw_percent_looks_like_share = bool(raw_percents) and raw_percent_sum <= 105.0 and all(0 <= value <= 100 for value in raw_percents)

    for source in sources:
        raw_percent = source.get("revenue_percent_display", "") or source.get("revenue_percent", "")
        calculated = ""
        if total > 0 and source.get("revenue") is not None and is_number(source.get("revenue")):
            calculated = round(float(source.get("revenue")) / total * 100, 2)

        source["revenue_percent_raw"] = raw_percent
        source["revenue_percent_calculated"] = calculated
        if raw_percent not in {"", None} and raw_percent_looks_like_share:
            source["revenue_percent_best"] = raw_percent
            source["revenue_percent_source"] = "disclosed_or_extracted_share"
        elif calculated != "":
            source["revenue_percent_best"] = calculated
            source["revenue_percent_source"] = (
                "calculated_from_mapped_revenue_sources_raw_percent_not_share"
                if raw_percent not in {"", None}
                else "calculated_from_mapped_revenue_sources"
            )
        elif raw_percent not in {"", None}:
            source["revenue_percent_best"] = ""
            source["revenue_percent_source"] = "raw_percent_not_used_as_share"
        else:
            source["revenue_percent_best"] = ""
            source["revenue_percent_source"] = "unavailable"
    enriched["top_revenue_sources"] = sources
    return enriched


def is_number(value: Any) -> bool:
    """Return whether value can be parsed as a number."""
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def first_source(revenue: dict[str, Any]) -> dict[str, Any]:
    """Return the first available revenue source or a blank source."""
    sources = revenue.get("top_revenue_sources", [])
    return sources[0] if sources else {}


def first_evidence(evidence_items: Any) -> dict[str, Any]:
    """Return first usable evidence item."""
    if not isinstance(evidence_items, list):
        return {}
    for evidence in evidence_items:
        if evidence.get("local_text_path") or evidence.get("snippet") or evidence.get("source_id"):
            return evidence
    return {}


def build_product_description(product_name: str, profile: dict[str, Any], source: dict[str, Any]) -> str:
    """Build a concise description for an expanded product-family row."""
    lane_label = profile.get("product_lane_label", "")
    source_name = source.get("source_name", "")
    if source_name:
        return f"{product_name} mapped to {source_name} within {lane_label}."
    return f"{product_name} mapped to {lane_label}."


def clean_product_name(value: str) -> str:
    """Normalize whitespace and light punctuation while preserving product casing."""
    return compact_text(value).strip(" .;:,")


def normalize_product_name(value: str) -> str:
    """Normalize product names for dedupe."""
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    value = re.sub(r"\b(inc|corp|corporation|company|limited|ltd|plc)\b", " ", value)
    return " ".join(value.split())


def compact_text(value: Any) -> str:
    """Return a single-line compact string."""
    return " ".join(str(value or "").split())


def join_list(values: Any) -> str:
    """Join non-empty values with a stable delimiter."""
    output = []
    seen = set()
    for value in values or []:
        clean = compact_text(value)
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return " | ".join(output)


def record_sort_key(record: dict[str, str]) -> tuple[int, int, int, float, str]:
    """Sort product rows by revenue source and product specificity."""
    rank_raw = record.get("revenue_source_rank", "")
    rank = int(rank_raw) if str(rank_raw).isdigit() else 99
    granularity_rank = GRANULARITY_ORDER.get(record.get("granularity_level", ""), 99)
    source_rank = SOURCE_TYPE_ORDER.get(record.get("source_type", ""), 99)
    confidence = float(record.get("confidence") or 0)
    return (rank, granularity_rank, source_rank, -confidence, record.get("product_name", ""))


def profile_sort_key(profile: dict[str, Any]) -> tuple[int, str]:
    """Sort profiles by rank, then ticker."""
    rank = profile.get("rank")
    return (int(rank) if isinstance(rank, int) or str(rank).isdigit() else 999999, profile.get("ticker", ""))


def slugify(value: str) -> str:
    """Make a stable slug for IDs."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_optional_json(path: Path) -> dict[str, Any]:
    """Load JSON when present."""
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
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_named_product_layers()
    print("Named product layers written.")
    for summary in payload["subsector_summaries"]:
        print(
            f"{summary['subsector_code']} {summary['subsector_label']}: "
            f"{summary['companies_with_named_product_records']}/{summary['company_count']} companies, "
            f"{summary['named_product_record_count']} records"
        )


if __name__ == "__main__":
    main()
