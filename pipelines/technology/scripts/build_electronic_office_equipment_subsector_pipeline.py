"""Build the ICB Technology subsector pipeline for Electronic Office Equipment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_subsector_pipeline as shared_pipeline
from build_technology_company_mappings import MASTER_COMPANY_UNIVERSE_PATH, write_company_mappings
from icb_technology_taxonomy import BASE_DIR

ELECTRONIC_OFFICE_EQUIPMENT_SUBSECTOR_CODE = "10102035"
ELECTRONIC_OFFICE_EQUIPMENT_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102035_electronic_office_equipment"
)
PIPELINE_CONFIG_PATH = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "pipeline_config.json"
OUTPUTS_DIR = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "outputs"
REVIEW_DIR = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "electronic_office_equipment_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "electronic_office_equipment_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "electronic_office_equipment_review_queue.json"
SEC_FILING_INVENTORY_PATH = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "inputs" / "sec_company_profiles.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10102035_electronic_office_equipment_pipeline.json"
)

LANE_DEFINITIONS = {
    "aidc_barcode_rfid_and_mobile_office_devices": {
        "label": "AIDC, Barcode, RFID and Mobile Office Devices",
        "description": "Barcode scanners, RFID readers, mobile computers, label printers, data-capture terminals, and related automatic-identification office and enterprise devices.",
        "technology_tags": ["barcode", "rfid", "mobile_computers", "data_capture", "label_printing"],
        "deployment_context": ["retail", "warehouse", "field service", "office operations", "enterprise mobility"],
        "customer_use_cases": ["asset tracking", "inventory scanning", "mobile data capture", "label printing", "workflow automation"],
    },
    "pos_atm_self_service_and_payment_terminals": {
        "label": "POS, ATM, Self-Service and Payment Terminals",
        "description": "Point-of-sale systems, ATMs, self-checkout terminals, kiosks, payment terminals, retail automation hardware, and related transaction devices.",
        "technology_tags": ["pos", "atm", "self_service", "payment_terminals", "retail_automation"],
        "deployment_context": ["retail", "banking", "restaurants", "fueling sites", "self-service venues"],
        "customer_use_cases": ["cash withdrawal", "checkout", "payment acceptance", "self-service ordering", "retail automation"],
    },
    "printing_labeling_and_output_devices": {
        "label": "Printing, Labeling and Output Devices",
        "description": "Specialty printers, label printers, receipt printers, toner and imaging supplies, office output devices, and related consumables.",
        "technology_tags": ["printers", "labeling", "receipt_printing", "toner", "imaging_supplies"],
        "deployment_context": ["office", "retail", "warehouse", "industrial labeling", "desktop output"],
        "customer_use_cases": ["printing", "labeling", "receipt output", "document output", "imaging supplies"],
    },
    "digital_signage_interactive_display_and_presentation_systems": {
        "label": "Digital Signage, Interactive Display and Presentation Systems",
        "description": "LED displays, digital signage systems, interactive classroom displays, presentation systems, scoreboards, and commercial visual communication hardware.",
        "technology_tags": ["digital_signage", "led_displays", "interactive_displays", "presentation_systems", "scoreboards"],
        "deployment_context": ["education", "retail", "sports venues", "corporate spaces", "public displays"],
        "customer_use_cases": ["visual communication", "interactive learning", "advertising display", "scoreboard display", "presentation"],
    },
    "consumer_creation_and_desktop_office_devices": {
        "label": "Consumer Creation and Desktop Office Devices",
        "description": "Desktop cutting machines, creative printers, small office devices, and consumer/creator hardware that overlaps electronic office equipment.",
        "technology_tags": ["desktop_devices", "creative_hardware", "small_office_devices", "consumer_office_hardware"],
        "deployment_context": ["home office", "small business", "creative workflows", "desktop production"],
        "customer_use_cases": ["creative production", "desktop cutting", "small office output", "consumer electronics"],
    },
    "electronic_office_equipment_general_review": {
        "label": "Electronic Office Equipment General Review",
        "description": "Electronic office equipment companies pending more granular source-backed validation against the narrow ICB definition.",
        "technology_tags": ["electronic_office_equipment", "review_required", "commercial_devices"],
        "deployment_context": ["office", "retail", "commercial operations"],
        "customer_use_cases": ["office equipment", "commercial device workflows", "technology hardware enablement"],
    },
}

TICKER_LANE_OVERRIDES = {
    "ZBRA": "aidc_barcode_rfid_and_mobile_office_devices",
    "SCKT": "aidc_barcode_rfid_and_mobile_office_devices",
    "VNT": "pos_atm_self_service_and_payment_terminals",
    "NATL": "pos_atm_self_service_and_payment_terminals",
    "DBD": "pos_atm_self_service_and_payment_terminals",
    "VYX": "pos_atm_self_service_and_payment_terminals",
    "AZ": "pos_atm_self_service_and_payment_terminals",
    "TACT": "printing_labeling_and_output_devices",
    "ALOT": "printing_labeling_and_output_devices",
    "YIBO": "printing_labeling_and_output_devices",
    "DAKT": "digital_signage_interactive_display_and_presentation_systems",
    "CREX": "digital_signage_interactive_display_and_presentation_systems",
    "BOXL": "digital_signage_interactive_display_and_presentation_systems",
    "CRCT": "consumer_creation_and_desktop_office_devices",
    "MSN": "consumer_creation_and_desktop_office_devices",
}

KEYWORD_LANE_RULES = [
    ("aidc_barcode_rfid_and_mobile_office_devices", ["barcode", "rfid", "scanner", "mobile computer", "data capture"]),
    ("pos_atm_self_service_and_payment_terminals", ["point of sale", "pos", "atm", "self-service", "payment", "kiosk", "terminal"]),
    ("printing_labeling_and_output_devices", ["printer", "label", "receipt", "toner", "imaging", "output"]),
    ("digital_signage_interactive_display_and_presentation_systems", ["signage", "display", "scoreboard", "interactive", "presentation"]),
    ("consumer_creation_and_desktop_office_devices", ["desktop", "creative", "cutting", "home office", "consumer"]),
]


def build_electronic_office_equipment_pipeline() -> dict[str, Any]:
    """Build and write the Electronic Office Equipment pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == ELECTRONIC_OFFICE_EQUIPMENT_SUBSECTOR_CODE
    ]

    official_filings_by_ticker = shared_pipeline.load_official_filings_by_ticker()
    company_profiles = [
        shared_pipeline.build_company_profile(company, "primary_subsector", official_filings_by_ticker)
        for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
    ]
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
            "adjacent_product_service_candidate_count": 0,
            "primary_subsector_companies": [
                shared_pipeline.summarize_company(company)
                for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
            ],
            "adjacent_product_service_candidates": [],
            "comparable_policy": "Comparable companies may come from outside 10102035 when product/device functionality overlaps, but the active universe is limited to the classified Electronic Office Equipment seed set until manual review expands it.",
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
            "current_stage": "CSV-classification seed plus official SEC filing cache where available; boundary-sensitive companies are kept but flagged for manual subsector-fit review.",
            "matching_rule": "Product/device lane similarity is the gating criterion. Electronic Office Equipment is interpreted narrowly as electronic office, transaction, printing, display, and commercial device hardware; broad consumer electronics and service-heavy businesses require manual review.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Electronic Office Equipment settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = ELECTRONIC_OFFICE_EQUIPMENT_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach Electronic Office Equipment product/device lane metadata."""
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
    """Infer a first-pass product lane from ticker and company text."""
    ticker = company["ticker"].upper()
    if ticker in TICKER_LANE_OVERRIDES:
        return TICKER_LANE_OVERRIDES[ticker]
    blob = f"{company['company_name']} {company.get('notes', '')}".lower()
    for lane, keywords in KEYWORD_LANE_RULES:
        if any(keyword in blob for keyword in keywords):
            return lane
    return "electronic_office_equipment_general_review"


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build an analyst review queue for boundary-sensitive office-equipment rows."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for product in products:
        lane = product.get("product_lane", "")
        if lane in {
            "consumer_creation_and_desktop_office_devices",
            "digital_signage_interactive_display_and_presentation_systems",
            "electronic_office_equipment_general_review",
        }:
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
                    "review_type": "electronic_office_equipment_fit_validation",
                    "priority": "high" if lane == "electronic_office_equipment_general_review" else "medium",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": lane,
                    "reason": "Manual validation recommended because ICB 10102035 has a narrow office-equipment definition and this company may be adjacent display, consumer, service, or specialty device hardware.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact frontend payload for Electronic Office Equipment."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Electronic Office Equipment"
    app_payload["scope_note"] = (
        "ICB 10102035 scope: electronic office equipment such as office output devices, transaction terminals, "
        "data-capture devices, self-service/POS hardware, and adjacent display/presentation systems requiring manual fit validation."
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
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_electronic_office_equipment_pipeline()
    print("Electronic Office Equipment pipeline written.")
    print("Primary companies:", payload["company_universe"]["primary_subsector_company_count"])
    print("Comparisons:", len(payload["comparison_records"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
