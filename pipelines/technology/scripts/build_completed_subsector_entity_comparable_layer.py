"""Build cleaned product-entity comparable layers for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from build_completed_subsector_product_comparable_layer import (
    LANE_FALLBACK_CATEGORY,
    PEER_TIER_RANK,
    PRODUCT_CATEGORY_KEYWORDS,
    build_company_pair_index,
    compact_text,
    confidence_label,
    join_list,
    manual_routes_anchor_to_subsector,
    normalize_text,
    write_json,
)
from import_completed_subsector_manual_accuracy_review import (
    load_manual_accuracy_index,
    manual_allows_anchor_in_subsector,
    manual_allows_peer_candidate,
)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)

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
    "anchor_parent_product_name",
    "anchor_entity_name",
    "anchor_cleaned_entity_name",
    "anchor_entity_description",
    "anchor_entity_granularity",
    "anchor_entity_cleaning_class",
    "anchor_entity_cleaning_decision",
    "anchor_entity_source_type",
    "anchor_entity_categories",
    "peer_ticker",
    "peer_company_name",
    "peer_company_id",
    "peer_subsector_code",
    "peer_subsector_label",
    "peer_revenue_source_rank",
    "peer_revenue_source_name",
    "peer_revenue_display",
    "peer_revenue_percent",
    "peer_parent_product_name",
    "peer_entity_name",
    "peer_cleaned_entity_name",
    "peer_entity_description",
    "peer_entity_granularity",
    "peer_entity_cleaning_class",
    "peer_entity_cleaning_decision",
    "peer_entity_source_type",
    "peer_entity_categories",
    "entity_similarity_score",
    "confidence_label",
    "comparison_type",
    "product_relationship_tier",
    "reasoning_decision",
    "reasoning_confidence",
    "reasoning_summary",
    "review_status",
    "review_flag",
    "peer_tier",
    "peer_tier_rank",
    "company_pair_signal_source",
    "company_pair_score",
    "shared_categories",
    "shared_terms",
    "match_reason",
    "anchor_evidence_path",
    "anchor_evidence_snippet",
    "peer_evidence_path",
    "peer_evidence_snippet",
    "peer_source_url",
    "company_pair_review_reason",
]

KEEP_ENTITY_DECISIONS = {"keep", "keep_rename", "keep_as_family"}
STRONG_RELATIONSHIP_TIERS = {"core_entity_peer", "partial_entity_peer"}
REVIEW_RELATIONSHIP_TIERS = {"adjacent_entity_reference", "broad_reference_or_review", "reject_or_manual_review", "no_candidate"}

EXTRA_ENTITY_CATEGORY_KEYWORDS = {
    "ai_accelerator": ["gb200", "gb300", "blackwell", "hopper", "hgx", "dgx", "instinct", "mi300", "mi300x", "mi325x", "wse"],
    "server_cpu": ["epyc", "xeon", "grace", "neoverse"],
    "client_cpu_gpu": ["ryzen", "radeon", "geforce", "rtx", "core ultra"],
    "gpu_compute_software": ["cuda", "rocm", "tensorrt", "triton inference", "gpu compute software"],
    "enterprise_ai_software": ["ai enterprise", "ai studio", "nemo", "picasso sdk"],
    "life_sciences_ai_software": ["bionemo"],
    "client_gpu_software": ["adrenalin", "geforce experience", "nvidia app"],
    "simulation_visualization_software": ["omniverse"],
    "software_platform": ["software platform", "developer software", "infrastructure software"],
    "nic_phy_controller": ["connectx", "bluefield", "fastlinq"],
    "networking_switch": ["spectrum-x", "teralynx", "tomahawk", "jericho", "prestera"],
    "memory_storage": ["hbm", "mram", "stt-mram", "ssd"],
    "optical_photonic": ["tosa", "rosa", "bosa", "to laser", "dfb", "optical transceiver"],
    "personal_computing": ["iphone", "ipad", "mac", "notebook", "desktop", "keyboard", "mouse", "webcam", "headset"],
    "enterprise_server_systems": ["poweredge", "proliant", "supermicro", "ai server", "gpu system", "rackmount"],
    "network_hardware": ["catalyst", "nexus", "aruba", "ethernet switch", "router", "wireless access point", "firewall"],
    "storage_hardware": ["hard disk drive", "hdd", "solid state drive", "ssd", "flash storage", "storage array"],
    "communications_hardware": ["6500", "wavelogic", "packet optical", "satellite terminal", "radio access"],
    "quantum_compute_hardware": ["quantum computer", "qubit", "trapped ion", "quantum annealing"],
}

ENTITY_NAME_CATEGORY_OVERRIDES = {
    "adrenalin": {"client_gpu_software"},
    "adreno": {"gpu", "client_cpu_gpu"},
    "alveo": {"ai_accelerator", "soc_embedded"},
    "ai enterprise": {"enterprise_ai_software"},
    "bionemo": {"life_sciences_ai_software"},
    "blackwell": {"ai_accelerator", "gpu"},
    "bluefield": {"nic_phy_controller", "networking_switch"},
    "connectx": {"nic_phy_controller"},
    "cuda": {"gpu_compute_software"},
    "dgx": {"ai_accelerator"},
    "dragonwing": {"soc_embedded", "nic_phy_controller"},
    "epyc": {"server_cpu"},
    "gb200": {"ai_accelerator", "gpu"},
    "gb300": {"ai_accelerator", "gpu"},
    "geforce": {"gpu", "client_cpu_gpu"},
    "grace": {"server_cpu"},
    "h100": {"ai_accelerator", "gpu"},
    "h200": {"ai_accelerator", "gpu"},
    "hbm": {"memory_storage"},
    "hgx": {"ai_accelerator", "gpu"},
    "hopper": {"ai_accelerator", "gpu"},
    "instinct": {"ai_accelerator", "gpu"},
    "l40s": {"ai_accelerator", "gpu"},
    "mi300": {"ai_accelerator", "gpu"},
    "mi300x": {"ai_accelerator", "gpu"},
    "mi325x": {"ai_accelerator", "gpu"},
    "nvlink": {"nic_phy_controller", "networking_switch"},
    "nvl72": {"ai_accelerator", "gpu"},
    "nvl8": {"ai_accelerator", "gpu"},
    "omniverse": {"simulation_visualization_software"},
    "radeon": {"gpu", "client_cpu_gpu"},
    "rocm": {"gpu_compute_software"},
    "ryzen": {"client_cpu_gpu"},
    "snapdragon": {"soc_embedded", "client_cpu_gpu"},
    "spectrum x": {"networking_switch", "nic_phy_controller"},
    "tensorrt": {"gpu_compute_software"},
    "triton": {"gpu_compute_software"},
    "versal": {"soc_embedded"},
    "vck5000": {"soc_embedded"},
    "virtex": {"soc_embedded"},
    "vu9p": {"soc_embedded"},
    "u45n": {"soc_embedded"},
    "u55c": {"soc_embedded"},
    "ul3422": {"soc_embedded"},
    "ul3524": {"soc_embedded"},
    "xcu35": {"soc_embedded"},
    "xeon": {"server_cpu"},
    "zynq": {"soc_embedded"},
    "6500": {"communications_hardware", "optical_photonic"},
    "alletra": {"storage_hardware"},
    "aruba": {"network_hardware"},
    "catalyst": {"network_hardware"},
    "ipad": {"personal_computing"},
    "iphone": {"personal_computing"},
    "mac": {"personal_computing"},
    "poweredge": {"enterprise_server_systems"},
    "proliant": {"enterprise_server_systems"},
    "powerstore": {"storage_hardware"},
    "wavelogic": {"communications_hardware", "optical_photonic"},
}


def build_entity_comparable_layers(max_matches_per_entity: int = 6) -> dict[str, Any]:
    """Build product-entity comparable layer files."""
    entities_by_subsector, all_entities = load_entity_layers()
    manual_index = load_manual_accuracy_index()
    peer_entities = [
        entity
        for entity in all_entities
        if manual_allows_peer_candidate(entity.get("ticker", ""), manual_index, entity.get("subsector_code", ""))
    ]
    entity_index = enrich_entities(peer_entities)
    pair_index = build_company_pair_index()

    combined_records: list[dict[str, str]] = []
    summaries = []
    for config in SUBSECTORS:
        anchors = enrich_entities(
            [
                entity
                for entity in all_entities
                if manual_routes_anchor_to_subsector(entity, config["code"], manual_index)
            ]
        )
        records, coverage = build_subsector_records(
            config,
            anchors,
            entity_index,
            pair_index,
            max_matches_per_entity=max_matches_per_entity,
        )
        payload = build_payload(config, anchors, records, coverage)
        output_dir = config["dir"] / "outputs"
        write_json(output_dir / "product_entity_comparable_layer.json", payload)
        write_csv(output_dir / "product_entity_comparable_layer.csv", records, CSV_FIELDS)
        write_csv(output_dir / "product_entity_comparable_strong_peer_layer.csv", strong_peer_records(records), CSV_FIELDS)
        write_csv(output_dir / "product_entity_comparable_review_reference_layer.csv", review_reference_records(records), CSV_FIELDS)

        summaries.append({key: value for key, value in payload.items() if key != "records"})
        combined_records.extend(records)

    combined_payload = {
        "layer_id": "technology_hardware_completed_subsectors_product_entity_comparable_layer_v1",
        "status": "generated",
        "subsector_count": len(SUBSECTORS),
        "anchor_company_count": len({entity["ticker"] for entity in all_entities}),
        "anchor_entity_count": len(all_entities),
        "manual_accuracy_peer_excluded_entity_count": len(all_entities) - len(peer_entities),
        "entity_comparable_record_count": len(combined_records),
        "strong_entity_comparable_record_count": len(strong_peer_records(combined_records)),
        "review_reference_entity_comparable_record_count": len(review_reference_records(combined_records)),
        "subsector_summaries": summaries,
        "records": combined_records,
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_layer.json", combined_payload)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_layer.csv", combined_records, CSV_FIELDS)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_strong_peer_layer.csv", strong_peer_records(combined_records), CSV_FIELDS)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_comparable_review_reference_layer.csv", review_reference_records(combined_records), CSV_FIELDS)
    return combined_payload


def load_entity_layers() -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Load cleaned product entity layers for completed subsectors."""
    by_subsector: dict[str, list[dict[str, Any]]] = {}
    all_entities = []
    for config in SUBSECTORS:
        payload = load_json(config["dir"] / "outputs" / "product_entity_layer.json")
        records = [
            normalize_entity_record(record)
            for record in payload.get("records", [])
            if is_comparable_entity(record)
        ]
        by_subsector[config["code"]] = records
        all_entities.extend(records)
    return by_subsector, all_entities


def is_comparable_entity(record: dict[str, Any]) -> bool:
    """Return whether an entity should participate in matching."""
    if record.get("entity_cleaning_decision") not in KEEP_ENTITY_DECISIONS:
        return False
    if record.get("entity_cleaning_class") in {"technology_spec_or_feature", "marketing_or_page_title", "business_line_or_segment", "reject_noise_or_manual_review"}:
        return False
    return bool(record.get("cleaned_entity_name") or record.get("entity_name"))


def normalize_entity_record(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize one entity row into product-like fields used by matching."""
    entity_name = record.get("cleaned_entity_name") or record.get("entity_name", "")
    item = dict(record)
    item["ticker"] = item.get("ticker", "").upper()
    item["product_name"] = entity_name
    item["normalized_product_name"] = normalize_text(entity_name)
    item["product_description"] = item.get("entity_description", "")
    item["granularity_level"] = item.get("entity_granularity", "")
    item["source_type"] = item.get("entity_source_type", "")
    item["product_uid"] = entity_uid(item)
    item["is_external_reference"] = False
    return item


def enrich_entities(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach categories, tokens, and quality to entity records."""
    enriched = []
    for entity in entities:
        item = dict(entity)
        item["_categories"] = sorted(categorize_entity(item))
        item["_tokens"] = entity_tokens(item)
        item["_entity_quality"] = entity_quality(item)
        enriched.append(item)
    return enriched


def build_subsector_records(
    config: dict[str, Any],
    anchors: list[dict[str, Any]],
    entity_index: list[dict[str, Any]],
    pair_index: dict[tuple[str, str], dict[str, Any]],
    *,
    max_matches_per_entity: int,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Build entity comparable rows for one anchor subsector."""
    lookup = build_candidate_lookup(entity_index)
    records = []
    covered = set()
    with_valid_peer = set()
    for anchor in anchors:
        candidates = candidate_entities_for(anchor, lookup, pair_index)
        scored = [
            build_scored_entity_pair(anchor, peer, pair_index)
            for peer in candidates
            if peer["ticker"] != anchor["ticker"]
        ]
        scored = [item for item in scored if item["score"] >= min_entity_score_for(item)]
        scored.sort(key=lambda item: (-item["score"], item["peer"]["ticker"], item["peer"]["product_name"]))
        top = dedupe_scored_pairs(scored)[:max_matches_per_entity]
        covered.add(anchor["product_uid"])
        if top:
            with_valid_peer.add(anchor["product_uid"])
            records.extend(build_output_record(config, anchor, item) for item in top)
        else:
            records.append(build_no_peer_record(config, anchor))

    coverage = {
        "anchor_entity_count": len(anchors),
        "anchor_entities_with_output_rows": len(covered),
        "anchor_entities_with_valid_peer_candidates": len(with_valid_peer),
        "anchor_entity_output_coverage_rate": round(len(covered) / len(anchors), 6) if anchors else 0,
        "anchor_entity_valid_peer_candidate_rate": round(len(with_valid_peer) / len(anchors), 6) if anchors else 0,
    }
    return records, coverage


def build_candidate_lookup(entities: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Build lookup tables for entity candidate retrieval."""
    lookup = {"category": defaultdict(list), "lane": defaultdict(list), "ticker": defaultdict(list), "name": defaultdict(list)}
    sorted_entities = sorted(entities, key=lambda item: (-item.get("_entity_quality", 0), item.get("ticker", ""), item.get("product_name", "")))
    for entity in sorted_entities:
        lookup["ticker"][entity["ticker"]].append(entity)
        lookup["name"][entity["normalized_product_name"]].append(entity)
        if entity.get("product_lane"):
            lookup["lane"][entity["product_lane"]].append(entity)
        for category in entity.get("_categories", []):
            lookup["category"][category].append(entity)
    return lookup


def candidate_entities_for(
    anchor: dict[str, Any],
    lookup: dict[str, dict[str, list[dict[str, Any]]]],
    pair_index: dict[tuple[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return candidate peer entities for an anchor entity."""
    candidates: dict[str, dict[str, Any]] = {}
    add_candidates(candidates, lookup["name"].get(anchor.get("normalized_product_name", ""), []), 500)

    concrete_categories = [category for category in anchor.get("_categories", []) if not category.startswith("lane_")]
    for category in concrete_categories:
        add_candidates(candidates, lookup["category"].get(category, []), 350)

    paired_tickers = {
        ticker_b if ticker_a == anchor["ticker"] else ticker_a
        for ticker_a, ticker_b in pair_index
        if anchor["ticker"] in {ticker_a, ticker_b}
    }
    for ticker in paired_tickers:
        add_candidates(candidates, lookup["ticker"].get(ticker, []), 120)

    if len(candidates) < 30 and anchor.get("product_lane"):
        add_candidates(candidates, lookup["lane"].get(anchor["product_lane"], []), 350)
    return [entity for uid, entity in candidates.items() if uid != anchor["product_uid"]]


def add_candidates(target: dict[str, dict[str, Any]], candidates: list[dict[str, Any]], limit: int) -> None:
    """Add candidates with a per-source cap."""
    for candidate in candidates[:limit]:
        target[candidate["product_uid"]] = candidate


def build_scored_entity_pair(anchor: dict[str, Any], peer: dict[str, Any], pair_index: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    """Score one entity-to-entity candidate."""
    pair_signal = pair_index.get(tuple(sorted((anchor["ticker"], peer["ticker"]))))
    shared_categories = sorted(set(anchor.get("_categories", [])) & set(peer.get("_categories", [])))
    shared_terms = sorted(anchor.get("_tokens", set()) & peer.get("_tokens", set()))
    category_score = category_similarity(anchor, peer)
    token_score = token_similarity(anchor, peer)
    lane_score = lane_similarity(anchor, peer)
    company_score = float(pair_signal.get("score") or 0) if pair_signal else 0.0
    quality_score = min(anchor.get("_entity_quality", 0.5), peer.get("_entity_quality", 0.5))
    exact_bonus = 0.12 if anchor.get("normalized_product_name") == peer.get("normalized_product_name") else 0.0
    class_bonus = 0.04 if anchor.get("entity_cleaning_class") == peer.get("entity_cleaning_class") else 0.0
    score = (
        0.42 * category_score
        + 0.24 * token_score
        + 0.08 * lane_score
        + 0.12 * company_score
        + 0.14 * quality_score
        + exact_bonus
        + class_bonus
    )
    if not shared_categories and token_score < 0.18:
        score *= 0.64
    if anchor.get("entity_cleaning_class") == "real_product_or_sku" and peer.get("entity_cleaning_class") == "real_product_or_sku":
        score += 0.04
    if pair_signal and pair_signal.get("source") == "human_validated_comparable_map" and pair_signal.get("product_peer_eligible"):
        score += 0.06
    score = min(0.98, round(score, 4))
    comparison_type = comparison_type_for(anchor, peer, pair_signal, shared_categories)
    reasoning = reason_entity_pair(anchor, peer, score, shared_categories, comparison_type, pair_signal)
    return {
        "anchor": anchor,
        "peer": peer,
        "pair_signal": pair_signal or {},
        "score": score,
        "shared_categories": shared_categories,
        "shared_terms": shared_terms[:12],
        "comparison_type": comparison_type,
        "reasoning": reasoning,
        "review_status": review_status_for(score, reasoning["product_relationship_tier"], comparison_type),
    }


def min_entity_score_for(item: dict[str, Any]) -> float:
    """Return threshold for entity-pair candidate inclusion."""
    if item["anchor"].get("normalized_product_name") == item["peer"].get("normalized_product_name"):
        return 0.44
    if item["pair_signal"].get("source") == "human_validated_comparable_map":
        return 0.42
    if any(not category.startswith("lane_") for category in item["shared_categories"]):
        return 0.46
    if len(item["shared_terms"]) >= 2:
        return 0.54
    return 0.62


def reason_entity_pair(
    anchor: dict[str, Any],
    peer: dict[str, Any],
    score: float,
    shared_categories: list[str],
    comparison_type: str,
    pair_signal: dict[str, Any] | None,
) -> dict[str, str]:
    """Deterministically classify one entity pair."""
    concrete_categories = [category for category in shared_categories if not category.startswith("lane_")]
    same_lane = anchor.get("product_lane") and anchor.get("product_lane") == peer.get("product_lane")
    specific_pair = {
        anchor.get("entity_cleaning_class"),
        peer.get("entity_cleaning_class"),
    } <= {"real_product_or_sku", "platform_or_software"}
    company_supported = bool(pair_signal and pair_signal.get("source")) or comparison_type == "exact_entity_name_match"
    broad_software_only = is_broad_software_only_match(anchor, peer, concrete_categories, comparison_type)

    if not shared_categories and score < 0.55:
        tier = "reject_or_manual_review"
        decision = "review_or_reject"
        confidence = min(0.60, score)
        reason = "No shared product-function category and similarity score is low."
    elif broad_software_only:
        tier = "broad_reference_or_review"
        decision = "manual_review"
        confidence = min(0.68, score)
        reason = "Software/platform overlap is too broad without a shared specific software function."
    elif concrete_categories and specific_pair and score >= 0.70 and company_supported:
        tier = "core_entity_peer"
        decision = "keep_core"
        confidence = min(0.94, score + 0.08)
        reason = "Specific cleaned product entities share a concrete product-function category with strong company or exact-name support."
    elif concrete_categories and score >= 0.58:
        tier = "partial_entity_peer"
        decision = "keep_partial"
        confidence = min(0.86, score + 0.04)
        reason = "Cleaned product entities share a concrete product-function category, but scope or evidence is not exact enough for core peer."
    elif same_lane and score >= 0.50:
        tier = "adjacent_entity_reference"
        decision = "keep_adjacent_or_review"
        confidence = min(0.74, score + 0.03)
        reason = "Entities are in the same product lane, but relationship is broader or less direct."
    else:
        tier = "broad_reference_or_review"
        decision = "manual_review"
        confidence = min(0.68, score)
        reason = "Entity overlap is broad, retrieval-only, or low-confidence."

    if comparison_type == "entity_category_retrieval_candidate" and decision.startswith("keep"):
        decision = "manual_review_before_keep"
        reason += " Retrieval-only entity match has no company-pair signal."
    return {
        "product_relationship_tier": tier,
        "reasoning_decision": decision,
        "reasoning_confidence": f"{confidence:.2f}",
        "reasoning_summary": reason,
    }


def build_output_record(config: dict[str, Any], anchor: dict[str, Any], item: dict[str, Any]) -> dict[str, str]:
    """Build one flat entity comparable row."""
    peer = item["peer"]
    pair_signal = item["pair_signal"]
    reasoning = item["reasoning"]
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
        "anchor_parent_product_name": anchor.get("parent_product_name", ""),
        "anchor_entity_name": anchor.get("entity_name", ""),
        "anchor_cleaned_entity_name": anchor.get("cleaned_entity_name", ""),
        "anchor_entity_description": anchor.get("entity_description", ""),
        "anchor_entity_granularity": anchor.get("entity_granularity", ""),
        "anchor_entity_cleaning_class": anchor.get("entity_cleaning_class", ""),
        "anchor_entity_cleaning_decision": anchor.get("entity_cleaning_decision", ""),
        "anchor_entity_source_type": anchor.get("entity_source_type", ""),
        "anchor_entity_categories": join_list(anchor.get("_categories", [])),
        "peer_ticker": peer.get("ticker", ""),
        "peer_company_name": peer.get("company_name", ""),
        "peer_company_id": peer.get("company_id", ""),
        "peer_subsector_code": peer.get("subsector_code", ""),
        "peer_subsector_label": peer.get("subsector_label", ""),
        "peer_revenue_source_rank": peer.get("revenue_source_rank", ""),
        "peer_revenue_source_name": peer.get("revenue_source_name", ""),
        "peer_revenue_display": peer.get("mapped_revenue_display", ""),
        "peer_revenue_percent": peer.get("mapped_revenue_percent", ""),
        "peer_parent_product_name": peer.get("parent_product_name", ""),
        "peer_entity_name": peer.get("entity_name", ""),
        "peer_cleaned_entity_name": peer.get("cleaned_entity_name", ""),
        "peer_entity_description": peer.get("entity_description", ""),
        "peer_entity_granularity": peer.get("entity_granularity", ""),
        "peer_entity_cleaning_class": peer.get("entity_cleaning_class", ""),
        "peer_entity_cleaning_decision": peer.get("entity_cleaning_decision", ""),
        "peer_entity_source_type": peer.get("entity_source_type", ""),
        "peer_entity_categories": join_list(peer.get("_categories", [])),
        "entity_similarity_score": f"{item['score']:.4f}",
        "confidence_label": confidence_label(item["score"]),
        "comparison_type": item["comparison_type"],
        "product_relationship_tier": reasoning["product_relationship_tier"],
        "reasoning_decision": reasoning["reasoning_decision"],
        "reasoning_confidence": reasoning["reasoning_confidence"],
        "reasoning_summary": reasoning["reasoning_summary"],
        "review_status": item["review_status"],
        "review_flag": build_review_flag(item),
        "peer_tier": pair_signal.get("peer_tier", "entity_retrieval_candidate"),
        "peer_tier_rank": str(pair_signal.get("peer_tier_rank", PEER_TIER_RANK.get(pair_signal.get("peer_tier", ""), 4))),
        "company_pair_signal_source": pair_signal.get("source", "entity_category_retrieval"),
        "company_pair_score": f"{float(pair_signal.get('score') or 0):.4f}" if pair_signal else "",
        "shared_categories": join_list(item["shared_categories"]),
        "shared_terms": join_list(item["shared_terms"]),
        "match_reason": match_reason(anchor, peer, item),
        "anchor_evidence_path": anchor.get("evidence_path", ""),
        "anchor_evidence_snippet": anchor.get("evidence_snippet", ""),
        "peer_evidence_path": peer.get("evidence_path", ""),
        "peer_evidence_snippet": peer.get("evidence_snippet", ""),
        "peer_source_url": peer.get("source_url", ""),
        "company_pair_review_reason": pair_signal.get("review_reason", ""),
    }


def build_no_peer_record(config: dict[str, Any], anchor: dict[str, Any]) -> dict[str, str]:
    """Build a no-peer row so every entity can remain visible if needed."""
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
            "anchor_parent_product_name": anchor.get("parent_product_name", ""),
            "anchor_entity_name": anchor.get("entity_name", ""),
            "anchor_cleaned_entity_name": anchor.get("cleaned_entity_name", ""),
            "anchor_entity_description": anchor.get("entity_description", ""),
            "anchor_entity_granularity": anchor.get("entity_granularity", ""),
            "anchor_entity_cleaning_class": anchor.get("entity_cleaning_class", ""),
            "anchor_entity_cleaning_decision": anchor.get("entity_cleaning_decision", ""),
            "anchor_entity_source_type": anchor.get("entity_source_type", ""),
            "anchor_entity_categories": join_list(anchor.get("_categories", [])),
            "comparison_type": "no_entity_peer_candidate",
            "product_relationship_tier": "no_candidate",
            "reasoning_decision": "manual_peer_needed",
            "reasoning_confidence": "0.00",
            "reasoning_summary": "No cleaned product-entity peer candidate passed the current similarity threshold.",
            "review_status": "human_review_required",
            "review_flag": "no_entity_peer_candidate",
            "match_reason": "No cleaned product-entity peer candidate passed the current similarity threshold.",
            "anchor_evidence_path": anchor.get("evidence_path", ""),
            "anchor_evidence_snippet": anchor.get("evidence_snippet", ""),
        }
    )
    return row


def build_payload(config: dict[str, Any], anchors: list[dict[str, Any]], records: list[dict[str, str]], coverage: dict[str, Any]) -> dict[str, Any]:
    """Build JSON payload for one subsector."""
    tiers = Counter(row.get("product_relationship_tier", "") for row in records)
    decisions = Counter(row.get("reasoning_decision", "") for row in records)
    return {
        "layer_id": f"{config['code']}_{slugify(config['label'])}_product_entity_comparable_layer_v1",
        "status": "generated",
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "anchor_company_count": len({entity["ticker"] for entity in anchors}),
        **coverage,
        "entity_comparable_record_count": len(records),
        "strong_entity_comparable_record_count": len(strong_peer_records(records)),
        "review_reference_entity_comparable_record_count": len(review_reference_records(records)),
        "product_relationship_tier_counts": dict(sorted(tiers.items())),
        "reasoning_decision_counts": dict(sorted(decisions.items())),
        "records": records,
    }


def categorize_entity(entity: dict[str, Any]) -> set[str]:
    """Assign product-function categories to entity rows."""
    name_categories = categories_from_entity_name(entity.get("product_name", ""))
    entity_class = entity.get("entity_cleaning_class")
    if name_categories and entity_class in {"real_product_or_sku", "platform_or_software"}:
        return name_categories

    if entity_class == "real_product_or_sku":
        parts = [entity.get("product_name", ""), entity.get("entity_name", "")]
    elif entity_class == "platform_or_software":
        parts = [
            entity.get("product_name", ""),
            entity.get("entity_name", ""),
            entity.get("parent_product_name", ""),
            entity.get("matched_terms", ""),
            entity.get("product_lane_label", ""),
        ]
    else:
        parts = [
            entity.get("product_name", ""),
            entity.get("entity_name", ""),
            entity.get("parent_product_name", ""),
            entity.get("matched_terms", ""),
            entity.get("product_lane_label", ""),
        ]
        parts.extend([entity.get("entity_description", ""), entity.get("parent_product_description", "")])
    text = " ".join(parts).lower()
    categories = {
        category
        for category, keywords in merged_category_keywords().items()
        if any(keyword_matches(text, keyword) for keyword in keywords)
    }
    categories.update(name_categories)
    if not categories:
        categories.add(LANE_FALLBACK_CATEGORY.get(entity.get("product_lane", ""), entity.get("product_lane", "") or "uncategorized_entity"))
    return categories


def is_broad_software_only_match(
    anchor: dict[str, Any],
    peer: dict[str, Any],
    concrete_categories: list[str],
    comparison_type: str,
) -> bool:
    """Return whether a software match is too generic to keep as a peer."""
    if comparison_type == "exact_entity_name_match":
        return False
    category_set = set(concrete_categories)
    if category_set != {"software_platform"}:
        return False
    meaningful_terms = meaningful_shared_software_terms(anchor, peer)
    return len(meaningful_terms) < 2


def meaningful_shared_software_terms(anchor: dict[str, Any], peer: dict[str, Any]) -> set[str]:
    """Return shared software terms after removing generic platform words."""
    generic_terms = {
        "ai",
        "application",
        "apps",
        "app",
        "cloud",
        "data",
        "developer",
        "downloads",
        "enterprise",
        "infrastructure",
        "platform",
        "software",
        "suite",
        "tools",
    }
    return {
        term
        for term in set(anchor.get("_tokens", set())) & set(peer.get("_tokens", set()))
        if term not in generic_terms
    }


def categories_from_entity_name(name: str) -> set[str]:
    """Return explicit product-function categories for well-known product names."""
    normalized = normalize_text(name)
    categories: set[str] = set()
    for term, term_categories in ENTITY_NAME_CATEGORY_OVERRIDES.items():
        if re.search(rf"\b{re.escape(term)}\b", normalized):
            categories.update(term_categories)
    return categories


def merged_category_keywords() -> dict[str, list[str]]:
    """Return category keyword map with entity-specific additions."""
    merged = {key: list(values) for key, values in PRODUCT_CATEGORY_KEYWORDS.items()}
    for key, values in EXTRA_ENTITY_CATEGORY_KEYWORDS.items():
        merged.setdefault(key, []).extend(values)
    return merged


def keyword_matches(text: str, keyword: str) -> bool:
    """Return whether a category keyword matches text."""
    if re.fullmatch(r"[a-z0-9]+", keyword):
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
    return keyword in text


def entity_tokens(entity: dict[str, Any]) -> set[str]:
    """Build token set for entity matching."""
    text = " ".join(
        [
            entity.get("product_name", ""),
            entity.get("entity_description", ""),
            entity.get("parent_product_name", ""),
            entity.get("matched_terms", ""),
        ]
    ).lower()
    return {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9+\-]{1,}", text)
        if token not in {"and", "the", "for", "with", "into", "from", "that", "this", "are", "its", "products", "offerings"}
    }


def entity_quality(entity: dict[str, Any]) -> float:
    """Return quality score for cleaned entity specificity."""
    entity_class = entity.get("entity_cleaning_class", "")
    source_type = entity.get("entity_source_type", "")
    granularity = entity.get("entity_granularity", "")
    score = {
        "real_product_or_sku": 0.94,
        "platform_or_software": 0.88,
        "product_family": 0.76,
    }.get(entity_class, 0.50)
    if granularity == "model_or_sku":
        score = max(score, 0.90)
    elif granularity == "named_product_or_platform":
        score = max(score, 0.84)
    if source_type == "official_company_product_page":
        score += 0.04
    elif source_type == "revenue_product_record":
        score += 0.03
    elif source_type == "source_backed_lane_catalog":
        score -= 0.12
    return max(0.35, min(0.98, score))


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
    return min(1.0, len(a & b) / max(3, len(a | b)) * 1.25)


def lane_similarity(anchor: dict[str, Any], peer: dict[str, Any]) -> float:
    """Return lane similarity."""
    if anchor.get("product_lane") and anchor.get("product_lane") == peer.get("product_lane"):
        return 1.0
    if anchor.get("product_lane_label") and anchor.get("product_lane_label") == peer.get("product_lane_label"):
        return 0.75
    return 0.0


def comparison_type_for(anchor: dict[str, Any], peer: dict[str, Any], pair_signal: dict[str, Any] | None, shared_categories: list[str]) -> str:
    """Return comparison type label."""
    if anchor.get("normalized_product_name") == peer.get("normalized_product_name"):
        return "exact_entity_name_match"
    if pair_signal and pair_signal.get("source") == "human_validated_comparable_map" and pair_signal.get("product_peer_eligible"):
        return "human_validated_company_pair_entity_match"
    if pair_signal and pair_signal.get("source") == "nlp_comparable_candidates":
        return "nlp_supported_company_pair_entity_match"
    if pair_signal and pair_signal.get("source") == "source_backed_full_pipeline":
        return "source_backed_company_pair_entity_match"
    if shared_categories:
        return "entity_category_retrieval_candidate"
    return "entity_lane_retrieval_candidate"


def review_status_for(score: float, tier: str, comparison_type: str) -> str:
    """Return review status for entity comparable rows."""
    if tier == "core_entity_peer" and score >= 0.72:
        return "high_confidence_model_supported"
    if tier in {"core_entity_peer", "partial_entity_peer"} and comparison_type != "entity_category_retrieval_candidate":
        return "model_supported"
    if tier in {"core_entity_peer", "partial_entity_peer"} and score >= 0.70:
        return "model_supported"
    return "human_review_recommended"


def build_review_flag(item: dict[str, Any]) -> str:
    """Return review flags for entity comparable rows."""
    flags = []
    if item["review_status"] == "human_review_recommended":
        flags.append("human_review_recommended")
    if item["score"] < 0.55:
        flags.append("low_entity_similarity_score")
    if item["comparison_type"] in {"entity_category_retrieval_candidate", "entity_lane_retrieval_candidate"}:
        flags.append("retrieval_only_no_company_pair_signal")
    if item["peer"].get("subsector_code") and item["peer"].get("subsector_code") != item["anchor"].get("subsector_code"):
        flags.append("cross_subsector_entity_match")
    if not item["shared_categories"]:
        flags.append("no_shared_entity_category")
    if item["anchor"].get("entity_source_type") == "source_backed_lane_catalog" or item["peer"].get("entity_source_type") == "source_backed_lane_catalog":
        flags.append("generated_product_family_match")
    return " | ".join(flags)


def match_reason(anchor: dict[str, Any], peer: dict[str, Any], item: dict[str, Any]) -> str:
    """Build compact match reason."""
    pieces = []
    if item["shared_categories"]:
        pieces.append(f"shared entity categories: {', '.join(item['shared_categories'][:5])}")
    if item["shared_terms"]:
        pieces.append(f"shared terms: {', '.join(item['shared_terms'][:8])}")
    if item["pair_signal"].get("source"):
        pieces.append(f"company pair signal: {item['pair_signal']['source']}")
    if anchor.get("normalized_product_name") == peer.get("normalized_product_name"):
        pieces.append("exact cleaned entity-name match")
    return "; ".join(pieces) or "retrieved by entity lane/category similarity"


def dedupe_scored_pairs(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dedupe top matches by peer ticker and cleaned entity name."""
    output = []
    seen = set()
    for item in scored:
        key = (item["peer"]["ticker"], item["peer"]["normalized_product_name"])
        if key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


def strong_peer_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows suitable for the primary entity peer view."""
    return [
        row
        for row in records
        if row.get("peer_ticker")
        and row.get("product_relationship_tier") in STRONG_RELATIONSHIP_TIERS
        and row.get("reasoning_decision") in {"keep_core", "keep_partial"}
    ]


def review_reference_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows that should stay visible but not be treated as strong peers."""
    return [
        row
        for row in records
        if row.get("product_relationship_tier") in REVIEW_RELATIONSHIP_TIERS
        or row.get("review_status") in {"human_review_recommended", "human_review_required"}
        or "manual_review" in row.get("reasoning_decision", "")
    ]


def entity_uid(entity: dict[str, Any]) -> str:
    """Build stable entity uid."""
    raw = "|".join(
        [
            entity.get("subsector_code", ""),
            entity.get("ticker", ""),
            entity.get("revenue_source_rank", ""),
            entity.get("parent_product_name", ""),
            entity.get("product_name", ""),
            entity.get("source_url", ""),
        ]
    )
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"{entity.get('ticker', 'UNK').lower()}_{slugify(entity.get('product_name', 'entity'))}_{digest}"


def slugify(value: str) -> str:
    """Make a stable slug."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")[:80]


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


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
    parser.add_argument("--max-matches-per-entity", type=int, default=6)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_entity_comparable_layers(max_matches_per_entity=args.max_matches_per_entity)
    print("Product entity comparable layers written.")
    for summary in payload["subsector_summaries"]:
        print(
            f"{summary['subsector_code']} {summary['subsector_label']}: "
            f"{summary['anchor_entities_with_valid_peer_candidates']}/{summary['anchor_entity_count']} entities with peer candidates, "
            f"{summary['entity_comparable_record_count']} rows, "
            f"{summary['strong_entity_comparable_record_count']} strong rows"
        )


if __name__ == "__main__":
    main()
