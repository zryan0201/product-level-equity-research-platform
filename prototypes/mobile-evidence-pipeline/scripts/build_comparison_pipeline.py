"""Build comparison records and a ranked peer-comparison pipeline."""

from __future__ import annotations

import argparse
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import CIENA_MASTER_PATH, COMPARISONS_PATH, PEER_RECORDS_PATH, PIPELINE_PATH
from scripts.keyword_matching import keyword_matches
from scripts.public_company_filters import is_current_public_company
from scripts.research_integrity import index_records
from scripts.schemas import COMPARISON_SCHEMA, validate_records
from scripts.utils_io import load_json, write_json

TECH_TERM_RULES = {
    "coherent optics": ["coherent", "coherent optics", "coherent optical", "coherent wavelengths"],
    "optical transport": ["optical transport", "optical networking", "transport", "packet-optical"],
    "pluggable optics": ["pluggable", "pluggables", "transceiver"],
    "interconnects": ["interconnect", "datacenter interconnect", "data center interconnect", "dci"],
    "routing": ["router", "routers", "routing", "ip routing", "coherent-routing", "coherent routing"],
    "switching": ["switch", "switching"],
    "network automation": [
        "automation",
        "orchestration",
        "lifecycle management",
        "network control",
        "assurance",
        "planning",
        "control plane",
    ],
    "photonics": ["photonic", "photonics", "optical engine"],
    "optical components": ["optical components", "component"],
    "services": ["services", "implementation", "support", "enablement", "consulting"],
}

CONTEXT_TERM_RULES = {
    "cloud and ai infrastructure": ["cloud", "ai", "webscaler", "hyperscaler"],
    "datacenter interconnect": ["datacenter interconnect", "data center interconnect", "dci"],
    "metro": ["metro"],
    "long haul": ["long haul"],
    "submarine": ["submarine"],
    "wide area networking": ["wide area", "wan"],
    "service provider networks": ["service provider", "csp"],
    "multi-vendor operations": ["multi-vendor", "multi domain", "multi-domain", "multi-layer"],
    "edge": ["edge"],
}

USE_CASE_TERM_RULES = {
    "capacity expansion": ["capacity", "scale", "bandwidth"],
    "datacenter interconnect": ["datacenter interconnect", "data center interconnect", "dci"],
    "wan scaling": ["wide area", "wan", "routing"],
    "service automation": ["automation", "service activation", "lifecycle management", "orchestration"],
    "network transformation": ["transform", "transformation", "modernize", "optimize", "optimization", "evolve"],
    "ai-driven networking": ["ai", "ai-driven"],
    "optical transport": ["transport"],
}

TOP_MATCHES_PER_ANCHOR_PRODUCT = 3
MATCH_THRESHOLD = 0.30


def build_comparison_pipeline() -> dict[str, Any]:
    """Build comparison records, peer rankings, and the review pipeline payload."""
    anchor = load_json(CIENA_MASTER_PATH)
    peer_records = [
        record
        for record in load_json(PEER_RECORDS_PATH)
        if is_current_public_company(record.get("peer_company", {}))
    ]
    if not peer_records:
        raise ValueError("No currently listed public peer companies are available for comparison.")

    anchor_segments_by_id = index_records(anchor["segments"], "segment_id")
    index_records(anchor["products"], "product_id")
    index_records([record["peer_company"] for record in peer_records], "company_id")
    index_records([product for record in peer_records for product in record["products"]], "product_id")
    anchor_company_total_revenue = sum_reported_segment_revenue(anchor["segments"])

    candidate_matches = []
    pair_signals = {}
    evaluated_pairs = 0
    for anchor_product in anchor["products"]:
        anchor_segment = anchor_segments_by_id[anchor_product["segment_id"]]
        for peer_record in peer_records:
            peer_company = peer_record["peer_company"]
            for peer_product in peer_record["products"]:
                evaluated_pairs += 1
                comparison = build_comparison_record(
                    anchor,
                    anchor_product,
                    anchor_segment,
                    anchor_company_total_revenue,
                    peer_company,
                    peer_product,
                    pair_signals=pair_signals,
                )
                if comparison is not None:
                    candidate_matches.append(comparison)

    comparisons = select_best_matches(candidate_matches)
    validate_records(comparisons, COMPARISON_SCHEMA, collection_name="comparisons")

    ranked_companies = rank_peer_companies(comparisons, peer_records)
    pipeline = build_pipeline_payload(
        anchor=anchor,
        peer_records=peer_records,
        comparisons=comparisons,
        ranked_companies=ranked_companies,
        anchor_company_total_revenue=anchor_company_total_revenue,
    )
    pipeline["match_audit"] = {
        "evaluated_pairs": evaluated_pairs,
        "threshold_qualified_pairs": len(candidate_matches),
        "retained_pairs": len(comparisons),
        "minimum_score": MATCH_THRESHOLD,
        "max_matches_per_anchor_product": TOP_MATCHES_PER_ANCHOR_PRODUCT,
        "score_kind": "rule_based_similarity_not_probability",
        "pairs": {item["comparison_id"]: pair_signals[item["comparison_id"]] for item in comparisons},
    }

    write_json(COMPARISONS_PATH, comparisons)
    write_json(PIPELINE_PATH, pipeline)
    return pipeline


def sum_reported_segment_revenue(segments: list[dict[str, Any]]) -> int | float | None:
    """Avoid presenting a partial or missing segment sum as company revenue."""
    amounts = [segment["revenue"] for segment in segments]
    return sum(amounts) if amounts and all(amount is not None for amount in amounts) else None


def build_comparison_record(
    anchor: dict[str, Any],
    anchor_product: dict[str, Any],
    anchor_segment: dict[str, Any],
    anchor_company_total_revenue: int | float | None,
    peer_company: dict[str, Any],
    peer_product: dict[str, Any],
    *,
    pair_signals: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build one comparison record when a pair meets the candidate threshold."""
    anchor_features = extract_product_features(anchor_product)
    peer_features = extract_product_features(peer_product)

    tech_overlap = sorted(anchor_features["tech"] & peer_features["tech"])
    context_overlap = sorted(anchor_features["context"] & peer_features["context"])
    use_case_overlap = sorted(anchor_features["use_cases"] & peer_features["use_cases"])
    lane_compatibility = lane_similarity(anchor_features["lane"], peer_features["lane"])
    family_match = int(
        anchor_features["family_group"] != "general"
        and anchor_features["family_group"] == peer_features["family_group"]
    )

    score = compute_confidence_score(
        tech_overlap=tech_overlap,
        context_overlap=context_overlap,
        use_case_overlap=use_case_overlap,
        anchor_features=anchor_features,
        peer_features=peer_features,
        lane_compatibility=lane_compatibility,
        family_match=family_match,
    )

    if not tech_overlap or score < MATCH_THRESHOLD:
        return None
    score = round(score, 2)

    anchor_product_importance = infer_anchor_product_importance(anchor_product, anchor_segment)
    peer_product_importance = infer_peer_product_importance(peer_product, peer_company)
    product_importance_score = round((anchor_product_importance + peer_product_importance) / 2)
    segment_importance_score = infer_segment_importance(anchor_segment["revenue_percent"])
    overall_relevance_score = compute_overall_relevance(
        confidence_score=score,
        product_importance_score=product_importance_score,
        segment_importance_score=segment_importance_score,
    )

    comparison = {
        "comparison_id": f"cmp_{anchor_product['product_id']}_vs_{peer_product['product_id']}",
        "anchor_company_id": anchor["company_id"],
        "anchor_product_id": anchor_product["product_id"],
        "peer_company_id": peer_company["company_id"],
        "peer_product_id": peer_product["product_id"],
        "status": determine_comparison_status(score),
        "match_type": determine_match_type(
            confidence_score=score,
            tech_overlap=tech_overlap,
            anchor_features=anchor_features,
            peer_features=peer_features,
        ),
        "confidence_label": label_confidence(score),
        "confidence_score": score,
        "anchor_company_total_revenue": anchor_company_total_revenue,
        "anchor_segment_revenue": anchor_segment["revenue"],
        "anchor_segment_revenue_percent": anchor_segment["revenue_percent"],
        "anchor_product_revenue_known": False,
        "anchor_product_revenue_value": None,
        "anchor_product_revenue_proxy_level": infer_anchor_proxy_level(
            anchor_product,
            anchor_segment,
        ),
        "anchor_product_revenue_proxy_basis": build_anchor_proxy_basis(
            anchor_product,
            anchor_segment,
        ),
        "peer_company_total_revenue": peer_company.get("company_total_revenue"),
        "peer_segment_revenue": None,
        "peer_segment_revenue_percent": None,
        "peer_product_revenue_known": False,
        "peer_product_revenue_value": None,
        "peer_product_revenue_proxy_level": infer_peer_proxy_level(peer_product, peer_company),
        "peer_product_revenue_proxy_basis": build_peer_proxy_basis(peer_product, peer_company),
        "product_importance_score": product_importance_score,
        "segment_importance_score": segment_importance_score,
        "overall_relevance_score": overall_relevance_score,
        "rationale": build_rationale(
            anchor_product=anchor_product,
            peer_product=peer_product,
            tech_overlap=tech_overlap,
            context_overlap=context_overlap,
            use_case_overlap=use_case_overlap,
            lane_compatibility=lane_compatibility,
        ),
        "evidence": build_evidence(anchor_product, peer_product),
        "analyst_note": build_analyst_note(
            anchor_product=anchor_product,
            peer_product=peer_product,
            peer_company=peer_company,
            confidence_score=score,
            lane_compatibility=lane_compatibility,
        ),
    }
    if pair_signals is not None:
        pair_signals[comparison["comparison_id"]] = {
            "anchor_lane": anchor_features["lane"],
            "peer_lane": peer_features["lane"],
            "technology_overlap": tech_overlap,
            "deployment_overlap": context_overlap,
            "use_case_overlap": use_case_overlap,
            "lane_compatibility": lane_compatibility,
            "family_match": bool(family_match),
        }
    return comparison


def select_best_matches(candidate_matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the strongest matches per anchor product and avoid duplicate pairings."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for comparison in candidate_matches:
        grouped[comparison["anchor_product_id"]].append(comparison)

    selected: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for anchor_product_id, group in grouped.items():
        del anchor_product_id  # quiet unused variable in this iteration-only block
        ranked_group = sorted(
            group,
            key=lambda item: (
                item["confidence_score"],
                item["overall_relevance_score"],
                item["product_importance_score"],
            ),
            reverse=True,
        )
        kept_for_anchor = 0
        for comparison in ranked_group:
            pair_key = (
                comparison["anchor_product_id"],
                comparison["peer_product_id"],
            )
            if pair_key in seen_pairs:
                continue
            selected.append(comparison)
            seen_pairs.add(pair_key)
            kept_for_anchor += 1
            if kept_for_anchor >= TOP_MATCHES_PER_ANCHOR_PRODUCT:
                break

    return sorted(
        selected,
        key=lambda item: (
            item["overall_relevance_score"],
            item["confidence_score"],
            item["product_importance_score"],
        ),
        reverse=True,
    )


def rank_peer_companies(
    comparisons: list[dict[str, Any]],
    peer_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rank peer companies from the generated comparison records."""
    peer_lookup = {
        record["peer_company"]["company_id"]: record["peer_company"]
        for record in peer_records
    }
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for comparison in comparisons:
        grouped[comparison["peer_company_id"]].append(comparison)

    total_anchor_products_with_matches = max(
        len({comparison["anchor_product_id"] for comparison in comparisons}),
        1,
    )

    rankings = []
    for peer_company_id, group in grouped.items():
        peer_company = peer_lookup[peer_company_id]
        matched_anchor_product_count = len(
            {comparison["anchor_product_id"] for comparison in group}
        )
        avg_confidence = round(
            sum(item["confidence_score"] for item in group) / len(group),
            2,
        )
        avg_product_importance = round(
            sum(item["product_importance_score"] for item in group) / len(group),
            1,
        )
        avg_segment_importance = round(
            sum(item["segment_importance_score"] for item in group) / len(group),
            1,
        )
        avg_relevance = round(
            sum(item["overall_relevance_score"] for item in group) / len(group),
            2,
        )
        coverage_score = round(
            matched_anchor_product_count / total_anchor_products_with_matches,
            2,
        )
        peer_rank_score = round(0.75 * avg_relevance + 0.25 * coverage_score, 2)
        rankings.append(
            {
                "peer_company_id": peer_company_id,
                "peer_company_name": peer_company["name"],
                "matched_product_count": len(group),
                "matched_anchor_product_count": matched_anchor_product_count,
                "average_confidence_score": avg_confidence,
                "product_importance_score": avg_product_importance,
                "segment_importance_score": avg_segment_importance,
                "overall_comparable_relevance": avg_relevance,
                "coverage_score": coverage_score,
                "peer_rank_score": peer_rank_score,
                "revenue_weighting_note": build_revenue_weighting_note(peer_company),
                "ranking_note": build_ranking_note(peer_company, group),
            }
        )

    return sorted(
        rankings,
        key=lambda item: (
            item["peer_rank_score"],
            item["overall_comparable_relevance"],
            item["average_confidence_score"],
            item["matched_product_count"],
        ),
        reverse=True,
    )


def build_pipeline_payload(
    *,
    anchor: dict[str, Any],
    peer_records: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
    ranked_companies: list[dict[str, Any]],
    anchor_company_total_revenue: int | float | None,
) -> dict[str, Any]:
    """Build the high-level pipeline payload for downstream review."""
    return {
        "anchor_company": anchor["name"],
        "goal": (
            "Generated, reviewable comparison pipeline that maps source-backed Ciena products "
            "to source-backed peer products using rule-based similarity scoring."
        ),
        "status": "generated_for_review",
        "revenue_model": {
            "direct_revenue_facts": "Company total is a sum only when every modeled segment has reported revenue.",
            "product_revenue_known": "True only when explicit product-level revenue is publicly disclosed.",
            "product_revenue_proxy_fields": (
                "Proxy level and basis explain why a product matters when exact product revenue is not disclosed."
            ),
        },
        "anchor_company_total_revenue": anchor_company_total_revenue,
        "what_is_complete": [
            "Anchor company extraction",
            "Peer company catalog extraction",
            "Rule-based product matching",
            "Confidence-labeled comparison records",
            "Revenue-aware comparison fields",
            "Ranked peer-company summary",
        ],
        "what_still_requires_human_review": [
            "Whether tentative functional matches should be promoted or removed",
            "Whether additional peer software and services products should be added for better coverage",
            "Whether any peer revenue proxies can be replaced with explicit disclosed figures",
        ],
        "ranking_method": {
            "confidence_score": "Heuristic similarity using technology, deployment, use case, lane, and family. Requires shared technology.",
            "product_importance_score": "Heuristic based on anchor segment centrality and product importance notes on both sides.",
            "segment_importance_score": "Anchor-segment significance derived from disclosed segment revenue percentage.",
            "overall_relevance_score": "Confidence score plus importance weighting for each product comparison.",
            "coverage_score": "Share of anchor products with at least one retained match that are covered by a peer company.",
            "peer_rank_score": "Company-level ranking blend of overall comparable relevance and product-match coverage.",
        },
        "anchor_segments": anchor["segments"],
        "anchor_products": anchor["products"],
        "comparison_records": comparisons,
        "ranked_comparable_companies": ranked_companies,
        "peer_records_summary": peer_records,
    }


def extract_product_features(product: dict[str, Any]) -> dict[str, Any]:
    """Extract normalized feature sets from a product record."""
    tech = classify_terms(
        [product["product_family"], product["description"], *product["technology_tags"]],
        TECH_TERM_RULES,
    )
    context = classify_terms(
        [product["description"], *product["deployment_context"]],
        CONTEXT_TERM_RULES,
    )
    use_cases = classify_terms(
        [product["description"], *product["customer_use_cases"]],
        USE_CASE_TERM_RULES,
    )
    lane = determine_lane(product, tech)
    family_group = determine_family_group(product, tech, lane)

    return {
        "tech": tech,
        "context": context,
        "use_cases": use_cases,
        "lane": lane,
        "family_group": family_group,
    }


def classify_terms(values: list[str], mapping: dict[str, list[str]]) -> set[str]:
    """Map free-text terms into canonical feature labels."""
    normalized_values = "\n".join(" ".join(str(value).split()) for value in values)
    labels = set()
    for label, keywords in mapping.items():
        if any(keyword_matches(value, keyword) for value in normalized_values.splitlines() for keyword in keywords):
            labels.add(label)
    return labels


def determine_lane(product: dict[str, Any], tech: set[str]) -> str:
    """Assign a broad product lane for matching logic."""
    identity = " ".join((product["product_name"], product["product_family"]))
    lanes = {
        "automation": ("automation", "orchestration", "assurance", "navigator", "control plane"),
        "components": ("components", "component", "photonics components", "lasers"),
        "routing": ("router", "routers", "routing", "switching"),
        "optical": ("coherent", "optical", "photonics", "transceiver", "interconnect"),
        "services": ("services", "consulting", "maintenance"),
    }
    for lane, markers in lanes.items():
        if any(keyword_matches(identity, marker) for marker in markers):
            return lane
    if "network automation" in tech:
        return "automation"
    if "optical components" in tech:
        return "components"
    if tech & {"routing", "switching"}:
        return "routing"
    if tech & {"coherent optics", "optical transport", "interconnects"}:
        return "optical"
    if "services" in tech:
        return "services"
    return "general"


def determine_family_group(product: dict[str, Any], tech: set[str], lane: str) -> str:
    """Collapse product families into stable matching groups."""
    family = product["product_family"].lower()
    if lane == "optical":
        if keyword_matches(family, "coherent") or "coherent optics" in tech:
            return "coherent optics"
        return "optical transport"
    return lane


def compute_confidence_score(
    *,
    tech_overlap: list[str],
    context_overlap: list[str],
    use_case_overlap: list[str],
    anchor_features: dict[str, Any],
    peer_features: dict[str, Any],
    lane_compatibility: float,
    family_match: int,
) -> float:
    """Blend overlap signals into a confidence score."""
    tech_similarity = set_similarity(anchor_features["tech"], peer_features["tech"])
    context_similarity = set_similarity(anchor_features["context"], peer_features["context"])
    use_case_similarity = set_similarity(anchor_features["use_cases"], peer_features["use_cases"])

    score = (
        0.42 * tech_similarity
        + 0.22 * context_similarity
        + 0.18 * use_case_similarity
        + 0.10 * lane_compatibility
        + 0.08 * family_match
    )

    if "coherent optics" in tech_overlap:
        score += 0.10
    if "routing" in tech_overlap:
        score += 0.08
    if len(tech_overlap) >= 2:
        score += 0.05
    if "datacenter interconnect" in context_overlap:
        score += 0.04
    if "capacity expansion" in use_case_overlap:
        score += 0.03
    if (
        anchor_features["lane"] == "optical"
        and peer_features["lane"] == "components"
        and ("photonics" in tech_overlap or "cloud and ai infrastructure" in context_overlap)
    ):
        score += 0.05

    return round(max(0.0, min(score, 0.95)), 4)


def set_similarity(left: set[str], right: set[str]) -> float:
    """Return Jaccard similarity for two sets."""
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def lane_similarity(anchor_lane: str, peer_lane: str) -> float:
    """Return a hand-tuned compatibility score for product lanes."""
    if anchor_lane == peer_lane:
        return 0.0 if anchor_lane == "general" else 1.0

    compatibility = {
        ("optical", "components"): 0.65,
        ("components", "optical"): 0.65,
        ("routing", "automation"): 0.35,
        ("automation", "routing"): 0.35,
        ("optical", "routing"): 0.25,
        ("routing", "optical"): 0.25,
        ("services", "automation"): 0.20,
        ("automation", "services"): 0.20,
    }
    return compatibility.get((anchor_lane, peer_lane), 0.0)


def infer_anchor_product_importance(
    product: dict[str, Any],
    segment: dict[str, Any],
) -> int:
    """Infer anchor product importance from segment centrality and note language."""
    score = 3
    revenue_percent = segment["revenue_percent"]
    note_blob = f"{product['importance_note']} {product['description']}".lower()

    if revenue_percent is not None and revenue_percent >= 50:
        score += 1
    if any(keyword in note_blob for keyword in ["flagship", "key", "highlighted", "strong uptake"]):
        score += 1

    return min(score, 5)


def infer_peer_product_importance(
    product: dict[str, Any],
    peer_company: dict[str, Any],
) -> int:
    """Infer peer product importance from notes and company status."""
    score = 3
    note_blob = f"{product['importance_note']} {product['description']}".lower()
    if any(keyword in note_blob for keyword in ["flagship", "strong direct", "representative", "important", "core"]):
        score += 1
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        score = max(score, 4)
    return min(score, 5)


def infer_segment_importance(revenue_percent: int | float | None) -> int:
    """Map anchor segment revenue share into a 1-5 importance score."""
    value = revenue_percent or 0
    if value >= 50:
        return 5
    if value >= 10:
        return 4
    if value >= 5:
        return 3
    if value > 0:
        return 2
    return 1


def compute_overall_relevance(
    *,
    confidence_score: float,
    product_importance_score: int,
    segment_importance_score: int,
) -> float:
    """Blend confidence and importance into a review priority score."""
    relevance = (
        0.72 * confidence_score
        + 0.18 * (product_importance_score / 5)
        + 0.10 * (segment_importance_score / 5)
    )
    return round(min(relevance, 0.99), 2)


def determine_match_type(
    *,
    confidence_score: float,
    tech_overlap: list[str],
    anchor_features: dict[str, Any],
    peer_features: dict[str, Any],
) -> str:
    """Classify match strength."""
    if (
        confidence_score >= 0.75
        and anchor_features["family_group"] == peer_features["family_group"]
        and len(tech_overlap) >= 2
    ):
        return "explicit"
    if confidence_score >= 0.48:
        return "functional"
    return "tentative"


def determine_comparison_status(confidence_score: float) -> str:
    """Route weaker comparisons into a stricter analyst-review bucket."""
    if round(confidence_score, 2) >= 0.55:
        return "candidate_for_review"
    return "needs_review"


def label_confidence(confidence_score: float) -> str:
    """Convert score to a confidence band."""
    if confidence_score >= 0.75:
        return "high"
    if confidence_score >= 0.55:
        return "medium"
    return "low"


def infer_anchor_proxy_level(product: dict[str, Any], segment: dict[str, Any]) -> str:
    """Choose the anchor revenue proxy level."""
    note_blob = product["importance_note"].lower()
    revenue_percent = segment["revenue_percent"]
    if revenue_percent is None:
        return "segment_membership"
    if revenue_percent >= 50 and any(keyword in note_blob for keyword in ["flagship", "key", "strong uptake", "contributor"]):
        return "segment_plus_product_significance"
    if revenue_percent >= 50:
        return "segment_centrality"
    if revenue_percent >= 10:
        return "segment_membership"
    return "smaller_segment_membership"


def build_anchor_proxy_basis(product: dict[str, Any], segment: dict[str, Any]) -> str:
    """Explain the anchor-side revenue proxy."""
    percentage = segment["revenue_percent"]
    if percentage is None:
        return (
            f"{product['product_name']} belongs to {segment['segment_name']}. "
            "The segment's share of company revenue is unavailable in this extraction. "
            f"Importance note: {product['importance_note']}"
        )
    return (
        f"{product['product_name']} belongs to {segment['segment_name']}, which represents "
        f"{percentage}% of anchor revenue; importance note: {product['importance_note']}"
    )


def infer_peer_proxy_level(product: dict[str, Any], peer_company: dict[str, Any]) -> str:
    """Choose the peer revenue proxy level."""
    lane = determine_lane(product, classify_terms([product["description"], *product["technology_tags"]], TECH_TERM_RULES))
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        return "legacy_product_visibility"
    if lane == "components":
        return "component_layer_proxy"
    if "flagship" in product["importance_note"].lower() or "strong direct" in product["importance_note"].lower():
        return "core_product_family"
    return "product_family_visibility_proxy"


def build_peer_proxy_basis(product: dict[str, Any], peer_company: dict[str, Any]) -> str:
    """Explain the peer-side revenue proxy."""
    status_note = ""
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        status_note = " The peer is treated as a legacy company after acquisition, so visibility is historical."
    return (
        f"{product['product_name']} is used as a representative {product['product_family']} offering at "
        f"{peer_company['name']}; importance note: {product['importance_note']}.{status_note}".strip()
    )


def build_rationale(
    *,
    anchor_product: dict[str, Any],
    peer_product: dict[str, Any],
    tech_overlap: list[str],
    context_overlap: list[str],
    use_case_overlap: list[str],
    lane_compatibility: float,
) -> list[str]:
    """Generate a short rationale list for the comparison."""
    rationale = []

    if tech_overlap:
        rationale.append(
            "Both products align on "
            + ", ".join(tech_overlap[:3])
            + " as core technology themes."
        )
    if context_overlap:
        rationale.append(
            "Both are relevant in "
            + ", ".join(context_overlap[:3])
            + " deployment contexts."
        )
    if use_case_overlap:
        rationale.append(
            "Both address "
            + ", ".join(use_case_overlap[:3])
            + " use cases."
        )
    if not rationale and lane_compatibility > 0:
        rationale.append(
            f"Both sit in compatible {anchor_product['product_family']} and {peer_product['product_family']} solution lanes."
        )

    return rationale[:3]


def build_evidence(anchor_product: dict[str, Any], peer_product: dict[str, Any]) -> list[dict[str, str]]:
    """Create a compact evidence trail for the comparison."""
    if not anchor_product["sources"] or not peer_product["sources"]:
        raise ValueError("Both products must have sources before building a comparison.")
    return [
        {
            "source_id": anchor_product["sources"][0],
            "claim_kind": "product_description_summary",
            "claim": f"{anchor_product['product_name']}: {anchor_product['description']}",
        },
        {
            "source_id": peer_product["sources"][0],
            "claim_kind": "product_description_summary",
            "claim": f"{peer_product['product_name']}: {peer_product['description']}",
        },
    ]


def build_analyst_note(
    *,
    anchor_product: dict[str, Any],
    peer_product: dict[str, Any],
    peer_company: dict[str, Any],
    confidence_score: float,
    lane_compatibility: float,
) -> str:
    """Produce a short analyst-facing note for the match."""
    note_parts = [
        f"{anchor_product['product_name']} vs {peer_product['product_name']} is a {label_confidence(confidence_score)}-confidence candidate."
    ]
    if lane_compatibility < 1:
        note_parts.append("This is a cross-lane comparison rather than a one-to-one product equivalence.")
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        note_parts.append("Peer context is historical because the company is now part of Nokia.")
    note_parts.append("Product-level revenue remains proxy-based.")
    return " ".join(note_parts)


def build_revenue_weighting_note(peer_company: dict[str, Any]) -> str:
    """Explain peer revenue weighting for ranking output."""
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        return "Peer revenue context is historical and proxy-based because the company is now part of Nokia."
    return "Peer revenue weighting is proxy-based because product-level revenue is not explicitly disclosed."


def build_ranking_note(peer_company: dict[str, Any], group: list[dict[str, Any]]) -> str:
    """Create a short note for the ranked peer summary."""
    top_match = max(group, key=lambda item: item["overall_relevance_score"])
    if peer_company.get("company_status") == "legacy_acquired_by_nokia":
        return (
            f"Ranks on the strength of {top_match['peer_product_id']}, but should be interpreted as a legacy peer."
        )
    return (
        f"Ranks on the strength of {top_match['peer_product_id']} and {len(group)} matched product comparison(s)."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    pipeline = build_comparison_pipeline()
    print("Wrote comparison outputs:")
    print("-", COMPARISONS_PATH)
    print("-", PIPELINE_PATH)
    print("Comparison count:", len(pipeline["comparison_records"]))
    print("Ranked peer count:", len(pipeline["ranked_comparable_companies"]))


if __name__ == "__main__":
    main()
