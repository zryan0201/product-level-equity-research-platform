"""Build the ICB Technology subsector pipeline for Computer Services."""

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

COMPUTER_SERVICES_SUBSECTOR_CODE = "10101010"
SOFTWARE_SERVICES_SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101010_software_and_computer_services"
)
COMPUTER_SERVICES_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "subsectors" / "10101010_computer_services"
PIPELINE_CONFIG_PATH = COMPUTER_SERVICES_DIR / "pipeline_config.json"
OUTPUTS_DIR = COMPUTER_SERVICES_DIR / "outputs"
REVIEW_DIR = COMPUTER_SERVICES_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "computer_services_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "computer_services_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "computer_services_review_queue.json"
SEC_FILING_INVENTORY_PATH = COMPUTER_SERVICES_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = COMPUTER_SERVICES_DIR / "inputs" / "sec_company_profiles.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10101010_computer_services_pipeline.json"
)
HARDWARE_MANUAL_ACCURACY_REGISTRY_PATH = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "manual_accuracy_review_registry.json"
)

LANE_DEFINITIONS = {
    "it_consulting_and_systems_integration": {
        "label": "IT Consulting and Systems Integration",
        "description": "IT consulting, systems integration, custom implementation, technology transformation, and managed project delivery.",
        "technology_tags": ["it_consulting", "systems_integration", "implementation", "technology_transformation"],
        "deployment_context": ["enterprise IT", "government IT", "business transformation", "cloud migration"],
        "customer_use_cases": ["systems integration", "technology consulting", "implementation", "digital transformation"],
    },
    "cloud_infrastructure_and_managed_platforms": {
        "label": "Cloud Infrastructure and Managed Platforms",
        "description": "Cloud computing platforms, managed cloud infrastructure, hosting, GPU cloud, data management, and storage services.",
        "technology_tags": ["cloud", "managed_platform", "hosting", "data_management", "storage_services"],
        "deployment_context": ["cloud infrastructure", "AI infrastructure", "enterprise hosting", "managed operations"],
        "customer_use_cases": ["cloud compute", "managed hosting", "data storage", "platform operations"],
    },
    "payments_transaction_and_fintech_processing": {
        "label": "Payments, Transaction and FinTech Processing",
        "description": "Payment processing, merchant acquiring, card issuing, financial transaction processing, and fintech infrastructure services.",
        "technology_tags": ["payments", "transaction_processing", "fintech", "merchant_services", "card_issuing"],
        "deployment_context": ["financial services", "merchant commerce", "banking platforms", "digital wallets"],
        "customer_use_cases": ["payment processing", "settlement", "merchant acquiring", "financial data processing"],
    },
    "business_process_and_data_processing_services": {
        "label": "Business Process and Data Processing Services",
        "description": "Payroll, HR outsourcing, business process services, data processing, financial information processing, and operations support.",
        "technology_tags": ["business_process", "data_processing", "payroll", "outsourcing", "operations_support"],
        "deployment_context": ["enterprise back office", "financial operations", "HR operations", "business services"],
        "customer_use_cases": ["payroll processing", "data processing", "business process outsourcing", "operations support"],
    },
    "cybersecurity_network_and_it_operations_services": {
        "label": "Cybersecurity, Network and IT Operations Services",
        "description": "Managed cybersecurity, network operations, monitoring, IT support, distributed systems operations, and technical services.",
        "technology_tags": ["cybersecurity_services", "network_operations", "it_operations", "monitoring", "technical_support"],
        "deployment_context": ["security operations", "network operations", "managed IT", "enterprise support"],
        "customer_use_cases": ["security monitoring", "network operations", "technical support", "managed detection"],
    },
    "dlt_crypto_and_digital_asset_infrastructure": {
        "label": "DLT, Crypto and Digital Asset Infrastructure",
        "description": "Distributed ledger technology, crypto infrastructure, blockchain integration, digital asset platforms, and related computing services.",
        "technology_tags": ["dlt", "blockchain", "crypto_infrastructure", "digital_assets", "distributed_computing"],
        "deployment_context": ["digital assets", "blockchain infrastructure", "distributed computing", "financial technology"],
        "customer_use_cases": ["DLT integration", "digital asset infrastructure", "crypto services", "blockchain operations"],
    },
    "computer_services_general_review": {
        "label": "Computer Services General Review",
        "description": "Computer services companies pending source-backed lane validation against the ICB definition.",
        "technology_tags": ["computer_services", "review_required", "it_services"],
        "deployment_context": ["technology services", "enterprise operations"],
        "customer_use_cases": ["IT services", "technology operations", "technical support"],
    },
}

TICKER_LANE_OVERRIDES = {
    "ACN": "it_consulting_and_systems_integration",
    "IBM": "it_consulting_and_systems_integration",
    "INFY": "it_consulting_and_systems_integration",
    "CTSH": "it_consulting_and_systems_integration",
    "WIT": "it_consulting_and_systems_integration",
    "EPAM": "it_consulting_and_systems_integration",
    "GLOB": "it_consulting_and_systems_integration",
    "DXC": "it_consulting_and_systems_integration",
    "GIB": "it_consulting_and_systems_integration",
    "LDOS": "it_consulting_and_systems_integration",
    "CRWV": "cloud_infrastructure_and_managed_platforms",
    "RXT": "cloud_infrastructure_and_managed_platforms",
    "IBM": "it_consulting_and_systems_integration",
    "XYZ": "payments_transaction_and_fintech_processing",
    "FISV": "payments_transaction_and_fintech_processing",
    "FIS": "payments_transaction_and_fintech_processing",
    "CPAY": "payments_transaction_and_fintech_processing",
    "GPN": "payments_transaction_and_fintech_processing",
    "BR": "business_process_and_data_processing_services",
    "PAYX": "business_process_and_data_processing_services",
    "WNS": "business_process_and_data_processing_services",
    "SNX": "it_consulting_and_systems_integration",
    "CDW": "it_consulting_and_systems_integration",
}

KEYWORD_LANE_RULES = [
    ("cloud_infrastructure_and_managed_platforms", ["cloud", "hosting", "data center", "managed platform", "infrastructure"]),
    ("payments_transaction_and_fintech_processing", ["payment", "transaction", "merchant", "fintech", "banking", "card"]),
    ("business_process_and_data_processing_services", ["payroll", "outsourcing", "business process", "data processing", "back office"]),
    ("cybersecurity_network_and_it_operations_services", ["cyber", "security", "network operations", "monitoring", "technical support"]),
    ("dlt_crypto_and_digital_asset_infrastructure", ["blockchain", "distributed ledger", "crypto", "digital asset", "bitcoin"]),
    ("it_consulting_and_systems_integration", ["consulting", "integration", "systems", "technology solutions", "it services"]),
]


def build_computer_services_pipeline() -> dict[str, Any]:
    """Build and write the Computer Services pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]
    manual_inbound_tickers = load_manual_inbound_tickers()

    enriched = [enrich_company(company) for company in company_universe]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == COMPUTER_SERVICES_SUBSECTOR_CODE
        or company["ticker"] in manual_inbound_tickers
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
            "manual_reclassified_inbound_count": len(manual_inbound_tickers),
            "primary_subsector_companies": [
                shared_pipeline.summarize_company(company)
                for company in sorted(primary_companies, key=shared_pipeline.company_sort_key)
            ],
            "adjacent_product_service_candidates": [],
            "comparable_policy": "Comparable companies may come from outside the subsector later when service/product-level similarity is strong; the active seed universe starts with the 10101010 classification plus manual inbound corrections.",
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
            "current_stage": "CSV-classification seed plus manual inbound corrections and product/service-lane inference, enriched with cached official SEC filings where available.",
            "matching_rule": "Product/service lane similarity is the gating criterion. Computer Services covers IT consulting, systems integration, cloud operations, DLT consulting/infrastructure, data management/storage, repair, technical support, and network/system operations.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Computer Services settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = COMPUTER_SERVICES_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any]) -> dict[str, Any]:
    """Attach Computer Services product/service lane metadata to a company seed."""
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
    return "computer_services_general_review"


def load_manual_inbound_tickers() -> set[str]:
    """Load manually reclassified companies whose corrected subsector is 10101010."""
    if not HARDWARE_MANUAL_ACCURACY_REGISTRY_PATH.exists():
        return set()
    payload = load_json(HARDWARE_MANUAL_ACCURACY_REGISTRY_PATH)
    tickers = set()
    for record in payload.get("records", []):
        corrected_code = (
            record.get("third_pass_final_subsector_code")
            or record.get("corrected_subsector_code")
            or ""
        )
        if corrected_code != COMPUTER_SERVICES_SUBSECTOR_CODE:
            continue
        ticker = record.get("ticker", "").upper()
        if ticker:
            tickers.add(ticker)
    return tickers


def build_review_queue(
    company_profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build the analyst review queue with Computer Services specific flags."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for item in items:
        item["reason"] = str(item.get("reason", "")).replace(
            "electronic components",
            "computer services",
        )
    for product in products:
        if product["product_lane"] == "computer_services_general_review":
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
                    "review_type": "computer_services_fit_validation",
                    "priority": "high",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": product["product_lane"],
                    "reason": "Manual validation recommended: first-pass lane inference could not assign a specific Computer Services service lane from seed data alone.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for Computer Services."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Computer Services"
    app_payload["scope_note"] = (
        "ICB 10101010 scope: IT consulting, computer-system design, systems integration, cloud computing, "
        "DLT consulting/integration, network and systems operations, data management/storage, repair services, and technical support."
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
    payload = build_computer_services_pipeline()
    print("Computer Services pipeline written.")
    print("Company count:", payload["company_universe"]["primary_subsector_company_count"])
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
