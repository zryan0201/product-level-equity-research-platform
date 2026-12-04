"""Discover Electronic Components comparable candidates with hybrid NLP retrieval."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_semiconductor_nlp_retrieval as nlp_base
from build_electronic_components_source_backed_full import (
    FULL_OUTPUT_PATH,
    GENERIC_BUSINESS_TERMS,
    LANE_EVIDENCE_TERMS,
)
from build_electronic_components_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    ELECTRONIC_COMPONENTS_DIR,
    REVIEW_DIR,
)
from icb_technology_taxonomy import BASE_DIR

OUTPUTS_DIR = ELECTRONIC_COMPONENTS_DIR / "outputs"
NLP_DISCOVERY_PATH = OUTPUTS_DIR / "nlp_comparable_discovery.json"
NLP_EVIDENCE_INDEX_PATH = OUTPUTS_DIR / "nlp_product_evidence_index.json"
NLP_CANDIDATES_PATH = OUTPUTS_DIR / "nlp_comparable_candidates.json"
REVENUE_CONTEXT_PATH = OUTPUTS_DIR / "revenue_source_context.json"
REVENUE_PRODUCT_MAP_PATH = OUTPUTS_DIR / "revenue_product_map.json"
NLP_REVIEW_QUEUE_PATH = REVIEW_DIR / "nlp_comparable_review_queue.json"
NLP_REVIEW_DECISIONS_CSV_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.csv"
NLP_REVIEW_DECISIONS_JSON_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.json"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = REVIEW_DIR / "human_judgment_registry.json"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = OUTPUTS_DIR / "human_validated_comparable_map.json"

DEFAULT_TOP_K = 8

RELATED_LANES = {
    "connectors_interconnect_and_cabling": {
        "frequency_rf_and_timing_components",
        "optical_photonic_display_components",
        "sensors_controls_and_hmi_components",
    },
    "optical_photonic_display_components": {
        "connectors_interconnect_and_cabling",
        "frequency_rf_and_timing_components",
        "sensors_controls_and_hmi_components",
        "advanced_materials_and_specialty_components",
    },
    "electronics_manufacturing_services_and_pcbs": {
        "connectors_interconnect_and_cabling",
        "power_conversion_energy_electronics",
        "sensors_controls_and_hmi_components",
        "electronic_components_general",
    },
    "power_conversion_energy_electronics": {
        "electronics_manufacturing_services_and_pcbs",
        "sensors_controls_and_hmi_components",
        "advanced_materials_and_specialty_components",
        "electronic_components_general",
    },
    "sensors_controls_and_hmi_components": {
        "connectors_interconnect_and_cabling",
        "frequency_rf_and_timing_components",
        "optical_photonic_display_components",
        "power_conversion_energy_electronics",
    },
    "frequency_rf_and_timing_components": {
        "connectors_interconnect_and_cabling",
        "optical_photonic_display_components",
        "sensors_controls_and_hmi_components",
    },
    "advanced_materials_and_specialty_components": {
        "optical_photonic_display_components",
        "power_conversion_energy_electronics",
        "electronic_components_general",
    },
    "electronic_components_general": {
        "connectors_interconnect_and_cabling",
        "electronics_manufacturing_services_and_pcbs",
        "power_conversion_energy_electronics",
        "advanced_materials_and_specialty_components",
    },
}


def build_nlp_comparable_discovery(top_k: int = DEFAULT_TOP_K) -> dict[str, Any]:
    """Build Electronic Components NLP evidence index and comparable candidates."""
    configure_base_module()
    payload = nlp_base.build_nlp_comparable_discovery(top_k=top_k)
    payload = relabel_payload(payload)
    write_outputs(payload)
    return payload


def configure_base_module() -> None:
    """Point the shared NLP engine at Electronic Components files and lane rules."""
    nlp_base.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    nlp_base.GENERIC_BUSINESS_TERMS = GENERIC_BUSINESS_TERMS
    nlp_base.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    nlp_base.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    nlp_base.REVIEW_DIR = REVIEW_DIR
    nlp_base.SEMICONDUCTOR_DIR = ELECTRONIC_COMPONENTS_DIR
    nlp_base.OUTPUTS_DIR = OUTPUTS_DIR
    nlp_base.NLP_DISCOVERY_PATH = NLP_DISCOVERY_PATH
    nlp_base.NLP_EVIDENCE_INDEX_PATH = NLP_EVIDENCE_INDEX_PATH
    nlp_base.NLP_CANDIDATES_PATH = NLP_CANDIDATES_PATH
    nlp_base.REVENUE_CONTEXT_PATH = REVENUE_CONTEXT_PATH
    nlp_base.REVENUE_PRODUCT_MAP_PATH = REVENUE_PRODUCT_MAP_PATH
    nlp_base.NLP_REVIEW_QUEUE_PATH = NLP_REVIEW_QUEUE_PATH
    nlp_base.NLP_REVIEW_DECISIONS_CSV_PATH = NLP_REVIEW_DECISIONS_CSV_PATH
    nlp_base.NLP_REVIEW_DECISIONS_JSON_PATH = NLP_REVIEW_DECISIONS_JSON_PATH
    nlp_base.PILOT_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_extraction_pilot.json"
    nlp_base.HUMAN_JUDGMENT_REGISTRY_JSON_PATH = HUMAN_JUDGMENT_REGISTRY_JSON_PATH
    nlp_base.HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH
    nlp_base.RELATED_LANES = RELATED_LANES
    nlp_base.best_revenue_source_for_product = best_revenue_source_for_product
    nlp_base.human_peer_tier = electronic_components_human_peer_tier


def relabel_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize Electronic Components naming after using the shared NLP engine."""
    payload["discovery_id"] = "electronic_components_nlp_hybrid_comparable_discovery"
    payload["methodology"]["retrieval_model"] = (
        "Hybrid local NLP retrieval for Electronic Components: word TF-IDF, char ngram TF-IDF, "
        "LSA semantic projection, tag/use-case overlap, and lane compatibility."
    )
    payload["methodology"]["human_qa_policy"] = (
        "High-confidence clean candidates can be auto-kept; new, cross-taxonomy, "
        "generic-evidence, lane-mismatch, or low-score candidates remain reviewable."
    )
    payload["methodology"]["human_judgment_policy"] = (
        "If an Electronic Components human_judgment_registry.json is added later, "
        "pair-level analyst decisions can be joined with the same peer-tier schema."
    )

    revenue_context = payload.get("revenue_context", {})
    revenue_context["context_id"] = "electronic_components_revenue_source_context"
    revenue_context["source_policy"] = (
        "Use revenue_product_map.json when available; it combines official filing table extraction, "
        "source-backed text extraction, and analyst manual overrides."
    )

    for product in payload.get("product_index", []):
        product["risk_flags"] = relabel_risk_flags(product.get("risk_flags", []))
    for candidate in payload.get("candidate_records", []):
        candidate["risk_flags"] = relabel_risk_flags(candidate.get("risk_flags", []))
        candidate["comparison_basis"] = relabel_text(candidate.get("comparison_basis", ""))
        candidate["rationale"] = [relabel_text(item) for item in candidate.get("rationale", [])]
    for item in payload.get("review_queue", []):
        item["risk_flags"] = relabel_risk_flags(item.get("risk_flags", []))
        item["reason"] = relabel_text(item.get("reason", ""))
    for item in payload.get("summary", {}).get("top_new_candidates", []):
        item["risk_flags"] = relabel_risk_flags(item.get("risk_flags", []))
    return payload


def best_revenue_source_for_product(product_name: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Choose the most relevant extracted revenue source with deterministic ties."""
    if not sources:
        return {}
    product_tokens = set(nlp_base.normalize_term(product_name).split())
    scored = []
    for source in sources:
        source_terms = [
            source.get("source_name", ""),
            " ".join(source.get("important_products", [])),
            source.get("evidence_snippet", ""),
        ]
        source_tokens = set(nlp_base.normalize_term(" ".join(source_terms)).split())
        overlap = len(product_tokens & source_tokens)
        revenue = source.get("revenue") or 0
        scored.append((overlap, revenue, str(source.get("source_name", "")), source))
    scored = sorted(scored, key=lambda item: (item[0], item[1], item[2]), reverse=True)
    if scored and scored[0][0] > 0:
        return scored[0][3]
    return sources[0]


def electronic_components_human_peer_tier(record: dict[str, Any]) -> str:
    """Resolve EC human review fields to the shared peer-tier taxonomy."""
    for field in ("peer_tier", "include_as", "relationship_strength"):
        value = str(record.get(field, "") or "").strip().lower()
        if value in nlp_base.PEER_TIER_SCHEMA:
            return value
    include_as = str(record.get("include_as", "") or "").strip().lower()
    if include_as in {"product_peer", "core_product_peer"}:
        return "core_peer"
    if include_as in {"partial_product_peer", "partial"}:
        return "partial_peer"
    if include_as in {"adjacent_ecosystem_reference", "adjacent"}:
        return "adjacent_ecosystem"
    if include_as in {"broad_market_only", "broad"}:
        return "broad_reference"
    if include_as in {"not_comparable", "reject"}:
        return "reject"
    decision = str(record.get("manual_decision", "") or "").strip().lower()
    return "reject" if decision == "reject" else "partial_peer"


def relabel_risk_flags(flags: list[str]) -> list[str]:
    """Replace inherited Semiconductor flag names with Electronic Components names."""
    return [
        flag.replace("adjacent_not_semiconductor_subsector", "adjacent_not_electronic_components_subsector")
        for flag in flags
    ]


def relabel_text(value: str) -> str:
    """Replace only inherited pipeline-label text, not product evidence text."""
    return str(value or "").replace(
        "adjacent_not_semiconductor_subsector",
        "adjacent_not_electronic_components_subsector",
    )


def write_outputs(payload: dict[str, Any]) -> None:
    """Rewrite outputs after relabeling and refresh review/app payload files."""
    nlp_base.write_json(NLP_DISCOVERY_PATH, payload)
    nlp_base.write_json(REVENUE_CONTEXT_PATH, payload["revenue_context"])
    nlp_base.write_json(
        NLP_EVIDENCE_INDEX_PATH,
        {
            "evidence_documents": payload["evidence_documents"],
            "product_index": payload["product_index"],
        },
    )
    nlp_base.write_json(
        NLP_CANDIDATES_PATH,
        {
            "candidate_count": len(payload["candidate_records"]),
            "candidate_records": payload["candidate_records"],
        },
    )
    nlp_base.write_json(
        NLP_REVIEW_QUEUE_PATH,
        {
            "review_count": len(payload["review_queue"]),
            "items": payload["review_queue"],
        },
    )
    nlp_base.write_review_decisions(
        payload["candidate_records"],
        payload["review_queue"],
        payload["revenue_context"],
    )
    nlp_base.write_augmented_app_payload(payload)


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K, help="Peer candidates retained per primary anchor product.")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_nlp_comparable_discovery(top_k=args.top_k)
    print("Electronic Components NLP comparable discovery written.")
    print("Product count:", payload["summary"]["product_count"])
    print("Evidence document count:", payload["summary"]["evidence_document_count"])
    print("Candidate count:", payload["summary"]["candidate_count"])
    print("New candidate count:", payload["summary"]["new_candidate_count"])
    print("Review queue count:", payload["summary"]["review_queue_count"])
    print("Output:", str(NLP_DISCOVERY_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
