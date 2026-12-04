"""Build completed-subsector layers for Software with the shared standard."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import audit_completed_subsector_contract as contract_audit
import build_completed_subsector_consistency_outputs as consistency
import build_completed_subsector_entity_comparable_layer as entity_comparable
import build_completed_subsector_manual_adjusted_universe as adjusted_universe
import build_completed_subsector_named_product_layer as named_layer
import build_completed_subsector_product_comparable_layer as product_comparable
import build_completed_subsector_product_entity_layer as entity_layer
import build_frontend_standard_postprocess as frontend_postprocess
import build_llm_revenue_reasoning_results as llm_results
import export_completed_subsector_final_csvs as final_export
from build_software_subsector_pipeline import SOFTWARE_DIR, SOFTWARE_SERVICES_SECTOR_DIR
from icb_technology_taxonomy import BASE_DIR


SUBSECTOR = {
    "code": "10101015",
    "label": "Software",
    "slug": "software",
    "dir": SOFTWARE_DIR,
    "final_csv_name": "software_final_all_data.csv",
    "standard_csv_name": "10101015_software_frontend_standardized_final_all_data.csv",
}

SUBSECTORS = [SUBSECTOR]
SECTOR_OUTPUTS_DIR = SOFTWARE_SERVICES_SECTOR_DIR / "outputs"
MANUAL_ACCURACY_PATH = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_REVENUE_OVERRIDE_PATH = SOFTWARE_DIR / "outputs" / "manual_revenue_top3_overrides.json"
MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = SOFTWARE_DIR / "outputs" / "manual_product_review_overrides.json"

SOFTWARE_LANE_PRODUCT_CATALOG = {
    "operating_systems_productivity_and_collaboration": [
        "operating systems",
        "productivity suites",
        "collaboration software",
        "communications software",
        "creative software",
    ],
    "enterprise_application_and_workflow_software": [
        "CRM software",
        "ERP software",
        "HCM software",
        "ITSM workflow software",
        "vertical business applications",
    ],
    "database_data_analytics_and_ai_software": [
        "database software",
        "cloud data warehouses",
        "analytics software",
        "AI platforms",
        "machine learning tools",
    ],
    "cybersecurity_software": [
        "endpoint security software",
        "cloud security software",
        "identity security software",
        "zero trust access software",
        "security operations software",
    ],
    "infrastructure_cloud_network_and_devops_software": [
        "observability software",
        "DevOps tools",
        "API platforms",
        "network software",
        "cloud automation software",
    ],
    "fintech_tax_accounting_and_transaction_software": [
        "tax preparation software",
        "accounting software",
        "payments enablement software",
        "risk analytics software",
        "financial workflow software",
    ],
    "design_engineering_and_eda_software": [
        "EDA software",
        "CAD software",
        "simulation software",
        "engineering design software",
        "product lifecycle software",
    ],
    "software_general_review": [
        "software",
        "application software",
        "platform software",
        "subscription software",
    ],
}

SOFTWARE_PRODUCT_CATEGORIES = {
    "productivity_collaboration_software": ["operating system", "productivity", "office", "collaboration", "communications", "creative"],
    "enterprise_workflow_software": ["crm", "erp", "hcm", "workflow", "service management", "enterprise application"],
    "data_ai_analytics_software": ["database", "data warehouse", "analytics", "business intelligence", "ai", "machine learning"],
    "cybersecurity_software": ["cybersecurity", "endpoint", "identity", "zero trust", "cloud security", "threat"],
    "infrastructure_devops_software": ["observability", "devops", "api", "network software", "cloud automation", "monitoring"],
    "fintech_tax_accounting_software": ["tax", "accounting", "payment", "risk", "credit", "financial workflow"],
    "design_engineering_eda_software": ["eda", "cad", "simulation", "engineering", "design software", "3d design"],
}

SOFTWARE_LANE_FALLBACK_CATEGORY = {
    "operating_systems_productivity_and_collaboration": "lane_productivity_collaboration_software_broad",
    "enterprise_application_and_workflow_software": "lane_enterprise_workflow_software_broad",
    "database_data_analytics_and_ai_software": "lane_data_ai_analytics_software_broad",
    "cybersecurity_software": "lane_cybersecurity_software_broad",
    "infrastructure_cloud_network_and_devops_software": "lane_infrastructure_devops_software_broad",
    "fintech_tax_accounting_and_transaction_software": "lane_fintech_tax_accounting_software_broad",
    "design_engineering_and_eda_software": "lane_design_engineering_eda_software_broad",
    "software_general_review": "lane_software_general_broad",
}

SOFTWARE_PRODUCT_TYPE_WORDS = {
    "application",
    "cloud",
    "collaboration",
    "cybersecurity",
    "data",
    "database",
    "devops",
    "digital",
    "engineering",
    "erp",
    "eda",
    "fintech",
    "hcm",
    "identity",
    "infrastructure",
    "network",
    "observability",
    "payment",
    "platform",
    "productivity",
    "saas",
    "security",
    "simulation",
    "software",
    "subscription",
    "transaction",
    "workflow",
}

SOFTWARE_KNOWN_PRODUCT_TERMS = {
    "Adobe Creative Cloud",
    "Adobe Document Cloud",
    "Autodesk AutoCAD",
    "Azure",
    "CrowdStrike Falcon",
    "Datadog",
    "Dynamics 365",
    "Microsoft 365",
    "MongoDB Atlas",
    "Oracle Cloud Infrastructure",
    "Oracle Database",
    "Palo Alto Prisma",
    "Sales Cloud",
    "ServiceNow",
    "Snowflake Data Cloud",
    "Windows",
}


def build_software_completed_layers(
    *,
    run_llm: bool,
    llm_limit: int,
    llm_priorities: set[str],
    fetch_external_sources: bool,
) -> dict[str, Any]:
    """Build all downstream completed-style outputs for Software."""
    configure_named_layer()
    named_payload = named_layer.build_named_product_layers()

    configure_entity_layer()
    entity_payload = entity_layer.build_product_entity_layers()

    configure_product_comparable_layer()
    product_comparable_payload = product_comparable.build_product_comparable_layers(fetch_external_sources=fetch_external_sources)

    configure_entity_comparable_layer()
    entity_comparable_payload = entity_comparable.build_entity_comparable_layers()

    llm_payload = None
    if run_llm:
        configure_llm_results()
        llm_payload = llm_results.build_llm_revenue_reasoning_results(
            limit=llm_limit,
            priorities=llm_priorities,
            model=None,
            dry_run=False,
            append_existing=True,
        )

    configure_final_export()
    final_payload = final_export.export_final_csvs()

    configure_adjusted_universe()
    adjusted_payload = adjusted_universe.build_manual_adjusted_universe()

    configure_consistency_outputs()
    consistency_payload = consistency.build_consistency_outputs()

    configure_contract_audit()
    contract_payload = contract_audit.audit_completed_subsector_contract()

    configure_frontend_postprocess()
    frontend_summary = frontend_postprocess.build_frontend_standard_postprocess(
        SECTOR_OUTPUTS_DIR / "frontend_standardized_current"
    )
    existing_llm_payload = {}
    if not llm_payload:
        llm_results_path = SOFTWARE_DIR / "outputs" / "llm_revenue_reasoning_results.json"
        if llm_results_path.exists():
            existing_llm_payload = load_json(llm_results_path)

    summary = {
        "build_id": "software_completed_layers_v1",
        "status": "generated",
        "subsector": serializable_config(SUBSECTOR),
        "named_product_records": named_payload.get("named_product_record_count", 0),
        "product_entity_records": entity_payload.get("product_entity_record_count", 0),
        "product_comparable_records": product_comparable_payload.get("product_comparable_record_count", 0),
        "entity_comparable_records": entity_comparable_payload.get("entity_comparable_record_count", 0),
        "llm_result_records": llm_payload.get("record_count", 0) if llm_payload else existing_llm_payload.get("record_count", 0),
        "llm_result_status": llm_payload.get("status", "") if llm_payload else existing_llm_payload.get("status", "not_run"),
        "final_exports": final_payload.get("exports", []),
        "active_product_display_row_count": adjusted_payload.get("active_product_display_row_count", 0),
        "contract_completion_gate": contract_payload.get("completion_gate", {}),
        "frontend_summary": {
            "output_dir": str((SECTOR_OUTPUTS_DIR / "frontend_standardized_current").relative_to(BASE_DIR)),
            "primary_company_count": frontend_summary.get("primary_company_display_row_count", ""),
            "membership_count": frontend_summary.get("subsector_membership_display_row_count", ""),
        },
        "consistency_outputs": consistency_payload.get("exports", []),
    }
    write_json(SOFTWARE_DIR / "outputs" / "software_completed_layers_summary.json", summary)
    return summary


def serializable_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe copy of a config record."""
    return {key: str(value) if isinstance(value, Path) else value for key, value in config.items()}


def configure_named_layer() -> None:
    """Configure named-product layer for Software."""
    named_layer.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    named_layer.MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH
    named_layer.SUBSECTORS = [{"code": SUBSECTOR["code"], "label": SUBSECTOR["label"], "dir": SUBSECTOR["dir"]}]
    named_layer.LANE_PRODUCT_CATALOG.update(SOFTWARE_LANE_PRODUCT_CATALOG)


def configure_entity_layer() -> None:
    """Configure product-entity layer for Software."""
    entity_layer.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    entity_layer.MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH
    entity_layer.SUBSECTORS = [{"code": SUBSECTOR["code"], "label": SUBSECTOR["label"], "dir": SUBSECTOR["dir"]}]
    entity_layer.PRODUCT_TYPE_WORDS.update(SOFTWARE_PRODUCT_TYPE_WORDS)
    entity_layer.KNOWN_PRODUCT_TERMS.update(SOFTWARE_KNOWN_PRODUCT_TERMS)


def configure_product_comparable_layer() -> None:
    """Configure product comparable layer for Software."""
    product_comparable.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    product_comparable.SUBSECTORS = [{"code": SUBSECTOR["code"], "label": SUBSECTOR["label"], "dir": SUBSECTOR["dir"]}]
    product_comparable.PRODUCT_CATEGORY_KEYWORDS.update(SOFTWARE_PRODUCT_CATEGORIES)
    product_comparable.LANE_FALLBACK_CATEGORY.update(SOFTWARE_LANE_FALLBACK_CATEGORY)
    product_comparable.load_manual_accuracy_index = load_manual_accuracy_index
    product_comparable.manual_record_for_subsector = manual_record_for_subsector
    product_comparable.manual_allows_anchor_in_subsector = manual_allows_anchor_in_subsector
    product_comparable.manual_allows_peer_candidate = manual_allows_peer_candidate


def configure_entity_comparable_layer() -> None:
    """Configure entity comparable layer for Software."""
    entity_comparable.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    entity_comparable.SUBSECTORS = [{"code": SUBSECTOR["code"], "label": SUBSECTOR["label"], "dir": SUBSECTOR["dir"]}]
    entity_comparable.PRODUCT_CATEGORY_KEYWORDS.update(SOFTWARE_PRODUCT_CATEGORIES)
    entity_comparable.LANE_FALLBACK_CATEGORY.update(SOFTWARE_LANE_FALLBACK_CATEGORY)
    entity_comparable.load_manual_accuracy_index = load_manual_accuracy_index
    entity_comparable.manual_allows_anchor_in_subsector = manual_allows_anchor_in_subsector
    entity_comparable.manual_allows_peer_candidate = manual_allows_peer_candidate
    entity_comparable.manual_routes_anchor_to_subsector = product_comparable.manual_routes_anchor_to_subsector


def configure_llm_results() -> None:
    """Configure LLM revenue reasoning to only run Software packets."""
    llm_results.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    llm_results.SUBSECTORS = [{"code": SUBSECTOR["code"], "label": SUBSECTOR["label"], "dir": SUBSECTOR["dir"]}]


def configure_final_export() -> None:
    """Configure final CSV export for Software."""
    final_export.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    final_export.MANUAL_REVENUE_OVERRIDE_PATH = MANUAL_REVENUE_OVERRIDE_PATH
    final_export.SUBSECTORS = [SUBSECTOR]
    final_export.load_manual_accuracy_index = load_manual_accuracy_index
    final_export.manual_record_for_subsector = manual_record_for_subsector


def configure_adjusted_universe() -> None:
    """Configure manual-adjusted universe builder for Software."""
    adjusted_universe.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    adjusted_universe.SUBSECTORS = [SUBSECTOR]
    adjusted_universe.COMPLETED_SUBSECTOR_CODES = {SUBSECTOR["code"]}
    adjusted_universe.SUBSECTOR_LABEL_BY_CODE = {SUBSECTOR["code"]: SUBSECTOR["label"]}


def configure_consistency_outputs() -> None:
    """Configure consistency/source-trace outputs for Software."""
    consistency.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    consistency.SUBSECTORS = [SUBSECTOR]


def configure_contract_audit() -> None:
    """Configure contract audit for Software."""
    contract_audit.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    contract_audit.SUBSECTORS = [SUBSECTOR]
    contract_audit.TARGETS = [
        {
            "check_id": "target:filing_reasoning_completed_coverage",
            "field": "filing_reasoning_coverage_status",
            "expected": "completed",
            "target_rate": 0.90,
            "description": "Active display companies should have completed filing/revenue reasoning through LLM execution or manual fourth-audit backfill.",
            "layer": "llm_layer",
        },
        {
            "check_id": "target:source_url_trace_coverage",
            "field": "product_entity_source_url_count",
            "minimum_number": 1,
            "target_rate": 0.90,
            "description": "Active display companies should have at least one URL-backed product entity source trace.",
            "layer": "source_trace",
        },
        {
            "check_id": "target:specific_product_entity_coverage",
            "field": "specific_product_entity_count",
            "minimum_number": 1,
            "target_rate": 0.80,
            "description": "Most active display companies should have model/SKU or named-platform entities beyond broad product families.",
            "layer": "product_entity_layer",
        },
    ]


def configure_frontend_postprocess() -> None:
    """Configure standardized frontend postprocess for Software."""
    frontend_postprocess.SECTOR_DIR = SOFTWARE_SERVICES_SECTOR_DIR
    frontend_postprocess.OUTPUTS_DIR = SECTOR_OUTPUTS_DIR
    frontend_postprocess.DEFAULT_OUTPUT_DIR = SECTOR_OUTPUTS_DIR / "frontend_standardized_current"
    frontend_postprocess.FALLBACK_SUBSECTORS = [SUBSECTOR]


def load_manual_accuracy_index() -> dict[str, dict[str, str]]:
    """Load Software manual accuracy index."""
    if not MANUAL_ACCURACY_PATH.exists():
        return {}
    payload = load_json(MANUAL_ACCURACY_PATH)
    records = [record for record in payload.get("records", []) if record.get("ticker")]
    index: dict[str, dict[str, str]] = {}
    by_ticker: dict[str, list[dict[str, str]]] = {}
    for record in records:
        ticker = str(record.get("ticker", "")).upper()
        source_code = str(record.get("source_subsector_code", ""))
        index[manual_index_key(ticker, source_code)] = record
        by_ticker.setdefault(ticker, []).append(record)
    for ticker, ticker_records in by_ticker.items():
        if len(ticker_records) == 1:
            index[ticker] = ticker_records[0]
    return index


def manual_record_for_subsector(
    ticker: str,
    source_subsector_code: str,
    index: dict[str, dict[str, str]] | None = None,
) -> dict[str, str] | None:
    """Return local manual record for one ticker/source-subsector pair."""
    idx = index or load_manual_accuracy_index()
    ticker = str(ticker).upper()
    return idx.get(manual_index_key(ticker, source_subsector_code)) or idx.get(ticker)


def manual_allows_anchor_in_subsector(
    ticker: str,
    subsector_code: str,
    index: dict[str, dict[str, str]] | None = None,
) -> bool:
    """Return whether a reviewed ticker should anchor current subsector output."""
    record = manual_record_for_subsector(ticker, subsector_code, index)
    if not record:
        return True
    scope = record.get("manual_effective_scope_status", "")
    return scope in {"current_subsector_validated", "machine_classification_unreviewed"} or (
        record.get("corrected_subsector_code") == subsector_code and scope != "reclassify_out_of_current_subsector"
    )


def manual_allows_peer_candidate(
    ticker: str,
    index: dict[str, dict[str, str]] | None = None,
    source_subsector_code: str = "",
) -> bool:
    """Return whether a manually reviewed ticker can remain in peer candidate universe."""
    record = manual_record_for_subsector(ticker, source_subsector_code or SUBSECTOR["code"], index)
    if not record:
        return True
    return record.get("manual_effective_scope_status", "") in {
        "current_subsector_validated",
        "current_subsector_adjacent_reference",
        "manual_scope_unclear",
    }


def manual_index_key(ticker: str, source_subsector_code: str) -> str:
    """Build manual accuracy index key."""
    return f"{str(ticker).upper()}|{source_subsector_code}"


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-llm", action="store_true", help="Execute OpenAI-backed LLM revenue reasoning packets.")
    parser.add_argument("--llm-limit", type=int, default=200)
    parser.add_argument("--llm-priorities", default="high,medium,low")
    parser.add_argument("--fetch-external-sources", action="store_true", help="Fetch supplemental external product pages.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    priorities = {item.strip() for item in args.llm_priorities.split(",") if item.strip()}
    summary = build_software_completed_layers(
        run_llm=args.run_llm,
        llm_limit=args.llm_limit,
        llm_priorities=priorities,
        fetch_external_sources=args.fetch_external_sources,
    )
    print("Software completed layers written.")
    print("Final exports:", summary["final_exports"])
    print("Active display rows:", summary["active_product_display_row_count"])
    print("Contract gate:", summary["contract_completion_gate"])


if __name__ == "__main__":
    main()
