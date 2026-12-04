"""Shared peer-tier taxonomy for Semiconductor comparable-company outputs."""

from __future__ import annotations

from typing import Any

PEER_TIER_SCHEMA = {
    "core_peer": {
        "rank": 1,
        "label": "Core Peer",
        "description": "Strong product/function peer suitable for the normal comparable set.",
    },
    "partial_peer": {
        "rank": 2,
        "label": "Partial Peer",
        "description": "Meaningful product overlap, but narrower, broader, or different enough to label as partial.",
    },
    "adjacent_ecosystem": {
        "rank": 3,
        "label": "Adjacent Ecosystem",
        "description": "Supply-chain, workflow, customer, or technology adjacency rather than a direct product peer.",
    },
    "broad_reference": {
        "rank": 4,
        "label": "Broad Reference",
        "description": "Useful market context but not a normal product comparable.",
    },
    "reject": {
        "rank": 5,
        "label": "Reject",
        "description": "Not comparable or not usable as an independent peer.",
    },
}

PEER_TIER_CODES = set(PEER_TIER_SCHEMA)

MANUAL_DECISION_TO_TIER = {
    "keep": "core_peer",
    "keep_but_partial": "partial_peer",
    "reject_or_adjacent_only": "adjacent_ecosystem",
    "reject_or_broad_only": "broad_reference",
    "reject": "reject",
    "special_case_not_independent_peer": "reject",
}

INCLUDE_AS_TO_TIER = {
    "product_peer": "core_peer",
    "partial_product_peer": "partial_peer",
    "adjacent_ecosystem_reference": "adjacent_ecosystem",
    "broad_market_only": "broad_reference",
    "not_comparable": "reject",
    "corporate_relationship_special_case": "reject",
    "needs_reconciliation": "reject",
}

RELATIONSHIP_STRENGTH_TO_TIER = {
    "strong": "core_peer",
    "partial": "partial_peer",
    "adjacent": "adjacent_ecosystem",
    "broad": "broad_reference",
    "none": "reject",
    "special_case": "reject",
    "unknown": "reject",
}


def peer_tier_metadata(peer_tier: str) -> dict[str, Any]:
    """Return normalized peer-tier metadata."""
    code = peer_tier if peer_tier in PEER_TIER_SCHEMA else "reject"
    meta = PEER_TIER_SCHEMA[code]
    return {
        "peer_tier": code,
        "peer_tier_rank": meta["rank"],
        "peer_tier_label": meta["label"],
        "peer_tier_description": meta["description"],
    }


def human_peer_tier(record: dict[str, Any]) -> str:
    """Map analyst judgment fields into the productized peer-tier taxonomy."""
    manual_decision = clean_code(record.get("manual_decision", ""))
    include_as = clean_code(record.get("include_as", ""))
    relationship_strength = clean_code(record.get("relationship_strength", ""))
    return (
        MANUAL_DECISION_TO_TIER.get(manual_decision)
        or INCLUDE_AS_TO_TIER.get(include_as)
        or RELATIONSHIP_STRENGTH_TO_TIER.get(relationship_strength)
        or "reject"
    )


def inferred_candidate_peer_tier(candidate: dict[str, Any]) -> str:
    """Infer a provisional tier for unjudged NLP/source-backed candidates."""
    if candidate.get("anchor_product_lane") != candidate.get("peer_product_lane"):
        return "adjacent_ecosystem"

    review_status = candidate.get("review_status", "")
    taxonomy_distance = candidate.get("taxonomy_distance", "")
    score = numeric(candidate.get("hybrid_score"))

    if review_status in {"existing_rule_supported_by_nlp", "auto_keep_candidate"}:
        if taxonomy_distance == "same_subsector" and score >= 0.58:
            return "core_peer"
        return "partial_peer"
    if review_status == "existing_rule_supported_by_source_backed_lane":
        if taxonomy_distance == "same_subsector":
            return "partial_peer"
        return "adjacent_ecosystem"
    if review_status == "new_high_confidence_review":
        return "partial_peer"
    return "broad_reference"


def count_peer_tiers(records: list[dict[str, Any]]) -> dict[str, int]:
    """Count peer_tier values in a stable display order."""
    counts = {code: 0 for code in PEER_TIER_SCHEMA}
    for record in records:
        tier = record.get("peer_tier", "reject")
        counts[tier if tier in counts else "reject"] += 1
    return {code: counts[code] for code in PEER_TIER_SCHEMA if counts[code]}


def clean_code(value: Any) -> str:
    """Normalize enum-like text."""
    return str(value or "").strip().lower()


def numeric(value: Any) -> float:
    """Parse numeric values defensively."""
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0
