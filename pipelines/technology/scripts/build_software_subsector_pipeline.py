"""Build the ICB Technology subsector pipeline for Software."""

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

SOFTWARE_SUBSECTOR_CODE = "10101015"
SOFTWARE_SERVICES_SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101010_software_and_computer_services"
)
SOFTWARE_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "subsectors" / "10101015_software"
PIPELINE_CONFIG_PATH = SOFTWARE_DIR / "pipeline_config.json"
OUTPUTS_DIR = SOFTWARE_DIR / "outputs"
REVIEW_DIR = SOFTWARE_DIR / "review"
PIPELINE_OUTPUT_PATH = OUTPUTS_DIR / "software_pipeline.json"
APP_PAYLOAD_PATH = OUTPUTS_DIR / "software_app_payload.json"
REVIEW_QUEUE_PATH = REVIEW_DIR / "software_review_queue.json"
SEC_FILING_INVENTORY_PATH = SOFTWARE_DIR / "inputs" / "sec_filing_inventory.json"
SEC_COMPANY_PROFILES_PATH = SOFTWARE_DIR / "inputs" / "sec_company_profiles.json"
MANUAL_SOFTWARE_LANE_OVERRIDE_PATH = SOFTWARE_DIR / "outputs" / "manual_software_lane_overrides.json"
GLOBAL_SEC_CACHE_INDEX_PATH = BASE_DIR / "data" / "processed" / "sec" / "official_filing_cache_index.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "technology"
    / "subsectors"
    / "10101015_software_pipeline.json"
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
    "operating_systems_productivity_and_collaboration": {
        "label": "Operating Systems, Productivity and Collaboration Software",
        "description": "Operating systems, productivity suites, collaboration tools, communications software, and consumer/professional desktop software.",
        "technology_tags": ["operating_systems", "productivity_software", "collaboration", "communications_software"],
        "deployment_context": ["desktop and mobile devices", "enterprise collaboration", "personal productivity", "hybrid work"],
        "customer_use_cases": ["document creation", "collaboration", "video meetings", "messaging", "device software"],
    },
    "enterprise_application_and_workflow_software": {
        "label": "Enterprise Application and Workflow Software",
        "description": "CRM, ERP, HCM, ITSM, finance, operations, vertical workflow, and business application software.",
        "technology_tags": ["enterprise_applications", "workflow", "crm", "erp", "hcm", "vertical_software"],
        "deployment_context": ["enterprise operations", "sales and service", "finance and HR", "industry workflows"],
        "customer_use_cases": ["workflow automation", "business process management", "customer management", "financial operations"],
    },
    "database_data_analytics_and_ai_software": {
        "label": "Database, Data Analytics and AI Software",
        "description": "Database platforms, data warehouses, analytics software, AI platforms, machine learning tools, and data infrastructure software.",
        "technology_tags": ["database", "data_platform", "analytics", "ai_software", "machine_learning"],
        "deployment_context": ["data platforms", "AI applications", "analytics teams", "developer data infrastructure"],
        "customer_use_cases": ["data storage", "analytics", "AI model deployment", "business intelligence", "data engineering"],
    },
    "cybersecurity_software": {
        "label": "Cybersecurity Software",
        "description": "Endpoint, cloud, network, identity, zero-trust, vulnerability, and security operations software.",
        "technology_tags": ["cybersecurity", "endpoint_security", "cloud_security", "identity_security", "zero_trust"],
        "deployment_context": ["enterprise security", "cloud workloads", "identity access", "security operations centers"],
        "customer_use_cases": ["threat detection", "identity protection", "secure access", "network defense", "risk management"],
    },
    "infrastructure_cloud_network_and_devops_software": {
        "label": "Infrastructure, Cloud, Network and DevOps Software",
        "description": "Cloud platform software, observability, DevOps tooling, API platforms, network software, edge software, and infrastructure automation.",
        "technology_tags": ["cloud_software", "devops", "observability", "network_software", "api_platform"],
        "deployment_context": ["cloud operations", "software development", "network and edge infrastructure", "IT operations"],
        "customer_use_cases": ["monitoring", "automation", "application delivery", "developer workflows", "network control"],
    },
    "fintech_tax_accounting_and_transaction_software": {
        "label": "FinTech, Tax, Accounting and Transaction Software",
        "description": "Financial, tax, accounting, payments-enablement, risk scoring, payroll-adjacent, and transaction software platforms.",
        "technology_tags": ["fintech_software", "tax_software", "accounting_software", "payments_software", "risk_analytics"],
        "deployment_context": ["small business finance", "consumer tax", "merchant commerce", "financial institutions"],
        "customer_use_cases": ["tax preparation", "accounting", "payments enablement", "credit scoring", "financial workflow"],
    },
    "design_engineering_and_eda_software": {
        "label": "Design, Engineering and EDA Software",
        "description": "Electronic design automation, simulation, CAD/CAM, industrial design, engineering, architecture, and scientific software.",
        "technology_tags": ["eda", "cad", "simulation", "engineering_software", "design_software"],
        "deployment_context": ["semiconductor design", "architecture and construction", "industrial engineering", "product design"],
        "customer_use_cases": ["chip design", "3D design", "simulation", "product lifecycle", "engineering analysis"],
    },
    "software_general_review": {
        "label": "Software General Review",
        "description": "Software companies pending source-backed lane validation against the ICB definition.",
        "technology_tags": ["software", "review_required", "application_software"],
        "deployment_context": ["technology software", "enterprise and consumer software"],
        "customer_use_cases": ["software publishing", "software distribution", "digital workflow"],
    },
}

TICKER_LANE_OVERRIDES = {
    "MSFT": "operating_systems_productivity_and_collaboration",
    "ORCL": "database_data_analytics_and_ai_software",
    "PLTR": "database_data_analytics_and_ai_software",
    "SAP": "enterprise_application_and_workflow_software",
    "CRM": "enterprise_application_and_workflow_software",
    "PANW": "cybersecurity_software",
    "CRWD": "cybersecurity_software",
    "INTU": "fintech_tax_accounting_and_transaction_software",
    "ADBE": "operating_systems_productivity_and_collaboration",
    "CDNS": "design_engineering_and_eda_software",
    "SNPS": "design_engineering_and_eda_software",
    "NOW": "enterprise_application_and_workflow_software",
    "NET": "infrastructure_cloud_network_and_devops_software",
    "ADP": "fintech_tax_accounting_and_transaction_software",
    "FTNT": "cybersecurity_software",
    "MSTR": "database_data_analytics_and_ai_software",
    "ADSK": "design_engineering_and_eda_software",
    "DDOG": "infrastructure_cloud_network_and_devops_software",
    "SNOW": "database_data_analytics_and_ai_software",
    "ROP": "enterprise_application_and_workflow_software",
    "WDAY": "enterprise_application_and_workflow_software",
    "ZM": "operating_systems_productivity_and_collaboration",
    "TWLO": "infrastructure_cloud_network_and_devops_software",
    "VRSN": "infrastructure_cloud_network_and_devops_software",
    "FICO": "fintech_tax_accounting_and_transaction_software",
    "TEAM": "infrastructure_cloud_network_and_devops_software",
    "ZS": "cybersecurity_software",
    "MDB": "database_data_analytics_and_ai_software",
    "IOT": "infrastructure_cloud_network_and_devops_software",
    "AKAM": "infrastructure_cloud_network_and_devops_software",
    "SSNC": "fintech_tax_accounting_and_transaction_software",
    "TOST": "fintech_tax_accounting_and_transaction_software",
    "PTC": "design_engineering_and_eda_software",
    "KSPI": "fintech_tax_accounting_and_transaction_software",
    "TYL": "enterprise_application_and_workflow_software",
    "OKTA": "cybersecurity_software",
    "HUBS": "enterprise_application_and_workflow_software",
    "CHKP": "cybersecurity_software",
}

KEYWORD_LANE_RULES = [
    ("cybersecurity_software", ["endpoint security", "zero trust", "sase", "firewall", "threat detection", "identity security", "identity governance", "privileged access", "vulnerability management", "cyber protection", "security platform", "security software", "secure access"]),
    ("design_engineering_and_eda_software", ["electronic design automation", "design automation", "computer-aided design", "cad software", "bim", "building information modeling", "simulation software", "engineering software", "3d design", "product lifecycle management"]),
    ("database_data_analytics_and_ai_software", ["data warehouse", "data cloud", "data platform", "database software", "analytics platform", "business intelligence", "machine learning", "artificial intelligence", "ai platform", "generative ai", "search platform"]),
    ("infrastructure_cloud_network_and_devops_software", ["observability", "application performance monitoring", "devops", "developer platform", "api platform", "content delivery network", "edge cloud", "infrastructure software", "backup and recovery", "data protection", "cloud management", "network software", "application delivery"]),
    ("fintech_tax_accounting_and_transaction_software", ["tax preparation", "accounting software", "payments software", "payment processing software", "banking software", "financial technology", "financial software", "risk analytics", "credit scoring", "merchant software"]),
    ("enterprise_application_and_workflow_software", ["customer relationship management", "crm", "enterprise resource planning", "erp", "human capital management", "hcm", "workflow automation", "business process", "supply chain software", "construction management", "insurance software", "field service", "document management", "agreement cloud", "marketing automation", "customer engagement"]),
    ("operating_systems_productivity_and_collaboration", ["productivity suite", "collaboration software", "video communications", "video conferencing", "office software", "creative cloud", "document cloud", "content collaboration", "file sharing", "website builder"]),
]


def build_software_pipeline() -> dict[str, Any]:
    """Build and write the Software pipeline payload."""
    configure_shared_pipeline()
    write_company_mappings()
    pipeline_config = load_json(PIPELINE_CONFIG_PATH)
    company_universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]
    manual_inbound_tickers = load_manual_inbound_tickers()

    official_filings_by_ticker = shared_pipeline.load_official_filings_by_ticker()
    enriched = [
        enrich_company(company, official_filings_by_ticker.get(company["ticker"].upper()))
        for company in company_universe
    ]
    primary_companies = [
        company
        for company in enriched
        if company["icb"]["subsector_code"] == SOFTWARE_SUBSECTOR_CODE
        or company["ticker"] in manual_inbound_tickers
    ]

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
            "comparable_policy": "Comparable companies may come from outside the subsector later when service/product-level similarity is strong; the active seed universe starts with the 10101015 classification plus manual inbound corrections.",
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
            "matching_rule": "Product/service lane similarity is the gating criterion. Software covers publishers and distributors of home or corporate software, including application software, infrastructure software, cybersecurity, data/AI software, design software, and workflow software. Computer game producers stay out of scope.",
        },
    }

    shared_pipeline.validate_payload(payload)
    write_json(PIPELINE_OUTPUT_PATH, payload)
    write_json(PROCESSED_PIPELINE_PATH, payload)
    write_json(REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_json(APP_PAYLOAD_PATH, build_app_payload(payload))
    return payload


def configure_shared_pipeline() -> None:
    """Point shared pipeline helpers at Software settings."""
    shared_pipeline.LANE_DEFINITIONS = LANE_DEFINITIONS
    shared_pipeline.TICKER_LANE_OVERRIDES = TICKER_LANE_OVERRIDES
    shared_pipeline.KEYWORD_LANE_RULES = KEYWORD_LANE_RULES
    shared_pipeline.ELECTRONIC_COMPONENTS_SUBSECTOR_CODE = SOFTWARE_SUBSECTOR_CODE
    shared_pipeline.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_pipeline.GLOBAL_SEC_CACHE_INDEX_PATH = GLOBAL_SEC_CACHE_INDEX_PATH


def enrich_company(company: dict[str, Any], sec_record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach Software product/service lane metadata to a company seed."""
    lane = infer_product_lane(company, sec_record)
    lane_definition = LANE_DEFINITIONS[lane]
    enriched = dict(company)
    enriched["product_lane"] = lane
    enriched["product_lane_label"] = lane_definition["label"]
    enriched["technology_tags"] = lane_definition["technology_tags"]
    enriched["deployment_context"] = lane_definition["deployment_context"]
    enriched["customer_use_cases"] = lane_definition["customer_use_cases"]
    return enriched


def infer_product_lane(company: dict[str, Any], sec_record: dict[str, Any] | None = None) -> str:
    """Infer a first-pass product/service lane from ticker and company text."""
    ticker = company["ticker"].upper()
    manual_lane = load_manual_lane_overrides().get(ticker, "")
    if manual_lane in LANE_DEFINITIONS:
        return manual_lane
    if ticker in TICKER_LANE_OVERRIDES:
        return TICKER_LANE_OVERRIDES[ticker]

    blob = build_lane_inference_blob(company, sec_record)
    lane_scores = []
    for lane, keywords in KEYWORD_LANE_RULES:
        score = sum(blob.count(keyword.lower()) for keyword in keywords)
        if score > 0:
            lane_scores.append((score, lane))
    if lane_scores:
        return sorted(lane_scores, reverse=True)[0][1]
    return "software_general_review"


def build_lane_inference_blob(company: dict[str, Any], sec_record: dict[str, Any] | None) -> str:
    """Build a conservative lane-inference text blob from seed and cached filing context."""
    pieces = [
        company.get("company_name", ""),
        company.get("notes", ""),
    ]
    if sec_record:
        sec = sec_record.get("sec", {})
        pieces.extend([sec.get("sic_description", ""), sec.get("entity_name", "")])
        filing = first_text_filing(sec_record)
        if filing:
            text_path = filing.get("local_text_path", "")
            path = BASE_DIR / text_path if text_path else None
            if path and path.exists():
                text = path.read_text(encoding="utf-8", errors="ignore")
                pieces.append(text[:160_000])
    return " ".join(str(piece or "") for piece in pieces).lower()


def first_text_filing(sec_record: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first cached annual/interim filing with local text."""
    for form_group in ({"10-K", "20-F"}, {"10-Q", "6-K"}):
        for filing in sec_record.get("filings", []):
            if filing.get("form_type") in form_group and filing.get("local_text_path"):
                return filing
    for filing in sec_record.get("filings", []):
        if filing.get("local_text_path"):
            return filing
    return None


def load_manual_lane_overrides() -> dict[str, str]:
    """Load analyst-confirmed Software lane overrides."""
    if hasattr(load_manual_lane_overrides, "_cache"):
        return getattr(load_manual_lane_overrides, "_cache")
    output: dict[str, str] = {}
    if MANUAL_SOFTWARE_LANE_OVERRIDE_PATH.exists():
        payload = load_json(MANUAL_SOFTWARE_LANE_OVERRIDE_PATH)
        for record in payload.get("records", []):
            ticker = str(record.get("ticker", "")).upper()
            lane = str(record.get("manual_product_lane", ""))
            if ticker and lane in LANE_DEFINITIONS:
                output[ticker] = lane
    setattr(load_manual_lane_overrides, "_cache", output)
    return output


def load_manual_inbound_tickers() -> set[str]:
    """Load manually reclassified companies whose corrected subsector is 10101015."""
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
        if corrected_code != SOFTWARE_SUBSECTOR_CODE:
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
    """Build the analyst review queue with Software specific flags."""
    items = shared_pipeline.build_review_queue(company_profiles, products, comparisons)
    for item in items:
        item["reason"] = str(item.get("reason", "")).replace(
            "electronic components",
            "software",
        )
    for product in products:
        if product["product_lane"] == "software_general_review":
            items.append(
                {
                    "review_id": f"review_subsector_fit_{product['product_id']}",
            "review_type": "software_fit_validation",
                    "priority": "high",
                    "company_id": product["company_id"],
                    "company_name": product["company_name"],
                    "ticker": product["ticker"],
                    "product_lane": product["product_lane"],
                    "reason": "Manual validation recommended: first-pass lane inference could not assign a specific Software product lane from seed data alone.",
                }
            )
    return shared_pipeline.dedupe_review_items(items) if hasattr(shared_pipeline, "dedupe_review_items") else items


def build_app_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a compact front-end payload for Software."""
    app_payload = shared_pipeline.build_app_payload(payload)
    app_payload["subsector_focus"] = "Software"
    app_payload["scope_note"] = (
        "ICB 10101015 scope: publishers and distributors of computer software for home or corporate use; "
        "computer game producers are excluded and should remain review/exclude candidates."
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
    payload = build_software_pipeline()
    print("Software pipeline written.")
    print("Company count:", payload["company_universe"]["primary_subsector_company_count"])
    print("Review items:", len(payload["review_queue"]))
    print("Output:", str(PIPELINE_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
