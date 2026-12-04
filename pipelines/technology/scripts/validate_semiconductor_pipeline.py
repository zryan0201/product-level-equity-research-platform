"""Validate the Technology/Semiconductors pipeline before wider expansion."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from semiconductor_peer_tiers import PEER_TIER_CODES, count_peer_tiers

TECHNOLOGY_DIR = BASE_DIR / "technology"
SEMICONDUCTOR_DIR = (
    TECHNOLOGY_DIR
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "subsectors"
    / "10102010_semiconductors"
)

TAXONOMY_PATH = BASE_DIR / "data" / "taxonomy" / "icb_technology_v5_2026.json"
MASTER_COMPANY_UNIVERSE_PATH = TECHNOLOGY_DIR / "master" / "inputs" / "company_universe_registry.json"
SEMICONDUCTOR_SEED_PATH = SEMICONDUCTOR_DIR / "inputs" / "company_seed_registry.json"
SEC_INVENTORY_PATH = SEMICONDUCTOR_DIR / "inputs" / "sec_filing_inventory.json"
PIPELINE_PATH = SEMICONDUCTOR_DIR / "outputs" / "semiconductors_pipeline.json"
PROCESSED_PIPELINE_PATH = (
    BASE_DIR / "data" / "processed" / "technology" / "subsectors" / "10102010_semiconductors_pipeline.json"
)
APP_PAYLOAD_PATH = SEMICONDUCTOR_DIR / "outputs" / "semiconductors_app_payload.json"
PIPELINE_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "semiconductors_review_queue.json"

PILOT_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_extraction_pilot.json"
PILOT_PROFILES_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_company_profiles.json"
PILOT_SEGMENTS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_segments.json"
PILOT_PRODUCTS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_products.json"
PILOT_COMPARISONS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_comparisons.json"
PILOT_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "source_backed_pilot_review_queue.json"

FULL_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_full_pipeline.json"
FULL_PROFILES_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_full_company_profiles.json"
FULL_SEGMENTS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_full_segments.json"
FULL_PRODUCTS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_full_products.json"
FULL_COMPARISONS_PATH = SEMICONDUCTOR_DIR / "outputs" / "source_backed_full_comparisons.json"
FULL_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "source_backed_full_review_queue.json"
FULL_REVIEW_DECISIONS_JSON_PATH = SEMICONDUCTOR_DIR / "review" / "source_backed_full_review_decisions.json"

NLP_DISCOVERY_PATH = SEMICONDUCTOR_DIR / "outputs" / "nlp_comparable_discovery.json"
REVENUE_CONTEXT_PATH = SEMICONDUCTOR_DIR / "outputs" / "revenue_source_context.json"
REVENUE_PRODUCT_MAP_JSON_PATH = SEMICONDUCTOR_DIR / "outputs" / "revenue_product_map.json"
REVENUE_PRODUCT_MAP_CSV_PATH = SEMICONDUCTOR_DIR / "outputs" / "revenue_product_map.csv"
REVENUE_PRODUCT_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "revenue_product_map_review_queue.json"
REVENUE_MANUAL_OVERRIDES_JSON_PATH = SEMICONDUCTOR_DIR / "review" / "revenue_product_manual_overrides.json"
REVENUE_MANUAL_OVERRIDES_CSV_PATH = SEMICONDUCTOR_DIR / "review" / "revenue_product_manual_overrides.csv"
REVENUE_PRODUCT_QUALITY_JSON_PATH = SEMICONDUCTOR_DIR / "outputs" / "revenue_product_quality_assessment.json"
REVENUE_PRODUCT_QUALITY_CSV_PATH = SEMICONDUCTOR_DIR / "outputs" / "revenue_product_quality_assessment.csv"
REVENUE_PRODUCT_QUALITY_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "revenue_product_quality_review_queue.json"
LLM_REVENUE_REASONING_PACKETS_PATH = SEMICONDUCTOR_DIR / "outputs" / "llm_revenue_reasoning_packets.json"
NLP_EVIDENCE_INDEX_PATH = SEMICONDUCTOR_DIR / "outputs" / "nlp_product_evidence_index.json"
NLP_CANDIDATES_PATH = SEMICONDUCTOR_DIR / "outputs" / "nlp_comparable_candidates.json"
NLP_REVIEW_PATH = SEMICONDUCTOR_DIR / "review" / "nlp_comparable_review_queue.json"
NLP_REVIEW_DECISIONS_JSON_PATH = SEMICONDUCTOR_DIR / "review" / "nlp_comparable_review_decisions.json"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = SEMICONDUCTOR_DIR / "review" / "human_judgment_registry.json"
HUMAN_JUDGMENT_REGISTRY_CSV_PATH = SEMICONDUCTOR_DIR / "review" / "human_judgment_registry.csv"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = SEMICONDUCTOR_DIR / "outputs" / "human_validated_comparable_map.json"
HUMAN_VALIDATED_COMPARABLE_MAP_CSV_PATH = SEMICONDUCTOR_DIR / "outputs" / "human_validated_comparable_map.csv"

EXPECTED_TAXONOMY_NODES = {
    "10": ("Industry", "Technology", ""),
    "1010": ("Supersector", "Technology", "10"),
    "101010": ("Sector", "Software and Computer Services", "1010"),
    "10101010": ("Subsector", "Computer Services", "101010"),
    "10101015": ("Subsector", "Software", "101010"),
    "10101020": ("Subsector", "Consumer Digital Services", "101010"),
    "101020": ("Sector", "Technology Hardware and Equipment", "1010"),
    "10102010": ("Subsector", "Semiconductors", "101020"),
    "10102015": ("Subsector", "Electronic Components", "101020"),
    "10102020": ("Subsector", "Production Technology Equipment", "101020"),
    "10102030": ("Subsector", "Computer Hardware", "101020"),
    "10102035": ("Subsector", "Electronic Office Equipment", "101020"),
}

PILOT_TICKERS = {"NVDA", "AMD", "INTC", "AVGO", "TSM"}


class Audit:
    """Collect validation findings and metrics."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []
        self.metrics: dict[str, Any] = {}

    def require(self, condition: bool, message: str) -> None:
        if not condition:
            self.failures.append(message)

    def warn_if(self, condition: bool, message: str) -> None:
        if condition:
            self.warnings.append(message)

    def metric(self, key: str, value: Any) -> None:
        self.metrics[key] = value


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def rel(path: Path | str) -> str:
    candidate = Path(path)
    try:
        return str(candidate.relative_to(BASE_DIR))
    except ValueError:
        return str(candidate)


def project_path(path: str | Path) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return BASE_DIR / candidate


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def expected_first_pass_comparison_count(products: list[dict[str, Any]]) -> int:
    """Return the deterministic comparison count implied by product-lane buckets."""
    lane_counts: dict[str, int] = {}
    for product in products:
        lane = product.get("product_lane", "")
        lane_counts[lane] = lane_counts.get(lane, 0) + 1
    return sum(
        min(5, lane_counts.get(product.get("product_lane", ""), 0) - 1)
        for product in products
        if product.get("comparison_scope") == "primary_subsector"
    )


def expected_first_pass_review_count(
    profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> int:
    """Return the deterministic review count implied by the first-pass review policy."""
    adjacent_count = sum(
        1
        for profile in profiles
        if profile.get("comparison_scope") == "adjacent_product_service_candidate"
    )
    cross_taxonomy_count = sum(
        1
        for comparison in comparisons
        if comparison.get("taxonomy_distance") != "same_subsector"
    )
    return len(products) + adjacent_count + cross_taxonomy_count


def anchor_in_text(anchor: str, text: str) -> bool:
    return normalize_text(anchor) in normalize_text(text)


def collect_source_ids(value: Any) -> set[str]:
    source_ids: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"source_id", "source_ids", "sources"}:
                if isinstance(child, str):
                    source_ids.add(child)
                elif isinstance(child, list):
                    source_ids.update(item for item in child if isinstance(item, str))
            source_ids.update(collect_source_ids(child))
    elif isinstance(value, list):
        for child in value:
            source_ids.update(collect_source_ids(child))
    return source_ids


def validate_taxonomy(audit: Audit, taxonomy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    nodes = {node["code"]: node for node in taxonomy.get("nodes", [])}
    audit.metric("taxonomy_node_count", len(nodes))
    for code, (level_name, label, parent_code) in EXPECTED_TAXONOMY_NODES.items():
        node = nodes.get(code)
        audit.require(node is not None, f"Missing ICB taxonomy node {code} {label}.")
        if not node:
            continue
        audit.require(node.get("level_name") == level_name, f"Taxonomy node {code} has wrong level.")
        audit.require(node.get("label") == label, f"Taxonomy node {code} has wrong label.")
        audit.require(node.get("parent_code", "") == parent_code, f"Taxonomy node {code} has wrong parent.")
    return nodes


def validate_company_universe(
    audit: Audit,
    master: dict[str, Any],
    taxonomy_nodes: dict[str, dict[str, Any]],
) -> None:
    companies = master.get("companies", [])
    audit.metric("technology_company_count", len(companies))
    audit.require(master.get("company_count") == len(companies), "Master company_count does not match companies length.")
    audit.require(len(companies) == 768, "Technology master universe should contain 768 companies.")

    tickers: dict[str, int] = {}
    for company in companies:
        ticker = company.get("ticker", "")
        tickers[ticker] = tickers.get(ticker, 0) + 1
        icb = company.get("icb", {})
        subsector_code = icb.get("subsector_code")
        sector_code = icb.get("sector_code")
        audit.require(subsector_code in taxonomy_nodes, f"{ticker} maps to unknown ICB subsector {subsector_code}.")
        audit.require(sector_code in taxonomy_nodes, f"{ticker} maps to unknown ICB sector {sector_code}.")

    duplicate_tickers = sorted(ticker for ticker, count in tickers.items() if count > 1)
    audit.warn_if(bool(duplicate_tickers), f"Duplicate ticker rows in master universe: {', '.join(duplicate_tickers[:12])}.")

    seed_paths = sorted((TECHNOLOGY_DIR / "sectors").glob("*/subsectors/*/inputs/company_seed_registry.json"))
    seed_total = 0
    seed_counts: dict[str, int] = {}
    for path in seed_paths:
        payload = load_json(path)
        companies_for_seed = payload.get("companies", [])
        seed_total += len(companies_for_seed)
        subsector_code = payload.get("subsector_code", path.parts[-3].split("_", 1)[0])
        seed_counts[subsector_code] = len(companies_for_seed)
        audit.require(
            payload.get("company_count") == len(companies_for_seed),
            f"{rel(path)} company_count does not match companies length.",
        )
    audit.metric("subsector_seed_counts", dict(sorted(seed_counts.items())))
    audit.require(seed_total == len(companies), "Subsector seed registries do not sum to master company count.")


def validate_sec_inventory(audit: Audit, sec_inventory: dict[str, Any]) -> set[str]:
    companies = sec_inventory.get("companies", [])
    filings = [filing for company in companies for filing in company.get("filings", [])]
    audit.metric("sec_company_count", len(companies))
    audit.metric("sec_filing_count", len(filings))
    audit.require(sec_inventory.get("company_count") == len(companies), "SEC company_count does not match companies length.")
    audit.require(sec_inventory.get("filing_count") == len(filings), "SEC filing_count does not match filings length.")
    audit.require(len(sec_inventory.get("errors", [])) == 0, "SEC inventory contains errors.")

    resolved = [company for company in companies if company.get("status") == "resolved"]
    audit.metric("sec_resolved_company_count", len(resolved))
    audit.require(len(resolved) == len(companies), "Not every SEC inventory company is resolved.")

    source_ids: set[str] = set()
    missing_files: list[str] = []
    missing_annual: list[str] = []
    missing_interim: list[str] = []
    for company in companies:
        company_filings = company.get("filings", [])
        forms = {filing.get("form_type") for filing in company_filings}
        ticker = company.get("ticker", "")
        if not forms.intersection({"10-K", "20-F"}):
            missing_annual.append(ticker)
        if not forms.intersection({"10-Q", "6-K"}):
            missing_interim.append(ticker)
        for filing in company_filings:
            source_id = filing.get("source_id")
            if source_id:
                source_ids.add(source_id)
            for field in ("local_raw_path", "local_text_path"):
                path = filing.get(field)
                if path and not project_path(path).exists():
                    missing_files.append(path)
    audit.require(not missing_files, f"SEC filing cache has missing local files: {missing_files[:5]}.")
    audit.warn_if(bool(missing_annual), f"SEC inventory companies without annual 10-K/20-F: {', '.join(missing_annual[:10])}.")
    audit.warn_if(bool(missing_interim), f"SEC inventory companies without interim 10-Q/6-K: {', '.join(missing_interim[:10])}.")
    return source_ids


def validate_pipeline(
    audit: Audit,
    pipeline: dict[str, Any],
    processed_pipeline: dict[str, Any],
    app_payload: dict[str, Any],
    pipeline_review: dict[str, Any],
    seed: dict[str, Any],
) -> set[str]:
    universe = pipeline.get("company_universe", {})
    profiles = pipeline.get("company_profiles", [])
    products = pipeline.get("products", [])
    segments = pipeline.get("segments", [])
    comparisons = pipeline.get("comparison_records", [])
    review_queue = pipeline.get("review_queue", [])
    source_inventory = pipeline.get("source_inventory", [])

    audit.metric("semiconductor_primary_company_count", universe.get("primary_subsector_company_count"))
    audit.metric("semiconductor_adjacent_candidate_count", universe.get("adjacent_product_service_candidate_count"))
    audit.metric("semiconductor_profile_count", len(profiles))
    audit.metric("semiconductor_comparison_count", len(comparisons))
    audit.metric("semiconductor_review_count", len(review_queue))
    audit.metric("semiconductor_source_count", len(source_inventory))

    audit.require(seed.get("company_count") == 96, "Semiconductor seed should contain 96 primary companies.")
    audit.require(universe.get("primary_subsector_company_count") == seed.get("company_count"), "Pipeline primary count differs from seed count.")
    audit.require(universe.get("adjacent_product_service_candidate_count") == 37, "Pipeline adjacent candidate count should be 37.")
    audit.require(len(profiles) == 133, "Pipeline should have 133 company profiles.")
    audit.require(len(products) == len(profiles), "Pipeline products count should match company profiles count.")
    audit.require(len(segments) == len(profiles), "Pipeline segments count should match company profiles count.")
    audit.require(
        len(comparisons) == expected_first_pass_comparison_count(products),
        "Pipeline first-pass comparison count does not match product-lane distribution.",
    )
    audit.require(
        len(review_queue) == expected_first_pass_review_count(profiles, products, comparisons),
        "Pipeline first-pass review count does not match the generated review policy.",
    )
    audit.require(pipeline == processed_pipeline, "Processed semiconductor pipeline copy differs from canonical output.")

    source_ids = {source.get("source_id") for source in source_inventory if source.get("source_id")}
    product_ids = {product.get("product_id") for product in products}
    profile_ids = {profile.get("company_id") for profile in profiles}
    primary_ids = {
        profile.get("company_id")
        for profile in profiles
        if profile.get("comparison_scope") == "primary_subsector"
    }
    review_ids = {item.get("comparison_id") for item in review_queue if item.get("comparison_id")}

    audit.require(len(profile_ids) == len(profiles), "Duplicate company_id values in pipeline company profiles.")
    audit.require(len(product_ids) == len(products), "Duplicate product_id values in pipeline products.")
    audit.require(
        all(company.get("icb", {}).get("subsector_code") == "10102010" for company in seed.get("companies", [])),
        "Semiconductor seed contains a company outside ICB 10102010.",
    )

    missing_source_refs = sorted(collect_source_ids(pipeline) - source_ids - {"src_cached_sec_filings"})
    audit.require(not missing_source_refs, f"Pipeline references unknown source ids: {missing_source_refs[:10]}.")

    missing_sec_files = []
    for source in source_inventory:
        if source.get("source_type") != "sec_filing":
            continue
        for field in ("local_raw_path", "local_text_path"):
            path = source.get(field)
            if path and not project_path(path).exists():
                missing_sec_files.append(path)
    audit.require(not missing_sec_files, f"Pipeline source inventory has missing local files: {missing_sec_files[:5]}.")

    bad_comparisons: list[str] = []
    unreviewed_cross_taxonomy: list[str] = []
    for comparison in comparisons:
        comparison_id = comparison.get("comparison_id", "")
        if comparison.get("anchor_product_id") not in product_ids:
            bad_comparisons.append(f"{comparison_id}: missing anchor product")
        if comparison.get("peer_product_id") not in product_ids:
            bad_comparisons.append(f"{comparison_id}: missing peer product")
        if comparison.get("anchor_company_id") == comparison.get("peer_company_id"):
            bad_comparisons.append(f"{comparison_id}: self comparison")
        if comparison.get("anchor_company_id") not in primary_ids:
            bad_comparisons.append(f"{comparison_id}: anchor is not primary subsector")
        if comparison.get("taxonomy_distance") != "same_subsector" and comparison_id not in review_ids:
            unreviewed_cross_taxonomy.append(comparison_id)
    audit.require(not bad_comparisons, f"Bad comparison records: {bad_comparisons[:10]}.")
    audit.require(not unreviewed_cross_taxonomy, f"Cross-taxonomy comparisons missing review items: {unreviewed_cross_taxonomy[:10]}.")

    app_counts = app_payload.get("company_counts", {})
    audit.require(app_counts.get("primary_subsector") == universe.get("primary_subsector_company_count"), "App payload primary count mismatch.")
    audit.require(app_counts.get("adjacent_candidates") == universe.get("adjacent_product_service_candidate_count"), "App payload adjacent count mismatch.")
    audit.require(app_payload.get("review_queue_count") == len(review_queue), "App payload review_queue_count mismatch.")
    audit.require(pipeline_review.get("review_count") == len(review_queue), "Review queue file count mismatch.")
    audit.require(pipeline_review.get("items") == review_queue, "Review queue file items differ from pipeline payload.")
    return source_ids


def validate_pilot(
    audit: Audit,
    pilot: dict[str, Any],
    split_profiles: dict[str, Any],
    split_segments: dict[str, Any],
    split_products: dict[str, Any],
    split_comparisons: dict[str, Any],
    split_review: dict[str, Any],
    app_payload: dict[str, Any],
    available_source_ids: set[str],
) -> None:
    profiles = pilot.get("company_profiles", [])
    segments = pilot.get("segments", [])
    products = pilot.get("products", [])
    comparisons = pilot.get("comparison_records", [])
    review_queue = pilot.get("review_queue", [])
    summary = pilot.get("summary", {})

    audit.metric("pilot_company_count", len(profiles))
    audit.metric("pilot_segment_count", len(segments))
    audit.metric("pilot_product_count", len(products))
    audit.metric("pilot_comparison_count", len(comparisons))
    audit.metric("pilot_review_count", len(review_queue))

    audit.require(set(pilot.get("pilot_tickers", [])) == PILOT_TICKERS, "Pilot tickers differ from expected 5-company set.")
    audit.require(summary.get("company_count") == len(profiles), "Pilot summary company_count mismatch.")
    audit.require(summary.get("segment_count") == len(segments), "Pilot summary segment_count mismatch.")
    audit.require(summary.get("product_count") == len(products), "Pilot summary product_count mismatch.")
    audit.require(summary.get("comparison_count") == len(comparisons), "Pilot summary comparison_count mismatch.")
    audit.require(summary.get("review_count") == len(review_queue), "Pilot summary review_count mismatch.")
    audit.require(split_profiles.get("company_profiles") == profiles, "Split company profiles file differs from pilot.")
    audit.require(split_segments.get("segments") == segments, "Split segments file differs from pilot.")
    audit.require(split_products.get("products") == products, "Split products file differs from pilot.")
    audit.require(split_comparisons.get("comparison_records") == comparisons, "Split comparisons file differs from pilot.")
    audit.require(split_review.get("items") == review_queue, "Split review file differs from pilot.")

    product_ids = {product.get("product_id") for product in products}
    missing_product_refs: list[str] = []
    for comparison in comparisons:
        if comparison.get("anchor_product_id") not in product_ids:
            missing_product_refs.append(f"{comparison.get('comparison_id')}: missing anchor product")
        if comparison.get("peer_product_id") not in product_ids:
            missing_product_refs.append(f"{comparison.get('comparison_id')}: missing peer product")
    audit.require(not missing_product_refs, f"Pilot comparisons reference missing products: {missing_product_refs[:10]}.")

    unknown_sources = sorted(collect_source_ids(pilot) - available_source_ids)
    audit.require(not unknown_sources, f"Pilot references unknown source ids: {unknown_sources[:10]}.")

    missing_anchor_matches: list[str] = []
    for record_type, records in (
        ("company_profile", profiles),
        ("segment", segments),
        ("product", products),
        ("comparison", comparisons),
    ):
        for record in records:
            for evidence in record.get("evidence", []):
                local_text_path = evidence.get("local_text_path")
                matched_anchor = evidence.get("matched_anchor")
                if not local_text_path or not matched_anchor:
                    missing_anchor_matches.append(f"{record_type}: missing evidence path or anchor")
                    continue
                path = project_path(local_text_path)
                if not path.exists():
                    missing_anchor_matches.append(f"{record_type}: missing evidence file {local_text_path}")
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                if not anchor_in_text(matched_anchor, text):
                    missing_anchor_matches.append(f"{record_type}: anchor not found in {local_text_path}")
    audit.require(not missing_anchor_matches, f"Pilot evidence anchors failed validation: {missing_anchor_matches[:10]}.")

    missing_evidence_reviews = [
        item
        for item in review_queue
        if item.get("review_type") in {"missing_source_evidence", "source_anchor_not_found"}
    ]
    audit.require(not missing_evidence_reviews, "Pilot review queue still contains missing-source-evidence items.")

    app_pilot = app_payload.get("source_backed_pilot", {})
    audit.require(app_pilot.get("summary") == summary, "App payload source_backed_pilot summary mismatch.")


def validate_full_source_backed_layer(
    audit: Audit,
    full: dict[str, Any],
    split_profiles: dict[str, Any],
    split_segments: dict[str, Any],
    split_products: dict[str, Any],
    split_comparisons: dict[str, Any],
    split_review: dict[str, Any],
    app_payload: dict[str, Any],
    available_source_ids: set[str],
) -> None:
    profiles = full.get("company_profiles", [])
    segments = full.get("segments", [])
    products = full.get("products", [])
    comparisons = full.get("comparison_records", [])
    review_queue = full.get("review_queue", [])
    summary = full.get("summary", {})
    evidence_coverage = full.get("evidence_coverage", {})

    audit.metric("full_company_count", len(profiles))
    audit.metric("full_segment_count", len(segments))
    audit.metric("full_product_count", len(products))
    audit.metric("full_comparison_count", len(comparisons))
    audit.metric("full_review_count", len(review_queue))
    audit.metric("full_product_status_counts", evidence_coverage.get("product_source_backed_status_counts", {}))
    audit.metric("full_comparison_status_counts", evidence_coverage.get("comparison_source_backed_status_counts", {}))

    audit.require(summary.get("company_count") == len(profiles), "Full summary company_count mismatch.")
    audit.require(summary.get("segment_count") == len(segments), "Full summary segment_count mismatch.")
    audit.require(summary.get("product_count") == len(products), "Full summary product_count mismatch.")
    audit.require(summary.get("comparison_count") == len(comparisons), "Full summary comparison_count mismatch.")
    audit.require(summary.get("review_count") == len(review_queue), "Full summary review_count mismatch.")
    audit.require(len(profiles) == 133, "Full source-backed layer should contain 133 company profiles.")
    audit.require(len(segments) == 133, "Full source-backed layer should contain 133 segments.")
    audit.require(len(products) == 133, "Full source-backed layer should contain 133 products.")
    audit.require(
        len(comparisons) == expected_first_pass_comparison_count(products),
        "Full source-backed comparison count does not match product-lane distribution.",
    )

    audit.require(split_profiles.get("company_profiles") == profiles, "Full split company profiles file differs from full payload.")
    audit.require(split_segments.get("segments") == segments, "Full split segments file differs from full payload.")
    audit.require(split_products.get("products") == products, "Full split products file differs from full payload.")
    audit.require(split_comparisons.get("comparison_records") == comparisons, "Full split comparisons file differs from full payload.")
    audit.require(split_review.get("items") == review_queue, "Full split review file differs from full payload.")
    audit.require(split_review.get("review_count") == len(review_queue), "Full split review count mismatch.")

    product_ids = {product.get("product_id") for product in products}
    segment_ids = {segment.get("segment_id") for segment in segments}
    profile_ids = {profile.get("company_id") for profile in profiles}
    audit.require(len(product_ids) == len(products), "Duplicate product_id values in full source-backed products.")
    audit.require(len(segment_ids) == len(segments), "Duplicate segment_id values in full source-backed segments.")
    audit.require(len(profile_ids) == len(profiles), "Duplicate company_id values in full source-backed profiles.")

    missing_product_evidence = [product["product_id"] for product in products if not product.get("evidence")]
    missing_profile_evidence = [profile["company_id"] for profile in profiles if not profile.get("evidence")]
    audit.require(not missing_product_evidence, f"Full products missing source evidence: {missing_product_evidence[:10]}.")
    audit.require(not missing_profile_evidence, f"Full profiles missing source evidence: {missing_profile_evidence[:10]}.")
    audit.require(
        evidence_coverage.get("products_with_evidence") == len(products),
        "Full evidence coverage products_with_evidence mismatch.",
    )
    audit.require(
        evidence_coverage.get("company_profiles_with_evidence") == len(profiles),
        "Full evidence coverage company_profiles_with_evidence mismatch.",
    )

    product_status_counts = evidence_coverage.get("product_source_backed_status_counts", {})
    audit.require(product_status_counts.get("missing_evidence", 0) == 0, "Full layer has products with missing evidence.")
    audit.warn_if(
        product_status_counts.get("generic_business_context", 0) > 0,
        f"Full layer has {product_status_counts.get('generic_business_context')} product(s) using generic business context.",
    )

    bad_comparisons: list[str] = []
    for comparison in comparisons:
        comparison_id = comparison.get("comparison_id", "")
        if comparison.get("anchor_product_id") not in product_ids:
            bad_comparisons.append(f"{comparison_id}: missing anchor product")
        if comparison.get("peer_product_id") not in product_ids:
            bad_comparisons.append(f"{comparison_id}: missing peer product")
        if len(comparison.get("evidence", [])) < 2:
            bad_comparisons.append(f"{comparison_id}: missing paired evidence")
    audit.require(not bad_comparisons, f"Full comparison records failed integrity checks: {bad_comparisons[:10]}.")

    unknown_sources = sorted(collect_source_ids(full) - available_source_ids - {"src_cached_sec_filings"})
    audit.require(not unknown_sources, f"Full layer references unknown source ids: {unknown_sources[:10]}.")

    missing_anchor_matches = validate_evidence_anchors(
        (
            ("full_company_profile", profiles),
            ("full_segment", segments),
            ("full_product", products),
            ("full_comparison", comparisons),
        )
    )
    audit.require(not missing_anchor_matches, f"Full evidence anchors failed validation: {missing_anchor_matches[:10]}.")

    app_full = app_payload.get("source_backed_full", {})
    audit.require(app_full.get("summary") == summary, "App payload source_backed_full summary mismatch.")
    audit.require(
        app_full.get("evidence_coverage") == evidence_coverage,
        "App payload source_backed_full evidence coverage mismatch.",
    )


def validate_review_decisions(
    audit: Audit,
    decisions_payload: dict[str, Any],
    full_review: dict[str, Any],
) -> None:
    """Validate that the decisions template covers the full review queue."""
    decisions = decisions_payload.get("items", [])
    review_items = full_review.get("items", [])
    decision_ids = {item.get("review_id") for item in decisions}
    review_ids = {item.get("review_id") for item in review_items}
    audit.metric("review_decision_count", len(decisions))
    audit.metric("review_decision_pending_count", decisions_payload.get("pending_count"))
    audit.require(decisions_payload.get("review_count") == len(decisions), "Review decisions count mismatch.")
    audit.require(len(decision_ids) == len(decisions), "Duplicate review_id values in review decisions.")
    audit.require(decision_ids == review_ids, "Review decisions do not cover exactly the full review queue.")
    audit.require(
        decisions_payload.get("pending_count") == sum(1 for item in decisions if item.get("decision") == "pending"),
        "Review decisions pending_count mismatch.",
    )


def validate_revenue_product_map(
    audit: Audit,
    revenue_product_map: dict[str, Any],
    revenue_product_review: dict[str, Any],
    revenue_manual_overrides: dict[str, Any],
    full: dict[str, Any],
) -> None:
    """Validate revenue-source and important-product mapping coverage."""
    records = revenue_product_map.get("company_records", [])
    full_profiles = full.get("company_profiles", [])
    full_company_ids = {profile.get("company_id") for profile in full_profiles}
    record_company_ids = {record.get("company_id") for record in records}
    review_items = revenue_product_review.get("items", [])
    manual_records = revenue_manual_overrides.get("records", [])
    manual_tickers = {record.get("ticker") for record in manual_records}
    manual_source_row_count = sum(
        int(item.get("manual_row_count", 0))
        for item in revenue_manual_overrides.get("source_files", [])
    )
    superseded_manual_row_count = max(
        0,
        int(revenue_manual_overrides.get("raw_row_count", 0)) - len(manual_records),
    )
    manual_applied_records = [
        record
        for record in records
        if record.get("manual_override_status") == "applied"
    ]

    source_count = sum(len(record.get("top_revenue_sources", [])) for record in records)
    fallback_count = revenue_product_map.get("companies_with_heuristic_fallback", 0)

    audit.metric("revenue_manual_override_raw_row_count", revenue_manual_overrides.get("raw_row_count"))
    audit.metric("revenue_manual_override_count", len(manual_records))
    audit.metric("revenue_manual_override_source_row_count", manual_source_row_count)
    audit.metric("revenue_manual_override_superseded_row_count", superseded_manual_row_count)
    audit.metric("revenue_manual_override_decision_counts", revenue_manual_overrides.get("decision_counts", {}))
    audit.metric("revenue_manual_override_conflict_count", revenue_manual_overrides.get("conflict_count"))
    audit.metric("revenue_product_map_company_count", len(records))
    audit.metric("revenue_product_map_source_count", source_count)
    audit.metric("revenue_product_map_status_counts", revenue_product_map.get("status_counts", {}))
    audit.metric("revenue_product_map_numeric_company_count", revenue_product_map.get("companies_with_numeric_revenue_sources"))
    audit.metric("revenue_product_map_percentage_company_count", revenue_product_map.get("companies_with_percentage_revenue_sources"))
    audit.metric("revenue_product_map_heuristic_fallback_count", fallback_count)
    audit.metric("revenue_product_map_review_count", len(review_items))

    audit.require(
        revenue_product_map.get("company_count") == len(records),
        "Revenue/product map company_count mismatch.",
    )
    audit.require(
        len(records) == len(full_profiles),
        "Revenue/product map should cover every full-layer company.",
    )
    audit.require(
        record_company_ids == full_company_ids,
        "Revenue/product map company ids differ from full layer.",
    )
    audit.require(
        revenue_product_map.get("source_count") == source_count,
        "Revenue/product map source_count mismatch.",
    )
    audit.require(
        all(record.get("top_revenue_sources") for record in records),
        "Every revenue/product map company should have at least one revenue-source record.",
    )
    audit.require(
        all(
            source.get("important_product_records")
            for record in records
            for source in record.get("top_revenue_sources", [])
        ),
        "Every revenue source should include important product records.",
    )
    audit.require(
        revenue_product_review.get("review_count") == len(review_items),
        "Revenue/product review queue count mismatch.",
    )
    audit.require(
        revenue_manual_overrides.get("raw_row_count") == manual_source_row_count,
        "Revenue manual override raw row count should match the source workbook row count.",
    )
    audit.require(
        len(manual_records) == revenue_manual_overrides.get("override_count"),
        "Revenue manual override record count should match override_count.",
    )
    audit.require(
        len(manual_tickers) == len(manual_records),
        "Revenue manual override records contain duplicate active tickers.",
    )
    audit.require(
        revenue_manual_overrides.get("conflict_count") == 0,
        "Revenue manual overrides contain ticker conflicts.",
    )
    audit.require(
        manual_tickers <= {record.get("ticker") for record in records},
        f"Revenue manual overrides contain tickers missing from revenue map: {sorted(manual_tickers - {record.get('ticker') for record in records})[:10]}.",
    )
    audit.require(
        len(manual_applied_records) == len(manual_records),
        "Not every revenue manual override was applied to the revenue/product map.",
    )
    audit.require(
        revenue_product_map.get("companies_with_manual_overrides") == len(manual_records),
        "Revenue/product map manual override count mismatch.",
    )
    audit.warn_if(
        fallback_count > 0,
        f"Revenue/product map has {fallback_count} low-confidence fallback company records.",
    )


def validate_quality_assessment(
    audit: Audit,
    quality: dict[str, Any],
    quality_review: dict[str, Any],
    llm_packets: dict[str, Any],
    revenue_product_map: dict[str, Any],
    app_payload: dict[str, Any],
) -> None:
    """Validate revenue/product quality assessment coverage and app integration."""
    assessments = quality.get("assessments", [])
    revenue_records = revenue_product_map.get("company_records", [])
    review_items = quality_review.get("items", [])
    packets = llm_packets.get("packets", [])

    assessment_tickers = {record.get("ticker") for record in assessments}
    revenue_tickers = {record.get("ticker") for record in revenue_records}
    review_priorities = quality.get("quality_review_priority_counts", {})
    llm_priorities = quality.get("llm_reasoning_priority_counts", {})
    average_score = quality.get("quality_score_average")

    audit.metric("revenue_product_quality_company_count", len(assessments))
    audit.metric("revenue_product_quality_score_average", average_score)
    audit.metric("revenue_product_quality_subsector_fit_counts", quality.get("subsector_fit_counts", {}))
    audit.metric("revenue_product_quality_review_priority_counts", review_priorities)
    audit.metric("revenue_product_quality_required_review_count", quality.get("required_review_count"))
    audit.metric("revenue_product_quality_enhancement_review_count", quality.get("enhancement_review_count"))
    audit.metric("llm_revenue_reasoning_packet_count", len(packets))

    audit.require(quality.get("status") == "generated", "Revenue/product quality assessment status should be generated.")
    audit.require(
        quality.get("company_count") == len(assessments),
        "Revenue/product quality company_count mismatch.",
    )
    audit.require(
        len(assessments) == len(revenue_records),
        "Revenue/product quality assessment should cover every revenue/product company.",
    )
    audit.require(
        assessment_tickers == revenue_tickers,
        "Revenue/product quality assessment ticker set differs from revenue/product map.",
    )
    audit.require(
        all(isinstance(item.get("quality_score"), int) and 0 <= item.get("quality_score") <= 100 for item in assessments),
        "Revenue/product quality scores must be integers from 0 to 100.",
    )
    audit.require(
        quality_review.get("review_count") == len(review_items),
        "Revenue/product quality review queue count mismatch.",
    )
    audit.require(
        len(review_items)
        == sum(
            1
            for item in assessments
            if item.get("quality_review_priority") in {"critical", "high", "medium"}
        ),
        "Revenue/product quality review queue should contain all critical/high/medium items.",
    )
    audit.require(
        llm_packets.get("packet_count") == len(packets),
        "LLM revenue reasoning packet count mismatch.",
    )
    audit.require(
        len(packets)
        == sum(1 for item in assessments if item.get("llm_reasoning_priority") in {"high", "medium"}),
        "LLM packet set should contain all high/medium reasoning-priority items.",
    )
    audit.require(
        quality.get("required_review_count")
        == sum(1 for item in assessments if item.get("quality_review_priority") in {"critical", "high"}),
        "Revenue/product quality required_review_count mismatch.",
    )
    audit.require(
        quality.get("enhancement_review_count")
        == sum(1 for item in assessments if item.get("quality_review_priority") == "medium"),
        "Revenue/product quality enhancement_review_count mismatch.",
    )
    audit.require(
        review_priorities
        == count_values(assessments, "quality_review_priority"),
        "Revenue/product quality review-priority counts mismatch.",
    )
    audit.require(
        llm_priorities
        == count_values(assessments, "llm_reasoning_priority"),
        "Revenue/product LLM-priority counts mismatch.",
    )

    app_quality = app_payload.get("quality_assessment", {})
    audit.require(app_quality.get("assessment_id") == quality.get("assessment_id"), "App payload quality assessment id mismatch.")
    audit.require(
        app_quality.get("summary", {}).get("company_count") == quality.get("company_count"),
        "App payload quality company count mismatch.",
    )
    audit.require(
        app_quality.get("summary", {}).get("llm_packet_count") == len(packets),
        "App payload LLM packet count mismatch.",
    )


def validate_nlp_discovery(
    audit: Audit,
    nlp: dict[str, Any],
    revenue_context: dict[str, Any],
    evidence_index: dict[str, Any],
    candidates_payload: dict[str, Any],
    review_payload: dict[str, Any],
    decisions_payload: dict[str, Any],
    app_payload: dict[str, Any],
    full: dict[str, Any],
    available_source_ids: set[str],
) -> None:
    """Validate the NLP comparable-discovery layer."""
    product_index = nlp.get("product_index", [])
    evidence_documents = nlp.get("evidence_documents", [])
    candidates = nlp.get("candidate_records", [])
    review_queue = nlp.get("review_queue", [])
    summary = nlp.get("summary", {})
    nlp_revenue_context = nlp.get("revenue_context", {})

    audit.metric("nlp_product_count", len(product_index))
    audit.metric("nlp_evidence_document_count", len(evidence_documents))
    audit.metric("nlp_candidate_count", len(candidates))
    audit.metric("nlp_review_count", len(review_queue))
    audit.metric("nlp_review_status_counts", summary.get("review_status_counts", {}))
    audit.metric("nlp_peer_tier_counts", summary.get("peer_tier_counts_by_candidate_record", {}))
    audit.metric("revenue_context_extracted_company_count", revenue_context.get("companies_with_extracted_revenue_sources"))
    audit.metric("revenue_context_pending_company_count", revenue_context.get("companies_needing_revenue_extraction"))

    full_product_ids = {product.get("product_id") for product in full.get("products", [])}
    product_index_ids = {product.get("product_id") for product in product_index}
    audit.require(product_index_ids == full_product_ids, "NLP product index does not match full products.")
    audit.require(summary.get("product_count") == len(product_index), "NLP summary product_count mismatch.")
    audit.require(summary.get("evidence_document_count") == len(evidence_documents), "NLP summary evidence count mismatch.")
    audit.require(summary.get("candidate_count") == len(candidates), "NLP summary candidate count mismatch.")
    audit.require(summary.get("review_queue_count") == len(review_queue), "NLP summary review count mismatch.")
    audit.require(
        revenue_context == nlp_revenue_context,
        "Revenue context split file differs from NLP discovery payload.",
    )
    audit.require(
        revenue_context.get("company_count") == len(full.get("company_profiles", [])),
        "Revenue context company_count mismatch.",
    )
    audit.require(
        revenue_context.get("companies_with_extracted_revenue_sources", 0) > 0,
        "Revenue context has no extracted revenue sources.",
    )
    audit.require(
        evidence_index.get("evidence_documents") == evidence_documents,
        "NLP evidence index split file differs from discovery payload.",
    )
    audit.require(
        evidence_index.get("product_index") == product_index,
        "NLP product index split file differs from discovery payload.",
    )
    audit.require(
        candidates_payload.get("candidate_records") == candidates,
        "NLP candidates split file differs from discovery payload.",
    )
    audit.require(candidates_payload.get("candidate_count") == len(candidates), "NLP candidate split count mismatch.")
    audit.require(review_payload.get("items") == review_queue, "NLP review split file differs from discovery payload.")
    audit.require(review_payload.get("review_count") == len(review_queue), "NLP review split count mismatch.")

    product_by_id = {product["product_id"]: product for product in product_index}
    bad_candidates: list[str] = []
    for candidate in candidates:
        candidate_id = candidate.get("candidate_id", "")
        if candidate.get("anchor_product_id") not in product_by_id:
            bad_candidates.append(f"{candidate_id}: missing anchor product")
        if candidate.get("peer_product_id") not in product_by_id:
            bad_candidates.append(f"{candidate_id}: missing peer product")
        if candidate.get("anchor_company_id") == candidate.get("peer_company_id"):
            bad_candidates.append(f"{candidate_id}: self comparison")
        anchor_product = product_by_id.get(candidate.get("anchor_product_id"), {})
        if anchor_product.get("comparison_scope") != "primary_subsector":
            bad_candidates.append(f"{candidate_id}: anchor is not primary subsector")
        score = candidate.get("hybrid_score")
        if not isinstance(score, (int, float)) or score < 0 or score > 1:
            bad_candidates.append(f"{candidate_id}: score outside 0-1")
        if candidate.get("peer_tier") not in PEER_TIER_CODES:
            bad_candidates.append(f"{candidate_id}: invalid peer_tier")
        if candidate.get("peer_tier_source") not in {"human_judgment", "model_inferred"}:
            bad_candidates.append(f"{candidate_id}: invalid peer_tier_source")
    audit.require(not bad_candidates, f"NLP candidate integrity errors: {bad_candidates[:10]}.")
    audit.require(
        summary.get("peer_tier_counts_by_candidate_record") == count_peer_tiers(candidates),
        "NLP peer tier summary count mismatch.",
    )

    source_refs = collect_source_ids(nlp)
    unknown_source_refs = sorted(
        source_id
        for source_id in source_refs - available_source_ids
        if not source_id.startswith("manual_revenue_override")
    )
    audit.require(
        not unknown_source_refs,
        f"NLP discovery references unknown source ids: {unknown_source_refs[:10]}.",
    )

    nlp_anchor_failures = validate_evidence_anchors(
        (
            ("nlp_evidence_document", evidence_documents),
            ("nlp_candidate", candidates),
        )
    )
    audit.require(not nlp_anchor_failures, f"NLP evidence anchors failed validation: {nlp_anchor_failures[:10]}.")

    review_ids = {item.get("review_id") for item in review_queue}
    decision_items = decisions_payload.get("items", [])
    decision_ids = {item.get("review_id") for item in decision_items}
    audit.metric("nlp_review_decision_count", len(decision_items))
    audit.require(decisions_payload.get("review_count") == len(decision_items), "NLP review decisions count mismatch.")
    audit.require(decision_ids == review_ids, "NLP review decisions do not cover exactly the NLP review queue.")
    audit.require(
        decisions_payload.get("pending_count") == sum(1 for item in decision_items if item.get("decision") == "pending"),
        "NLP review decisions pending_count mismatch.",
    )

    app_nlp = app_payload.get("nlp_comparable_discovery", {})
    audit.require(app_nlp.get("summary") == summary, "App payload NLP discovery summary mismatch.")


def validate_human_judgment_layer(
    audit: Audit,
    human_registry: dict[str, Any],
    human_validated_map: dict[str, Any],
    nlp: dict[str, Any],
) -> None:
    """Validate that analyst judgments are merged into the NLP layer."""
    records = human_registry.get("records", [])
    pair_records = human_validated_map.get("pair_records", [])
    candidates = nlp.get("candidate_records", [])
    summary_coverage = nlp.get("summary", {}).get("human_judgment_coverage", {})

    registry_keys = {record.get("canonical_pair_key") for record in records}
    map_keys = {record.get("canonical_pair_key") for record in pair_records}
    candidate_pair_keys = {
        canonical_ticker_pair_key(candidate.get("anchor_ticker", ""), candidate.get("peer_ticker", ""))
        for candidate in candidates
    }
    judged_candidate_pair_keys = {
        canonical_ticker_pair_key(candidate.get("anchor_ticker", ""), candidate.get("peer_ticker", ""))
        for candidate in candidates
        if candidate.get("human_judgment_status") == "judged"
    }

    audit.metric("human_judgment_raw_row_count", human_registry.get("raw_row_count"))
    audit.metric("human_judgment_pair_count", len(records))
    audit.metric("human_judgment_conflict_count", human_registry.get("conflict_count"))
    audit.metric("human_judgment_decision_counts", human_registry.get("decision_counts", {}))
    audit.metric("human_judgment_peer_tier_counts", human_registry.get("peer_tier_counts", {}))
    audit.metric("human_validated_product_peer_eligible_pair_count", human_validated_map.get("product_peer_eligible_pair_count"))
    audit.metric("human_validated_peer_tier_counts", human_validated_map.get("peer_tier_counts", {}))

    audit.require(human_registry.get("raw_row_count") == 175, "Human judgment registry should contain 175 raw source rows.")
    audit.require(len(records) == 148, "Human judgment registry should contain 148 unique pair judgments.")
    audit.require(human_registry.get("pair_count") == len(records), "Human judgment registry pair_count mismatch.")
    audit.require(human_registry.get("conflict_count") == 0, "Human judgment registry contains conflicting pair decisions.")
    audit.require(len(registry_keys) == len(records), "Human judgment registry has duplicate pair keys.")
    audit.require(map_keys == registry_keys, "Human validated comparable map does not match registry pair keys.")
    audit.require(
        all(record.get("peer_tier") in PEER_TIER_CODES for record in records),
        "Human judgment registry has invalid peer_tier values.",
    )
    audit.require(
        all(record.get("peer_tier") in PEER_TIER_CODES for record in pair_records),
        "Human validated comparable map has invalid peer_tier values.",
    )
    audit.require(
        human_registry.get("peer_tier_counts") == count_peer_tiers(records),
        "Human judgment registry peer tier counts mismatch.",
    )
    audit.require(
        human_validated_map.get("peer_tier_counts") == count_peer_tiers(pair_records),
        "Human validated comparable map peer tier counts mismatch.",
    )
    audit.require(
        human_validated_map.get("pair_count") == len(pair_records),
        "Human validated comparable map pair_count mismatch.",
    )
    audit.require(
        registry_keys <= candidate_pair_keys,
        f"Human judgment pairs missing from NLP candidates: {sorted(registry_keys - candidate_pair_keys)[:10]}.",
    )
    audit.require(
        registry_keys <= judged_candidate_pair_keys,
        f"Human judgment pairs were not joined onto NLP candidates: {sorted(registry_keys - judged_candidate_pair_keys)[:10]}.",
    )
    audit.require(
        summary_coverage.get("registry_pair_count") == len(records),
        "NLP summary human registry pair count mismatch.",
    )
    audit.require(
        summary_coverage.get("judged_pair_count") == len(records),
        "NLP summary judged pair count mismatch.",
    )
    audit.require(
        not summary_coverage.get("missing_registry_pairs_in_candidates"),
        "NLP summary reports missing human registry pairs.",
    )
    audit.require(
        summary_coverage.get("human_peer_tier_counts_by_candidate_record") == count_peer_tiers(
            [candidate for candidate in candidates if candidate.get("human_judgment_status") == "judged"]
        ),
        "NLP summary human peer tier count mismatch.",
    )

    eligible_from_registry = sum(1 for record in records if record.get("product_peer_eligible") is True)
    audit.require(
        human_validated_map.get("product_peer_eligible_pair_count") == eligible_from_registry,
        "Human validated map eligible pair count mismatch.",
    )


def validate_evidence_anchors(
    records_by_type: tuple[tuple[str, list[dict[str, Any]]], ...],
) -> list[str]:
    """Validate evidence anchors against local filing text with a small read cache."""
    text_cache: dict[str, str] = {}
    missing_anchor_matches: list[str] = []
    for record_type, records in records_by_type:
        for record in records:
            evidences = record.get("evidence", [])
            if not evidences and record.get("matched_anchor") and record.get("local_text_path"):
                evidences = [record]
            for evidence in evidences:
                local_text_path = evidence.get("local_text_path")
                matched_anchor = evidence.get("matched_anchor")
                if not local_text_path or not matched_anchor:
                    missing_anchor_matches.append(f"{record_type}: missing evidence path or anchor")
                    continue
                path = project_path(local_text_path)
                if not path.exists():
                    missing_anchor_matches.append(f"{record_type}: missing evidence file {local_text_path}")
                    continue
                if local_text_path not in text_cache:
                    text_cache[local_text_path] = path.read_text(encoding="utf-8", errors="ignore")
                if not anchor_in_text(matched_anchor, text_cache[local_text_path]):
                    missing_anchor_matches.append(f"{record_type}: anchor not found in {local_text_path}")
    return missing_anchor_matches


def canonical_ticker_pair_key(left: str, right: str) -> str:
    """Build a directionless ticker-pair key."""
    return "-".join(sorted([normalize_ticker(left), normalize_ticker(right)]))


def normalize_ticker(value: str) -> str:
    """Normalize a ticker-like string."""
    return re.sub(r"[^A-Za-z0-9.]+", "", str(value or "")).upper()


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def run_audit() -> Audit:
    audit = Audit()

    required_paths = [
        TAXONOMY_PATH,
        MASTER_COMPANY_UNIVERSE_PATH,
        SEMICONDUCTOR_SEED_PATH,
        SEC_INVENTORY_PATH,
        PIPELINE_PATH,
        PROCESSED_PIPELINE_PATH,
        APP_PAYLOAD_PATH,
        PIPELINE_REVIEW_PATH,
        PILOT_PATH,
        PILOT_PROFILES_PATH,
        PILOT_SEGMENTS_PATH,
        PILOT_PRODUCTS_PATH,
        PILOT_COMPARISONS_PATH,
        PILOT_REVIEW_PATH,
        FULL_PATH,
        FULL_PROFILES_PATH,
        FULL_SEGMENTS_PATH,
        FULL_PRODUCTS_PATH,
        FULL_COMPARISONS_PATH,
        FULL_REVIEW_PATH,
        FULL_REVIEW_DECISIONS_JSON_PATH,
        NLP_DISCOVERY_PATH,
        REVENUE_CONTEXT_PATH,
        REVENUE_PRODUCT_MAP_JSON_PATH,
        REVENUE_PRODUCT_MAP_CSV_PATH,
        REVENUE_PRODUCT_REVIEW_PATH,
        REVENUE_MANUAL_OVERRIDES_JSON_PATH,
        REVENUE_MANUAL_OVERRIDES_CSV_PATH,
        REVENUE_PRODUCT_QUALITY_JSON_PATH,
        REVENUE_PRODUCT_QUALITY_CSV_PATH,
        REVENUE_PRODUCT_QUALITY_REVIEW_PATH,
        LLM_REVENUE_REASONING_PACKETS_PATH,
        NLP_EVIDENCE_INDEX_PATH,
        NLP_CANDIDATES_PATH,
        NLP_REVIEW_PATH,
        NLP_REVIEW_DECISIONS_JSON_PATH,
        HUMAN_JUDGMENT_REGISTRY_JSON_PATH,
        HUMAN_JUDGMENT_REGISTRY_CSV_PATH,
        HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH,
        HUMAN_VALIDATED_COMPARABLE_MAP_CSV_PATH,
    ]
    missing_paths = [rel(path) for path in required_paths if not path.exists()]
    audit.require(not missing_paths, f"Missing required files: {missing_paths}.")
    if missing_paths:
        return audit

    taxonomy = load_json(TAXONOMY_PATH)
    master = load_json(MASTER_COMPANY_UNIVERSE_PATH)
    seed = load_json(SEMICONDUCTOR_SEED_PATH)
    sec_inventory = load_json(SEC_INVENTORY_PATH)
    pipeline = load_json(PIPELINE_PATH)
    processed_pipeline = load_json(PROCESSED_PIPELINE_PATH)
    app_payload = load_json(APP_PAYLOAD_PATH)
    pipeline_review = load_json(PIPELINE_REVIEW_PATH)
    pilot = load_json(PILOT_PATH)
    split_profiles = load_json(PILOT_PROFILES_PATH)
    split_segments = load_json(PILOT_SEGMENTS_PATH)
    split_products = load_json(PILOT_PRODUCTS_PATH)
    split_comparisons = load_json(PILOT_COMPARISONS_PATH)
    split_review = load_json(PILOT_REVIEW_PATH)
    full = load_json(FULL_PATH)
    full_profiles = load_json(FULL_PROFILES_PATH)
    full_segments = load_json(FULL_SEGMENTS_PATH)
    full_products = load_json(FULL_PRODUCTS_PATH)
    full_comparisons = load_json(FULL_COMPARISONS_PATH)
    full_review = load_json(FULL_REVIEW_PATH)
    full_review_decisions = load_json(FULL_REVIEW_DECISIONS_JSON_PATH)
    nlp = load_json(NLP_DISCOVERY_PATH)
    revenue_context = load_json(REVENUE_CONTEXT_PATH)
    revenue_product_map = load_json(REVENUE_PRODUCT_MAP_JSON_PATH)
    revenue_product_review = load_json(REVENUE_PRODUCT_REVIEW_PATH)
    revenue_manual_overrides = load_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH)
    revenue_product_quality = load_json(REVENUE_PRODUCT_QUALITY_JSON_PATH)
    revenue_product_quality_review = load_json(REVENUE_PRODUCT_QUALITY_REVIEW_PATH)
    llm_revenue_reasoning_packets = load_json(LLM_REVENUE_REASONING_PACKETS_PATH)
    nlp_evidence_index = load_json(NLP_EVIDENCE_INDEX_PATH)
    nlp_candidates = load_json(NLP_CANDIDATES_PATH)
    nlp_review = load_json(NLP_REVIEW_PATH)
    nlp_review_decisions = load_json(NLP_REVIEW_DECISIONS_JSON_PATH)
    human_registry = load_json(HUMAN_JUDGMENT_REGISTRY_JSON_PATH)
    human_validated_map = load_json(HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH)

    taxonomy_nodes = validate_taxonomy(audit, taxonomy)
    validate_company_universe(audit, master, taxonomy_nodes)
    sec_source_ids = validate_sec_inventory(audit, sec_inventory)
    pipeline_source_ids = validate_pipeline(audit, pipeline, processed_pipeline, app_payload, pipeline_review, seed)
    validate_pilot(
        audit,
        pilot,
        split_profiles,
        split_segments,
        split_products,
        split_comparisons,
        split_review,
        app_payload,
        pipeline_source_ids | sec_source_ids,
    )
    validate_full_source_backed_layer(
        audit,
        full,
        full_profiles,
        full_segments,
        full_products,
        full_comparisons,
        full_review,
        app_payload,
        pipeline_source_ids | sec_source_ids,
    )
    validate_review_decisions(audit, full_review_decisions, full_review)
    validate_revenue_product_map(audit, revenue_product_map, revenue_product_review, revenue_manual_overrides, full)
    validate_quality_assessment(
        audit,
        revenue_product_quality,
        revenue_product_quality_review,
        llm_revenue_reasoning_packets,
        revenue_product_map,
        app_payload,
    )
    validate_nlp_discovery(
        audit,
        nlp,
        revenue_context,
        nlp_evidence_index,
        nlp_candidates,
        nlp_review,
        nlp_review_decisions,
        app_payload,
        full,
        pipeline_source_ids | sec_source_ids,
    )
    validate_human_judgment_layer(audit, human_registry, human_validated_map, nlp)

    return audit


def print_audit(audit: Audit) -> None:
    print("Semiconductor pipeline audit")
    print("Status:", "PASS" if not audit.failures else "FAIL")
    print("Metrics:")
    for key in sorted(audit.metrics):
        print(f"  {key}: {audit.metrics[key]}")
    if audit.warnings:
        print("Warnings:")
        for warning in audit.warnings:
            print(f"  - {warning}")
    if audit.failures:
        print("Failures:")
        for failure in audit.failures:
            print(f"  - {failure}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    audit = run_audit()
    print_audit(audit)
    if audit.failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
