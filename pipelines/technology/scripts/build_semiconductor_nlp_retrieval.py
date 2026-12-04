"""Discover Semiconductor comparable candidates with hybrid NLP retrieval."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_source_backed_full import (
    FULL_OUTPUT_PATH,
    GENERIC_BUSINESS_TERMS,
    LANE_EVIDENCE_TERMS,
)
from build_semiconductor_subsector_pipeline import APP_PAYLOAD_PATH, REVIEW_DIR, SEMICONDUCTOR_DIR
from icb_technology_taxonomy import BASE_DIR
from semiconductor_peer_tiers import (
    PEER_TIER_SCHEMA,
    count_peer_tiers,
    human_peer_tier,
    inferred_candidate_peer_tier,
    peer_tier_metadata,
)

OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
NLP_DISCOVERY_PATH = OUTPUTS_DIR / "nlp_comparable_discovery.json"
NLP_EVIDENCE_INDEX_PATH = OUTPUTS_DIR / "nlp_product_evidence_index.json"
NLP_CANDIDATES_PATH = OUTPUTS_DIR / "nlp_comparable_candidates.json"
REVENUE_CONTEXT_PATH = OUTPUTS_DIR / "revenue_source_context.json"
REVENUE_PRODUCT_MAP_PATH = OUTPUTS_DIR / "revenue_product_map.json"
NLP_REVIEW_QUEUE_PATH = REVIEW_DIR / "nlp_comparable_review_queue.json"
NLP_REVIEW_DECISIONS_CSV_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.csv"
NLP_REVIEW_DECISIONS_JSON_PATH = REVIEW_DIR / "nlp_comparable_review_decisions.json"
PILOT_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_extraction_pilot.json"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = REVIEW_DIR / "human_judgment_registry.json"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = OUTPUTS_DIR / "human_validated_comparable_map.json"

DEFAULT_TOP_K = 8
HIGH_CONFIDENCE_THRESHOLD = 0.72
REVIEW_THRESHOLD = 0.48

NLP_DECISION_FIELDS = [
    "review_id",
    "candidate_id",
    "review_status",
    "peer_tier",
    "peer_tier_rank",
    "peer_tier_label",
    "peer_tier_source",
    "priority",
    "anchor_ticker",
    "anchor_company_name",
    "anchor_product_name",
    "anchor_product_lane",
    "anchor_product_description",
    "anchor_matched_term",
    "anchor_evidence_snippet",
    "anchor_revenue_context_status",
    "anchor_top_revenue_sources",
    "anchor_product_revenue_source",
    "anchor_revenue_source_rank",
    "anchor_revenue_source_amount",
    "anchor_revenue_source_products",
    "peer_ticker",
    "peer_company_name",
    "peer_product_name",
    "peer_product_lane",
    "peer_product_description",
    "peer_matched_term",
    "peer_evidence_snippet",
    "peer_revenue_context_status",
    "peer_top_revenue_sources",
    "peer_product_revenue_source",
    "peer_revenue_source_rank",
    "peer_revenue_source_amount",
    "peer_revenue_source_products",
    "revenue_weighting_note",
    "hybrid_score",
    "confidence_label",
    "taxonomy_distance",
    "matches_existing_rule_candidate",
    "risk_flags",
    "shared_signal_terms",
    "comparison_basis",
    "human_judgment_status",
    "human_review_decision",
    "human_final_action",
    "human_include_as",
    "human_relationship_strength",
    "human_product_peer_eligible",
    "human_pipeline_weight",
    "human_review_confidence",
    "human_comparability_level",
    "human_suggested_tag",
    "human_review_reason",
    "decision",
    "confidence_override",
    "notes",
    "reviewer",
    "reviewed_at",
    "reason",
]

RELATED_LANES = {
    "processors_and_accelerators": {
        "eda_and_semiconductor_ip",
        "memory_and_storage_semiconductors",
        "connectivity_rf_optical_semiconductors",
        "semiconductor_products_integrated_chips",
    },
    "memory_and_storage_semiconductors": {
        "processors_and_accelerators",
        "semiconductor_products_integrated_chips",
    },
    "foundry_and_manufacturing_services": {
        "semiconductor_manufacturing_equipment",
        "semiconductor_products_integrated_chips",
        "eda_and_semiconductor_ip",
    },
    "analog_mixed_signal_power": {
        "connectivity_rf_optical_semiconductors",
        "semiconductor_products_integrated_chips",
    },
    "connectivity_rf_optical_semiconductors": {
        "analog_mixed_signal_power",
        "processors_and_accelerators",
        "semiconductor_products_integrated_chips",
    },
    "semiconductor_manufacturing_equipment": {
        "foundry_and_manufacturing_services",
        "semiconductor_products_integrated_chips",
    },
    "eda_and_semiconductor_ip": {
        "processors_and_accelerators",
        "foundry_and_manufacturing_services",
        "semiconductor_products_integrated_chips",
    },
    "semiconductor_products_integrated_chips": {
        "processors_and_accelerators",
        "analog_mixed_signal_power",
        "connectivity_rf_optical_semiconductors",
        "foundry_and_manufacturing_services",
        "semiconductor_manufacturing_equipment",
        "eda_and_semiconductor_ip",
    },
}

NON_TECH_SIC_HINTS = {
    "3714",
    "3949",
    "3990",
    "4100",
    "5700",
    "6199",
    "7340",
    "8742",
}

TECH_SIC_DESCRIPTION_PATTERN = re.compile(
    r"semiconductor|computer|software|electronic|electrical|communications|instrument|equipment|"
    r"machinery|measuring|testing|optical|prepackaged|data processing|systems design",
    re.IGNORECASE,
)

BUSINESS_ANCHORS = [
    "Item 1. Business",
    "ITEM 1. BUSINESS",
    "Item 4. Information on the Company",
    "Business Overview",
    "Our Business",
    "Overview",
]

MANUAL_REVENUE_PRODUCT_MAP = {
    "NVDA": {
        "Compute & Networking": [
            "Data Center accelerated computing and networking platforms",
            "Automotive platforms and autonomous vehicle software",
        ],
        "Graphics": [
            "GeForce and RTX graphics GPUs",
        ],
    },
    "AMD": {
        "Data Center": [
            "AMD EPYC server CPUs and Instinct AI accelerators",
        ],
        "Client and Gaming": [
            "Ryzen client CPUs/APUs and Radeon GPUs",
        ],
        "Embedded": [
            "Embedded FPGAs, adaptive SoCs and SOMs",
        ],
    },
    "INTC": {
        "Client Computing Group": [
            "CPUs and related processor products",
        ],
        "Intel Products": [
            "CPUs and related processor products",
            "Data Center and AI compute products",
        ],
        "Intel Foundry": [
            "Intel Foundry manufacturing and advanced packaging",
        ],
    },
    "AVGO": {
        "Semiconductor solutions": [
            "Custom AI accelerators and custom silicon",
            "Ethernet switching, routing, NICs and PHYs",
            "RF front-end modules and wireless connectivity chips",
        ],
        "Infrastructure software": [
            "Private cloud and enterprise infrastructure software",
        ],
    },
    "TSM": {
        "High Performance Computing platform": [
            "Wafer fabrication and foundry services",
            "TSMC 3DFabric advanced silicon stacking and packaging",
        ],
        "Smartphone platform": [
            "Wafer fabrication and foundry services",
        ],
        "Foundry and wafer fabrication": [
            "Wafer fabrication and foundry services",
            "TSMC 3DFabric advanced silicon stacking and packaging",
            "Technology platforms and design enablement",
        ],
    },
}


def build_nlp_comparable_discovery(top_k: int = DEFAULT_TOP_K) -> dict[str, Any]:
    """Build NLP evidence index and candidate comparable records."""
    full = load_json(FULL_OUTPUT_PATH)
    products = full.get("products", [])
    profiles_by_company = {
        profile["company_id"]: profile
        for profile in full.get("company_profiles", [])
    }
    existing_pairs = {
        (comparison["anchor_product_id"], comparison["peer_product_id"])
        for comparison in full.get("comparison_records", [])
    }

    evidence_documents = build_evidence_documents(products)
    product_index = build_product_index(products, evidence_documents, profiles_by_company)
    revenue_context = build_revenue_context(full, product_index)
    human_judgments = load_human_judgments()
    candidates = score_candidate_pairs(
        product_index,
        existing_pairs,
        human_judgment_pair_keys=set(human_judgments),
        top_k=top_k,
    )
    apply_human_judgments(candidates, human_judgments)
    review_queue = build_review_queue(candidates)
    summary = summarize_discovery(product_index, evidence_documents, candidates, review_queue, human_judgments)

    payload = {
        "discovery_id": "semiconductor_nlp_hybrid_comparable_discovery",
        "status": "generated_for_review",
        "methodology": {
            "retrieval_model": "Hybrid local NLP retrieval: word TF-IDF, char ngram TF-IDF, LSA semantic projection, tag/use-case overlap, and lane compatibility.",
            "top_k_per_primary_anchor": top_k,
            "high_confidence_threshold": HIGH_CONFIDENCE_THRESHOLD,
            "review_threshold": REVIEW_THRESHOLD,
            "human_qa_policy": "High-confidence clean candidates can be auto-kept; new, cross-taxonomy, generic-evidence, or low-score candidates remain reviewable.",
            "human_judgment_policy": "If review/human_judgment_registry.json exists, pair-level analyst decisions are joined to all directional NLP candidates and judged pairs are removed from the remaining review queue.",
        },
        "summary": summary,
        "revenue_context": revenue_context,
        "product_index": product_index,
        "evidence_documents": evidence_documents,
        "candidate_records": candidates,
        "review_queue": review_queue,
    }

    write_json(NLP_DISCOVERY_PATH, payload)
    write_json(REVENUE_CONTEXT_PATH, revenue_context)
    write_json(NLP_EVIDENCE_INDEX_PATH, {"evidence_documents": evidence_documents, "product_index": product_index})
    write_json(NLP_CANDIDATES_PATH, {"candidate_count": len(candidates), "candidate_records": candidates})
    write_json(NLP_REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_review_decisions(candidates, review_queue, revenue_context)
    write_augmented_app_payload(payload)
    return payload


def build_evidence_documents(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build compact evidence documents from product metadata and cached SEC text."""
    documents: list[dict[str, Any]] = []
    text_cache: dict[str, str] = {}

    for product in products:
        product_docs = []
        for evidence in product.get("evidence", []):
            product_docs.append(
                evidence_document(
                    product=product,
                    document_type="source_backed_product_evidence",
                    text=evidence.get("snippet", ""),
                    source_id=evidence.get("source_id", ""),
                    local_text_path=evidence.get("local_text_path", ""),
                    matched_term=evidence.get("matched_term", evidence.get("matched_anchor", "")),
                    matched_anchor=evidence.get("matched_anchor", ""),
                    match_level=evidence.get("match_level", product.get("source_backed_status", "")),
                )
            )

        local_text_path = first_local_text_path(product)
        if local_text_path:
            text = load_cached_text(local_text_path, text_cache)
            if text:
                product_docs.extend(extract_lane_documents(product, text, local_text_path))

        if not product_docs:
            product_docs.append(
                evidence_document(
                    product=product,
                    document_type="metadata_only_fallback",
                    text=product_search_metadata(product),
                    source_id="",
                    local_text_path="",
                    matched_term="",
                    matched_anchor="",
                    match_level="metadata_only",
                )
            )

        documents.extend(dedupe_documents(product_docs)[:6])

    return documents


def build_product_index(
    products: list[dict[str, Any]],
    evidence_documents: list[dict[str, Any]],
    profiles_by_company: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate evidence documents into one searchable record per product."""
    docs_by_product: dict[str, list[dict[str, Any]]] = {}
    for document in evidence_documents:
        docs_by_product.setdefault(document["product_id"], []).append(document)

    index = []
    for product in products:
        documents = docs_by_product.get(product["product_id"], [])
        profile = profiles_by_company.get(product["company_id"], {})
        search_text_parts = [
            product_search_metadata(product),
            " ".join(document["text"] for document in documents),
        ]
        risk_flags = []
        if product.get("source_backed_status") != "lane_keyword":
            risk_flags.append("generic_or_incomplete_product_evidence")
        if has_non_technology_sic_hint(profile):
            risk_flags.append("sec_sic_outside_typical_technology")
        if product.get("comparison_scope") == "adjacent_product_service_candidate":
            risk_flags.append("adjacent_not_semiconductor_subsector")

        index.append(
            {
                "product_id": product["product_id"],
                "company_id": product["company_id"],
                "ticker": product["ticker"],
                "company_name": product["company_name"],
                "comparison_scope": product["comparison_scope"],
                "product_name": product["product_name"],
                "product_lane": product["product_lane"],
                "product_lane_label": product["product_lane_label"],
                "icb_sector_code": product["icb_sector_code"],
                "icb_sector_label": product["icb_sector_label"],
                "icb_subsector_code": product["icb_subsector_code"],
                "icb_subsector_label": product["icb_subsector_label"],
                "market_cap_usd_approx": product.get("market_cap_usd_approx"),
                "source_backed_status": product.get("source_backed_status", ""),
                "technology_tags": product.get("technology_tags", []),
                "deployment_context": product.get("deployment_context", []),
                "customer_use_cases": product.get("customer_use_cases", []),
                "evidence_document_ids": [document["evidence_document_id"] for document in documents],
                "primary_evidence": documents[0] if documents else {},
                "search_text": normalize_search_text(" ".join(search_text_parts)),
                "risk_flags": sorted(set(risk_flags)),
            }
        )
    return index


def build_revenue_context(full: dict[str, Any], product_index: list[dict[str, Any]]) -> dict[str, Any]:
    """Build top revenue-source context for manual comparable review."""
    revenue_product_map = load_json(REVENUE_PRODUCT_MAP_PATH) if REVENUE_PRODUCT_MAP_PATH.exists() else {}
    if revenue_product_map.get("company_records"):
        return build_revenue_context_from_product_map(full, product_index, revenue_product_map)

    pilot = load_json(PILOT_OUTPUT_PATH) if PILOT_OUTPUT_PATH.exists() else {}
    pilot_segments_by_ticker: dict[str, list[dict[str, Any]]] = {}
    pilot_products_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for segment in pilot.get("segments", []):
        if segment.get("revenue") is not None:
            pilot_segments_by_ticker.setdefault(segment["ticker"].upper(), []).append(segment)
    for product in pilot.get("products", []):
        pilot_products_by_ticker.setdefault(product["ticker"].upper(), []).append(product)

    product_index_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for product in product_index:
        product_index_by_ticker.setdefault(product["ticker"].upper(), []).append(product)

    company_contexts = {}
    for profile in full.get("company_profiles", []):
        ticker = profile["ticker"].upper()
        segments = sorted(
            pilot_segments_by_ticker.get(ticker, []),
            key=lambda item: item.get("revenue") or 0,
            reverse=True,
        )
        if segments:
            revenue_sources = [
                build_revenue_source_record(
                    rank=index + 1,
                    segment=segment,
                    products=pilot_products_by_ticker.get(ticker, []),
                )
                for index, segment in enumerate(segments[:3])
            ]
            status = "extracted_from_source_backed_pilot"
        else:
            revenue_sources = []
            status = "revenue_needs_extraction"

        company_contexts[profile["company_id"]] = {
            "company_id": profile["company_id"],
            "ticker": ticker,
            "company_name": profile["company_name"],
            "revenue_context_status": status,
            "top_revenue_sources": revenue_sources,
            "fallback_product_lanes": [
                product["product_name"]
                for product in product_index_by_ticker.get(ticker, [])
            ],
            "review_note": (
                "Top revenue sources are extracted only for pilot companies. "
                "Other companies need explicit revenue-source extraction before revenue-weighted comparable scoring."
                if status == "revenue_needs_extraction"
                else "Top revenue sources come from the source-backed pilot; verify whether sources overlap or represent subtotal/total disclosures."
            ),
        }

    return {
        "context_id": "semiconductor_revenue_source_context",
        "status": "partial_generated_for_review",
        "source_policy": "Use exact source-backed pilot revenue segments when available; otherwise mark revenue_needs_extraction.",
        "company_count": len(company_contexts),
        "companies_with_extracted_revenue_sources": sum(
            1
            for context in company_contexts.values()
            if context["revenue_context_status"] == "extracted_from_source_backed_pilot"
        ),
        "companies_needing_revenue_extraction": sum(
            1
            for context in company_contexts.values()
            if context["revenue_context_status"] == "revenue_needs_extraction"
        ),
        "company_contexts": company_contexts,
    }


def build_revenue_context_from_product_map(
    full: dict[str, Any],
    product_index: list[dict[str, Any]],
    revenue_product_map: dict[str, Any],
) -> dict[str, Any]:
    """Build review revenue context from the full revenue/product map."""
    product_index_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for product in product_index:
        product_index_by_ticker.setdefault(product["ticker"].upper(), []).append(product)

    map_by_ticker = {
        record["ticker"].upper(): record
        for record in revenue_product_map.get("company_records", [])
    }
    company_contexts = {}
    for profile in full.get("company_profiles", []):
        ticker = profile["ticker"].upper()
        company_record = map_by_ticker.get(ticker, {})
        sources = [
            revenue_context_source(source)
            for source in company_record.get("top_revenue_sources", [])
        ]
        status = company_record.get("revenue_context_status", "revenue_needs_extraction")
        company_contexts[profile["company_id"]] = {
            "company_id": profile["company_id"],
            "ticker": ticker,
            "company_name": profile["company_name"],
            "revenue_context_status": status,
            "top_revenue_sources": sources,
            "fallback_product_lanes": [
                product["product_name"]
                for product in product_index_by_ticker.get(ticker, [])
            ],
            "review_note": revenue_product_map_review_note(company_record),
        }

    return {
        "context_id": "semiconductor_revenue_source_context",
        "status": "generated_from_revenue_product_map",
        "source_policy": "Use revenue_product_map.json when available; it combines curated pilot revenue, filing table extraction, and explicit fallback records.",
        "company_count": len(company_contexts),
        "companies_with_extracted_revenue_sources": sum(
            1
            for context in company_contexts.values()
            if context["revenue_context_status"] != "revenue_needs_extraction"
        ),
        "companies_needing_revenue_extraction": sum(
            1
            for context in company_contexts.values()
            if context["revenue_context_status"] == "revenue_needs_extraction"
        ),
        "companies_with_numeric_revenue_sources": revenue_product_map.get("companies_with_numeric_revenue_sources", 0),
        "companies_with_percentage_revenue_sources": revenue_product_map.get("companies_with_percentage_revenue_sources", 0),
        "companies_with_heuristic_fallback": revenue_product_map.get("companies_with_heuristic_fallback", 0),
        "revenue_product_map_status_counts": revenue_product_map.get("status_counts", {}),
        "company_contexts": company_contexts,
    }


def revenue_context_source(source: dict[str, Any]) -> dict[str, Any]:
    """Convert revenue/product-map source into NLP review context shape."""
    products = source.get("important_products", [])
    if not products:
        products = [
            item.get("product_name", "")
            for item in source.get("important_product_records", [])
            if item.get("product_name")
        ]
    return {
        "rank": source.get("rank"),
        "source_name": source.get("source_name", ""),
        "revenue": source.get("revenue"),
        "revenue_currency": source.get("revenue_currency", ""),
        "revenue_unit": source.get("revenue_unit", ""),
        "revenue_percent": source.get("revenue_percent"),
        "revenue_display": source.get("revenue_display", ""),
        "important_products": products,
        "important_product_records": source.get("important_product_records", []),
        "evidence_snippet": " ".join(
            evidence.get("snippet", "")
            for evidence in source.get("evidence", [])[:2]
        ).strip(),
        "confidence": source.get("confidence", ""),
        "extraction_method": source.get("extraction_method", ""),
    }


def revenue_product_map_review_note(company_record: dict[str, Any]) -> str:
    """Build a review note for revenue/product map context."""
    status = company_record.get("revenue_context_status", "")
    if status == "pilot_exact":
        return "Top revenue sources come from the curated source-backed pilot."
    if status == "source_backed_table_extraction":
        return "Top revenue sources were extracted from cached official filing tables; verify row labels for unusual tables."
    if status == "heuristic_lane_fallback":
        return "No usable source-level revenue table was extracted; revenue source uses a low-confidence product-lane fallback."
    if status == "manual_override_replace":
        return "Top revenue sources come from analyst-filled manual overrides replacing the machine-generated record."
    if status == "manual_review_keep_current":
        return "Top revenue sources were manually reviewed and kept as current."
    if status == "manual_needs_more_research":
        return "Manual review supplied provisional context but marked the company as needing more research."
    return company_record.get("review_reason", "")


def build_revenue_source_record(
    *,
    rank: int,
    segment: dict[str, Any],
    products: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one top revenue-source record with likely important products."""
    matched_products = match_products_to_segment(segment, products)
    return {
        "rank": rank,
        "source_name": segment["segment_name"],
        "revenue": segment.get("revenue"),
        "revenue_currency": segment.get("revenue_currency", ""),
        "revenue_unit": segment.get("revenue_unit", ""),
        "revenue_display": revenue_display(segment),
        "important_products": [
            product["product_name"]
            for product in matched_products
        ],
        "evidence_snippet": " ".join(
            evidence.get("snippet", "")
            for evidence in segment.get("evidence", [])[:2]
        ).strip(),
    }


def match_products_to_segment(segment: dict[str, Any], products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Match pilot products to a revenue segment with simple evidence/text overlap."""
    if not products:
        return []
    ticker = segment.get("ticker", "").upper()
    manual_names = MANUAL_REVENUE_PRODUCT_MAP.get(ticker, {}).get(segment.get("segment_name", ""), [])
    if manual_names:
        return [
            product
            for product in products
            if product.get("product_name") in manual_names
        ]

    scored = []
    segment_text = normalize_term(
        " ".join(
            [
                segment.get("segment_name", ""),
                " ".join(evidence.get("matched_anchor", "") for evidence in segment.get("evidence", [])),
                " ".join(evidence.get("snippet", "") for evidence in segment.get("evidence", [])),
            ]
        )
    )
    for product in products:
        product_terms = [
            product.get("product_name", ""),
            product.get("product_lane_label", ""),
            " ".join(product.get("technology_tags", [])),
            " ".join(product.get("customer_use_cases", [])),
            " ".join(evidence.get("matched_anchor", "") for evidence in product.get("evidence", [])),
        ]
        product_tokens = meaningful_tokens(" ".join(product_terms))
        segment_tokens = meaningful_tokens(segment_text)
        overlap = len(product_tokens & segment_tokens)
        scored.append((overlap, product["product_name"], product))
    matched = [
        product
        for overlap, _, product in sorted(scored, reverse=True)
        if overlap >= 3
    ]
    return matched[:4]


def meaningful_tokens(text: str) -> set[str]:
    """Return useful tokens for revenue/product matching."""
    stopwords = {
        "and",
        "or",
        "the",
        "our",
        "for",
        "with",
        "products",
        "product",
        "services",
        "service",
        "segment",
        "includes",
        "including",
        "platform",
        "platforms",
        "technology",
        "technologies",
        "solutions",
        "systems",
    }
    return {
        token
        for token in normalize_term(text).split()
        if len(token) > 2 and token not in stopwords
    }


def revenue_display(segment: dict[str, Any]) -> str:
    """Build a compact revenue display."""
    value = segment.get("revenue")
    if value is None:
        return ""
    currency = segment.get("revenue_currency", "")
    unit = segment.get("revenue_unit", "")
    return f"{currency} {value:,} {unit}".strip()


def score_candidate_pairs(
    product_index: list[dict[str, Any]],
    existing_pairs: set[tuple[str, str]],
    *,
    human_judgment_pair_keys: set[str],
    top_k: int,
) -> list[dict[str, Any]]:
    """Score product-level comparable candidates with hybrid retrieval."""
    texts = [product["search_text"] for product in product_index]
    word_scores = cosine_score_matrix(
        TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, min_df=1),
        texts,
    )
    char_scores = cosine_score_matrix(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True),
        texts,
    )
    semantic_scores = lsa_score_matrix(texts)

    candidates: list[dict[str, Any]] = []
    for anchor_index, anchor in enumerate(product_index):
        if anchor["comparison_scope"] != "primary_subsector":
            continue

        scored_peers = []
        for peer_index, peer in enumerate(product_index):
            if anchor_index == peer_index or anchor["company_id"] == peer["company_id"]:
                continue
            score_parts = score_pair(
                anchor=anchor,
                peer=peer,
                word_score=float(word_scores[anchor_index, peer_index]),
                char_score=float(char_scores[anchor_index, peer_index]),
                semantic_score=float(semantic_scores[anchor_index, peer_index]),
            )
            scored_peers.append((score_parts["hybrid_score"], peer_index, score_parts))

        selected_peers: dict[int, dict[str, Any]] = {}
        for _, peer_index, score_parts in sorted(scored_peers, reverse=True)[:top_k]:
            selected_peers[peer_index] = score_parts
        for _, peer_index, score_parts in scored_peers:
            peer = product_index[peer_index]
            pair_key = canonical_ticker_pair_key(anchor["ticker"], peer["ticker"])
            if pair_key in human_judgment_pair_keys:
                selected_peers[peer_index] = score_parts

        for peer_index, score_parts in selected_peers.items():
            peer = product_index[peer_index]
            candidate = build_candidate_record(
                anchor=anchor,
                peer=peer,
                score_parts=score_parts,
                existing_pairs=existing_pairs,
            )
            pair_key = canonical_ticker_pair_key(candidate["anchor_ticker"], candidate["peer_ticker"])
            if (
                candidate["hybrid_score"] >= REVIEW_THRESHOLD
                or candidate["matches_existing_rule_candidate"]
                or pair_key in human_judgment_pair_keys
            ):
                candidates.append(candidate)

    return sorted(
        candidates,
        key=lambda candidate: (
            -candidate["hybrid_score"],
            candidate["anchor_ticker"],
            candidate["peer_ticker"],
        ),
    )


def score_pair(
    *,
    anchor: dict[str, Any],
    peer: dict[str, Any],
    word_score: float,
    char_score: float,
    semantic_score: float,
) -> dict[str, Any]:
    """Combine retrieval and metadata signals."""
    tag_overlap = jaccard(
        anchor.get("technology_tags", []) + anchor.get("customer_use_cases", []) + anchor.get("deployment_context", []),
        peer.get("technology_tags", []) + peer.get("customer_use_cases", []) + peer.get("deployment_context", []),
    )
    lane_score = lane_compatibility(anchor["product_lane"], peer["product_lane"])
    market_cap_score = market_cap_similarity(anchor.get("market_cap_usd_approx"), peer.get("market_cap_usd_approx"))

    hybrid = (
        0.34 * word_score
        + 0.18 * char_score
        + 0.24 * semantic_score
        + 0.14 * tag_overlap
        + 0.08 * lane_score
        + 0.02 * market_cap_score
    )

    if "generic_or_incomplete_product_evidence" in anchor.get("risk_flags", []):
        hybrid -= 0.08
    if "generic_or_incomplete_product_evidence" in peer.get("risk_flags", []):
        hybrid -= 0.08

    return {
        "hybrid_score": round(max(0.0, min(1.0, hybrid)), 4),
        "word_tfidf_score": round(word_score, 4),
        "char_ngram_score": round(char_score, 4),
        "semantic_lsa_score": round(semantic_score, 4),
        "tag_overlap_score": round(tag_overlap, 4),
        "lane_compatibility_score": round(lane_score, 4),
        "market_cap_similarity_score": round(market_cap_score, 4),
    }


def build_candidate_record(
    *,
    anchor: dict[str, Any],
    peer: dict[str, Any],
    score_parts: dict[str, Any],
    existing_pairs: set[tuple[str, str]],
) -> dict[str, Any]:
    """Build one NLP candidate record."""
    taxonomy_distance = classify_taxonomy_distance(anchor, peer)
    risk_flags = build_candidate_risk_flags(anchor, peer, taxonomy_distance, score_parts)
    matches_existing = (anchor["product_id"], peer["product_id"]) in existing_pairs
    review_status = classify_review_status(score_parts["hybrid_score"], risk_flags, matches_existing)
    tier_metadata = peer_tier_metadata(
        inferred_candidate_peer_tier(
            {
                "anchor_product_lane": anchor["product_lane"],
                "peer_product_lane": peer["product_lane"],
                "review_status": review_status,
                "taxonomy_distance": taxonomy_distance,
                "hybrid_score": score_parts["hybrid_score"],
            }
        )
    )
    shared_terms = shared_signal_terms(anchor, peer)
    anchor_evidence = compact_evidence(anchor.get("primary_evidence", {}), "anchor_product_or_service")
    peer_evidence = compact_evidence(peer.get("primary_evidence", {}), "peer_product_or_service")
    anchor_product_description = build_product_description(anchor, anchor_evidence)
    peer_product_description = build_product_description(peer, peer_evidence)

    return {
        "candidate_id": stable_id("nlp_cmp", anchor["product_id"], peer["product_id"]),
        "anchor_company_id": anchor["company_id"],
        "anchor_ticker": anchor["ticker"],
        "anchor_company_name": anchor["company_name"],
        "anchor_product_id": anchor["product_id"],
        "anchor_product_name": anchor["product_name"],
        "anchor_product_description": anchor_product_description,
        "anchor_product_evidence_term": anchor_evidence.get("matched_term", ""),
        "peer_company_id": peer["company_id"],
        "peer_ticker": peer["ticker"],
        "peer_company_name": peer["company_name"],
        "peer_product_id": peer["product_id"],
        "peer_product_name": peer["product_name"],
        "peer_product_description": peer_product_description,
        "peer_product_evidence_term": peer_evidence.get("matched_term", ""),
        "product_lane": anchor["product_lane"],
        "anchor_product_lane": anchor["product_lane"],
        "peer_product_lane": peer["product_lane"],
        "taxonomy_distance": taxonomy_distance,
        "matches_existing_rule_candidate": matches_existing,
        "hybrid_score": score_parts["hybrid_score"],
        "confidence_label": confidence_label(score_parts["hybrid_score"]),
        "score_breakdown": {
            key: value
            for key, value in score_parts.items()
            if key != "hybrid_score"
        },
        "review_status": review_status,
        "peer_tier": tier_metadata["peer_tier"],
        "peer_tier_rank": tier_metadata["peer_tier_rank"],
        "peer_tier_label": tier_metadata["peer_tier_label"],
        "peer_tier_source": "model_inferred",
        "risk_flags": risk_flags,
        "shared_signal_terms": shared_terms,
        "source_ids": sorted(
            {
                source_id
                for source_id in (
                    anchor.get("primary_evidence", {}).get("source_id", ""),
                    peer.get("primary_evidence", {}).get("source_id", ""),
                )
                if source_id
            }
        ),
        "evidence": [
            anchor_evidence,
            peer_evidence,
        ],
        "comparison_basis": build_comparison_basis(
            anchor=anchor,
            peer=peer,
            anchor_description=anchor_product_description,
            peer_description=peer_product_description,
            shared_terms=shared_terms,
            score_parts=score_parts,
            taxonomy_distance=taxonomy_distance,
        ),
        "rationale": build_candidate_rationale(anchor, peer, score_parts, taxonomy_distance, matches_existing, shared_terms),
    }


def load_human_judgments() -> dict[str, dict[str, Any]]:
    """Load pair-level analyst judgments when available."""
    if not HUMAN_JUDGMENT_REGISTRY_JSON_PATH.exists():
        return {}
    payload = load_json(HUMAN_JUDGMENT_REGISTRY_JSON_PATH)
    return {
        record["canonical_pair_key"]: record
        for record in payload.get("records", [])
        if record.get("canonical_pair_key")
    }


def apply_human_judgments(
    candidates: list[dict[str, Any]],
    human_judgments: dict[str, dict[str, Any]],
) -> None:
    """Attach pair-level analyst judgments to directional NLP candidates."""
    for candidate in candidates:
        pair_key = canonical_ticker_pair_key(candidate["anchor_ticker"], candidate["peer_ticker"])
        candidate["canonical_pair_key"] = pair_key
        judgment = human_judgments.get(pair_key)
        if not judgment:
            candidate["human_judgment_status"] = "unjudged"
            candidate["human_review_decision"] = ""
            candidate["human_final_action"] = ""
            candidate["human_include_as"] = ""
            candidate["human_relationship_strength"] = ""
            candidate["human_peer_tier"] = ""
            candidate["human_peer_tier_rank"] = None
            candidate["human_peer_tier_label"] = ""
            candidate["human_product_peer_eligible"] = None
            candidate["human_pipeline_weight"] = None
            candidate["human_review_confidence"] = ""
            candidate["human_comparability_level"] = ""
            candidate["human_suggested_tag"] = ""
            candidate["human_review_reason"] = ""
            candidate["product_peer_eligible_after_human_review"] = None
            continue

        tier_metadata = peer_tier_metadata(human_peer_tier(judgment))
        candidate["human_judgment_status"] = "judged"
        candidate["human_review_decision"] = judgment.get("manual_decision", "")
        candidate["human_final_action"] = judgment.get("final_action", "")
        candidate["human_include_as"] = judgment.get("include_as", "")
        candidate["human_relationship_strength"] = judgment.get("relationship_strength", "")
        candidate["human_peer_tier"] = tier_metadata["peer_tier"]
        candidate["human_peer_tier_rank"] = tier_metadata["peer_tier_rank"]
        candidate["human_peer_tier_label"] = tier_metadata["peer_tier_label"]
        candidate["peer_tier"] = tier_metadata["peer_tier"]
        candidate["peer_tier_rank"] = tier_metadata["peer_tier_rank"]
        candidate["peer_tier_label"] = tier_metadata["peer_tier_label"]
        candidate["peer_tier_source"] = "human_judgment"
        candidate["human_product_peer_eligible"] = judgment.get("product_peer_eligible")
        candidate["human_pipeline_weight"] = judgment.get("pipeline_weight")
        candidate["human_review_confidence"] = judgment.get("review_confidence", "")
        candidate["human_comparability_level"] = judgment.get("comparability_level", "")
        candidate["human_suggested_tag"] = judgment.get("suggested_tag", "")
        candidate["human_review_reason"] = judgment.get("review_reason", "")
        candidate["product_peer_eligible_after_human_review"] = judgment.get("product_peer_eligible")
        candidate["human_judgment"] = {
            "canonical_pair_key": pair_key,
            "manual_decision": judgment.get("manual_decision", ""),
            "final_action": judgment.get("final_action", ""),
            "include_as": judgment.get("include_as", ""),
            "relationship_strength": judgment.get("relationship_strength", ""),
            "peer_tier": tier_metadata["peer_tier"],
            "peer_tier_rank": tier_metadata["peer_tier_rank"],
            "peer_tier_label": tier_metadata["peer_tier_label"],
            "product_peer_eligible": judgment.get("product_peer_eligible"),
            "pipeline_weight": judgment.get("pipeline_weight"),
            "review_confidence": judgment.get("review_confidence", ""),
            "comparability_level": judgment.get("comparability_level", ""),
            "suggested_tag": judgment.get("suggested_tag", ""),
            "review_reason": judgment.get("review_reason", ""),
        }


def canonical_ticker_pair_key(left: str, right: str) -> str:
    """Build the directionless ticker-pair key used by the human registry."""
    return "-".join(sorted([normalize_ticker(left), normalize_ticker(right)]))


def normalize_ticker(value: str) -> str:
    """Normalize a ticker-like string."""
    return re.sub(r"[^A-Za-z0-9.]+", "", str(value or "")).upper()


def build_review_queue(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build review items for NLP candidates."""
    items = []
    for candidate in candidates:
        if candidate.get("human_judgment_status") == "judged":
            continue
        if candidate["review_status"] in {
            "auto_keep_candidate",
            "existing_rule_supported_by_nlp",
            "existing_rule_supported_by_source_backed_lane",
        }:
            continue
        items.append(
            {
                "review_id": stable_id("review", candidate["candidate_id"]),
                "review_type": "nlp_comparable_candidate_review",
                "priority": review_priority(candidate),
                "candidate_id": candidate["candidate_id"],
                "anchor_ticker": candidate["anchor_ticker"],
                "peer_ticker": candidate["peer_ticker"],
                "review_status": candidate["review_status"],
                "risk_flags": candidate["risk_flags"],
                "reason": review_reason(candidate),
            }
        )
    return items


def write_review_decisions(
    candidates: list[dict[str, Any]],
    review_queue: list[dict[str, Any]],
    revenue_context: dict[str, Any],
) -> None:
    """Write a CSV/JSON decision table for human NLP QA."""
    existing = load_existing_nlp_decisions()
    candidates_by_id = {
        candidate["candidate_id"]: candidate
        for candidate in candidates
    }
    company_revenue_contexts = revenue_context.get("company_contexts", {})
    rows = []
    for item in review_queue:
        candidate = candidates_by_id[item["candidate_id"]]
        anchor_evidence, peer_evidence = candidate_pair_evidence(candidate)
        anchor_revenue = revenue_context_for_candidate_side(
            candidate=candidate,
            side="anchor",
            company_contexts=company_revenue_contexts,
        )
        peer_revenue = revenue_context_for_candidate_side(
            candidate=candidate,
            side="peer",
            company_contexts=company_revenue_contexts,
        )
        row = {
            "review_id": item["review_id"],
            "candidate_id": item["candidate_id"],
            "review_status": item["review_status"],
            "peer_tier": candidate.get("peer_tier", ""),
            "peer_tier_rank": str(candidate.get("peer_tier_rank", "")),
            "peer_tier_label": candidate.get("peer_tier_label", ""),
            "peer_tier_source": candidate.get("peer_tier_source", ""),
            "priority": item["priority"],
            "anchor_ticker": candidate["anchor_ticker"],
            "anchor_company_name": candidate["anchor_company_name"],
            "anchor_product_name": candidate["anchor_product_name"],
            "anchor_product_lane": candidate["anchor_product_lane"],
            "anchor_product_description": candidate.get("anchor_product_description", ""),
            "anchor_matched_term": anchor_evidence.get("matched_term", ""),
            "anchor_evidence_snippet": evidence_snippet(anchor_evidence),
            "anchor_revenue_context_status": anchor_revenue["revenue_context_status"],
            "anchor_top_revenue_sources": anchor_revenue["top_revenue_sources"],
            "anchor_product_revenue_source": anchor_revenue["product_revenue_source"],
            "anchor_revenue_source_rank": anchor_revenue["revenue_source_rank"],
            "anchor_revenue_source_amount": anchor_revenue["revenue_source_amount"],
            "anchor_revenue_source_products": anchor_revenue["revenue_source_products"],
            "peer_ticker": candidate["peer_ticker"],
            "peer_company_name": candidate["peer_company_name"],
            "peer_product_name": candidate["peer_product_name"],
            "peer_product_lane": candidate["peer_product_lane"],
            "peer_product_description": candidate.get("peer_product_description", ""),
            "peer_matched_term": peer_evidence.get("matched_term", ""),
            "peer_evidence_snippet": evidence_snippet(peer_evidence),
            "peer_revenue_context_status": peer_revenue["revenue_context_status"],
            "peer_top_revenue_sources": peer_revenue["top_revenue_sources"],
            "peer_product_revenue_source": peer_revenue["product_revenue_source"],
            "peer_revenue_source_rank": peer_revenue["revenue_source_rank"],
            "peer_revenue_source_amount": peer_revenue["revenue_source_amount"],
            "peer_revenue_source_products": peer_revenue["revenue_source_products"],
            "revenue_weighting_note": revenue_weighting_note(anchor_revenue, peer_revenue),
            "hybrid_score": str(candidate["hybrid_score"]),
            "confidence_label": candidate["confidence_label"],
            "taxonomy_distance": candidate["taxonomy_distance"],
            "matches_existing_rule_candidate": str(candidate["matches_existing_rule_candidate"]).lower(),
            "risk_flags": " | ".join(candidate["risk_flags"]),
            "shared_signal_terms": " | ".join(candidate["shared_signal_terms"]),
            "comparison_basis": candidate.get("comparison_basis", ""),
            "human_judgment_status": candidate.get("human_judgment_status", "unjudged"),
            "human_review_decision": candidate.get("human_review_decision", ""),
            "human_final_action": candidate.get("human_final_action", ""),
            "human_include_as": candidate.get("human_include_as", ""),
            "human_relationship_strength": candidate.get("human_relationship_strength", ""),
            "human_product_peer_eligible": bool_csv(candidate.get("human_product_peer_eligible")),
            "human_pipeline_weight": numeric_csv(candidate.get("human_pipeline_weight")),
            "human_review_confidence": candidate.get("human_review_confidence", ""),
            "human_comparability_level": candidate.get("human_comparability_level", ""),
            "human_suggested_tag": candidate.get("human_suggested_tag", ""),
            "human_review_reason": candidate.get("human_review_reason", ""),
            "decision": default_decision_from_human_judgment(candidate),
            "confidence_override": "",
            "notes": "",
            "reviewer": "",
            "reviewed_at": "",
            "reason": item["reason"],
        }
        if row["review_id"] in existing:
            row.update(preserved_decision_fields(existing[row["review_id"]]))
        rows.append(row)

    payload = {
        "decision_schema": {
            "decision_values": ["pending", "keep", "exclude", "reclassify", "adjust_confidence"],
            "human_decision_values": [
                "keep",
                "keep_but_partial",
                "reject_or_adjacent_only",
                "reject_or_broad_only",
                "reject",
                "special_case_not_independent_peer",
            ],
            "notes": "Generated NLP review table. Human-entered decision fields are preserved on refresh by review_id; pair-level analyst judgments are also joined from human_judgment_registry.json.",
        },
        "review_count": len(rows),
        "pending_count": sum(1 for row in rows if row["decision"] == "pending"),
        "items": rows,
    }
    write_json(NLP_REVIEW_DECISIONS_JSON_PATH, payload)
    write_csv(NLP_REVIEW_DECISIONS_CSV_PATH, rows, NLP_DECISION_FIELDS)


def candidate_pair_evidence(candidate: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return anchor and peer evidence objects from a candidate."""
    anchor_evidence: dict[str, Any] = {}
    peer_evidence: dict[str, Any] = {}
    for evidence in candidate.get("evidence", []):
        role = evidence.get("evidence_role", "")
        if role == "anchor_product_or_service":
            anchor_evidence = evidence
        elif role == "peer_product_or_service":
            peer_evidence = evidence
    return anchor_evidence, peer_evidence


def evidence_snippet(evidence: dict[str, Any]) -> str:
    """Return a short, CSV-friendly evidence snippet."""
    snippet = evidence.get("snippet", "")
    return re.sub(r"\s+", " ", snippet).strip()


def revenue_context_for_candidate_side(
    *,
    candidate: dict[str, Any],
    side: str,
    company_contexts: dict[str, dict[str, Any]],
) -> dict[str, str]:
    """Return CSV-friendly revenue context for anchor or peer side."""
    company_id = candidate[f"{side}_company_id"]
    product_name = candidate[f"{side}_product_name"]
    context = company_contexts.get(company_id, {})
    sources = context.get("top_revenue_sources", [])
    best_source = best_revenue_source_for_product(product_name, sources)
    return {
        "revenue_context_status": context.get("revenue_context_status", "revenue_needs_extraction"),
        "top_revenue_sources": format_top_revenue_sources(sources) or "revenue_needs_extraction",
        "product_revenue_source": best_source.get("source_name", "not_mapped_to_revenue_source"),
        "revenue_source_rank": str(best_source.get("rank", "")),
        "revenue_source_amount": best_source.get("revenue_display", ""),
        "revenue_source_products": " | ".join(best_source.get("important_products", [])),
    }


def best_revenue_source_for_product(product_name: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Choose the most relevant extracted revenue source for a product name."""
    if not sources:
        return {}
    product_tokens = set(normalize_term(product_name).split())
    scored = []
    for source in sources:
        source_terms = [
            source.get("source_name", ""),
            " ".join(source.get("important_products", [])),
            source.get("evidence_snippet", ""),
        ]
        source_tokens = set(normalize_term(" ".join(source_terms)).split())
        overlap = len(product_tokens & source_tokens)
        scored.append((overlap, -(source.get("revenue") or 0), source))
    scored = sorted(scored, reverse=True)
    if scored and scored[0][0] > 0:
        return scored[0][2]
    return sources[0]


def format_top_revenue_sources(sources: list[dict[str, Any]]) -> str:
    """Format top revenue sources for a CSV cell."""
    return " ; ".join(
        f"#{source['rank']} {source['source_name']} ({source.get('revenue_display', '')})"
        for source in sources
    )


def revenue_weighting_note(anchor_revenue: dict[str, str], peer_revenue: dict[str, str]) -> str:
    """Explain whether revenue weighting is available for this candidate pair."""
    statuses = {
        anchor_revenue.get("revenue_context_status"),
        peer_revenue.get("revenue_context_status"),
    }
    source_backed_statuses = {
        "extracted_from_source_backed_pilot",
        "pilot_exact",
        "source_backed_table_extraction",
        "manual_override_replace",
        "manual_review_keep_current",
    }
    if statuses <= source_backed_statuses:
        return "Both sides have extracted revenue-source context; use product similarity plus revenue-source importance."
    if statuses & source_backed_statuses:
        return "Only one side has extracted revenue-source context; do not over-weight revenue until the other side is extracted."
    if "heuristic_lane_fallback" in statuses:
        return "At least one side uses low-confidence revenue-source fallback; use product evidence first and treat revenue weighting as provisional."
    return "Revenue sources still need extraction for both sides; use product evidence for now and mark revenue context as pending."


def load_existing_nlp_decisions() -> dict[str, dict[str, str]]:
    """Load existing NLP decisions so refreshes preserve human work."""
    if not NLP_REVIEW_DECISIONS_CSV_PATH.exists():
        return {}
    with NLP_REVIEW_DECISIONS_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return {
            row["review_id"]: row
            for row in reader
            if row.get("review_id")
        }


def preserved_decision_fields(row: dict[str, str]) -> dict[str, str]:
    """Return human-editable fields to preserve."""
    return {
        "decision": row.get("decision") or "pending",
        "confidence_override": row.get("confidence_override", ""),
        "notes": row.get("notes", ""),
        "reviewer": row.get("reviewer", ""),
        "reviewed_at": row.get("reviewed_at", ""),
    }


def default_decision_from_human_judgment(candidate: dict[str, Any]) -> str:
    """Map a joined human judgment to the editable decision field."""
    if candidate.get("human_judgment_status") != "judged":
        return "pending"
    decision = candidate.get("human_review_decision", "")
    if decision in {"keep", "keep_but_partial"}:
        return "keep"
    return "exclude"


def bool_csv(value: Any) -> str:
    """Render booleans for CSV without turning missing values into text."""
    if value is None:
        return ""
    return str(bool(value)).lower()


def numeric_csv(value: Any) -> str:
    """Render numbers for CSV without turning missing values into text."""
    if value is None:
        return ""
    return str(value)


def summarize_discovery(
    product_index: list[dict[str, Any]],
    evidence_documents: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    review_queue: list[dict[str, Any]],
    human_judgments: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Summarize NLP discovery outputs."""
    status_counts: dict[str, int] = {}
    taxonomy_counts: dict[str, int] = {}
    human_decision_counts: dict[str, int] = {}
    peer_tier_counts: dict[str, int] = {}
    human_peer_tier_counts: dict[str, int] = {}
    judged_pair_keys = set()
    candidate_pair_keys = set()
    for candidate in candidates:
        status_counts[candidate["review_status"]] = status_counts.get(candidate["review_status"], 0) + 1
        taxonomy_counts[candidate["taxonomy_distance"]] = taxonomy_counts.get(candidate["taxonomy_distance"], 0) + 1
        peer_tier = candidate.get("peer_tier", "reject")
        peer_tier_counts[peer_tier] = peer_tier_counts.get(peer_tier, 0) + 1
        pair_key = candidate.get("canonical_pair_key") or canonical_ticker_pair_key(
            candidate.get("anchor_ticker", ""),
            candidate.get("peer_ticker", ""),
        )
        candidate_pair_keys.add(pair_key)
        if candidate.get("human_judgment_status") == "judged":
            judged_pair_keys.add(pair_key)
            decision = candidate.get("human_review_decision", "missing_decision")
            human_decision_counts[decision] = human_decision_counts.get(decision, 0) + 1
            human_tier = candidate.get("human_peer_tier") or candidate.get("peer_tier", "reject")
            human_peer_tier_counts[human_tier] = human_peer_tier_counts.get(human_tier, 0) + 1

    human_registry_pair_keys = set(human_judgments.keys())
    missing_human_pairs = sorted(human_registry_pair_keys - candidate_pair_keys)

    return {
        "product_count": len(product_index),
        "primary_anchor_product_count": sum(1 for product in product_index if product["comparison_scope"] == "primary_subsector"),
        "evidence_document_count": len(evidence_documents),
        "candidate_count": len(candidates),
        "review_queue_count": len(review_queue),
        "existing_rule_candidate_overlap_count": sum(1 for candidate in candidates if candidate["matches_existing_rule_candidate"]),
        "new_candidate_count": sum(1 for candidate in candidates if not candidate["matches_existing_rule_candidate"]),
        "review_status_counts": dict(sorted(status_counts.items())),
        "taxonomy_distance_counts": dict(sorted(taxonomy_counts.items())),
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "peer_tier_counts_by_candidate_record": count_peer_tiers([{"peer_tier": tier} for tier, count in peer_tier_counts.items() for _ in range(count)]),
        "human_judgment_coverage": {
            "registry_pair_count": len(human_registry_pair_keys),
            "judged_candidate_record_count": sum(
                1 for candidate in candidates if candidate.get("human_judgment_status") == "judged"
            ),
            "judged_pair_count": len(judged_pair_keys),
            "unjudged_candidate_record_count": sum(
                1 for candidate in candidates if candidate.get("human_judgment_status") != "judged"
            ),
            "product_peer_eligible_pair_count": sum(
                1
                for key in judged_pair_keys
                if human_judgments.get(key, {}).get("product_peer_eligible") is True
            ),
            "missing_registry_pairs_in_candidates": missing_human_pairs,
            "human_decision_counts_by_candidate_record": dict(sorted(human_decision_counts.items())),
            "human_peer_tier_counts_by_candidate_record": count_peer_tiers(
                [{"peer_tier": tier} for tier, count in human_peer_tier_counts.items() for _ in range(count)]
            ),
        },
        "top_new_candidates": [
            {
                "candidate_id": candidate["candidate_id"],
                "anchor": candidate["anchor_company_name"],
                "peer": candidate["peer_company_name"],
                "peer_tier": candidate.get("peer_tier", ""),
                "peer_tier_source": candidate.get("peer_tier_source", ""),
                "hybrid_score": candidate["hybrid_score"],
                "risk_flags": candidate["risk_flags"],
            }
            for candidate in candidates
            if not candidate["matches_existing_rule_candidate"]
        ][:20],
    }


def cosine_score_matrix(vectorizer: TfidfVectorizer, texts: list[str]) -> np.ndarray:
    """Vectorize texts and return cosine similarity matrix."""
    matrix = vectorizer.fit_transform(texts)
    return cosine_similarity(matrix)


def lsa_score_matrix(texts: list[str]) -> np.ndarray:
    """Build a low-dimensional semantic similarity matrix."""
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    matrix = vectorizer.fit_transform(texts)
    if min(matrix.shape) <= 2:
        return cosine_similarity(matrix)
    n_components = min(64, matrix.shape[0] - 1, matrix.shape[1] - 1)
    if n_components < 2:
        return cosine_similarity(matrix)
    lsa = TruncatedSVD(n_components=n_components, random_state=7)
    projected = normalize(lsa.fit_transform(matrix))
    return cosine_similarity(projected)


def extract_lane_documents(product: dict[str, Any], text: str, local_text_path: str) -> list[dict[str, Any]]:
    """Extract filing snippets around lane-specific terms."""
    business_start = find_business_start(text)
    business_text = text[business_start : business_start + 260_000]
    terms = lane_terms_for_product(product)
    documents = []
    for term in terms:
        matches = find_limited_occurrences(business_text, term, limit=2)
        for index_in_section in matches:
            index = business_start + index_in_section
            documents.append(
                evidence_document(
                    product=product,
                    document_type="filing_lane_term_window",
                    text=short_snippet(text, index),
                    source_id=first_source_id(product),
                    local_text_path=local_text_path,
                    matched_term=term,
                    matched_anchor=anchor_phrase(text, index),
                    match_level="lane_keyword" if term not in GENERIC_BUSINESS_TERMS else "generic_business_context",
                )
            )
        if len(documents) >= 5:
            break
    return documents


def evidence_document(
    *,
    product: dict[str, Any],
    document_type: str,
    text: str,
    source_id: str,
    local_text_path: str,
    matched_term: str,
    matched_anchor: str,
    match_level: str,
) -> dict[str, Any]:
    """Create one product evidence document."""
    doc_id = stable_id("evidence", product["product_id"], document_type, matched_term, text[:48])
    return {
        "evidence_document_id": doc_id,
        "document_type": document_type,
        "product_id": product["product_id"],
        "company_id": product["company_id"],
        "ticker": product["ticker"],
        "company_name": product["company_name"],
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "source_id": source_id,
        "local_text_path": local_text_path,
        "matched_term": matched_term,
        "matched_anchor": matched_anchor,
        "match_level": match_level,
        "text": normalize_search_text(text),
    }


def dedupe_documents(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dedupe evidence documents by normalized text."""
    seen = set()
    deduped = []
    for document in documents:
        key = normalize_search_text(document["text"])[:220]
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(document)
    return deduped


def lane_terms_for_product(product: dict[str, Any]) -> list[str]:
    """Build ordered lane/search terms."""
    terms = []
    terms.extend(LANE_EVIDENCE_TERMS.get(product["product_lane"], []))
    terms.append(product["product_family"])
    terms.extend(product.get("technology_tags", []))
    terms.extend(product.get("deployment_context", []))
    terms.extend(product.get("customer_use_cases", []))
    if product.get("source_backed_status") != "lane_keyword":
        terms.extend(GENERIC_BUSINESS_TERMS)

    normalized = []
    seen = set()
    for term in terms:
        variants = [term, term.replace("_", " ")]
        for variant in variants:
            clean = str(variant).strip()
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                normalized.append(clean)
    return normalized


def find_limited_occurrences(text: str, term: str, *, limit: int) -> list[int]:
    """Find a small number of occurrences for one term."""
    matches = []
    start = 0
    lower_text = text.lower()
    lower_term = term.lower()
    while len(matches) < limit:
        index = lower_text.find(lower_term, start)
        if index == -1:
            break
        matches.append(index)
        start = index + len(lower_term)
    return matches


def find_business_start(text: str) -> int:
    """Find likely business section start."""
    starts = [case_insensitive_find(text, anchor) for anchor in BUSINESS_ANCHORS]
    starts = [start for start in starts if start != -1]
    return min(starts) if starts else 0


def case_insensitive_find(text: str, term: str) -> int:
    """Find term case-insensitively."""
    if not term:
        return -1
    return text.lower().find(term.lower())


def first_local_text_path(product: dict[str, Any]) -> str:
    """Return first evidence local text path."""
    for evidence in product.get("evidence", []):
        if evidence.get("local_text_path"):
            return evidence["local_text_path"]
    return ""


def first_source_id(product: dict[str, Any]) -> str:
    """Return first source id."""
    for source_id in product.get("sources", []):
        if source_id:
            return source_id
    for evidence in product.get("evidence", []):
        if evidence.get("source_id"):
            return evidence["source_id"]
    return ""


def load_cached_text(local_text_path: str, cache: dict[str, str]) -> str:
    """Load local filing text with a small cache."""
    if local_text_path not in cache:
        path = BASE_DIR / local_text_path
        cache[local_text_path] = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""
    return cache[local_text_path]


def product_search_metadata(product: dict[str, Any]) -> str:
    """Build metadata search text for a product."""
    fields = [
        product.get("product_name", ""),
        product.get("product_family", ""),
        product.get("product_lane_label", ""),
        product.get("description", ""),
        " ".join(product.get("technology_tags", [])),
        " ".join(product.get("deployment_context", [])),
        " ".join(product.get("customer_use_cases", [])),
        product.get("icb_subsector_label", ""),
    ]
    return " ".join(fields)


def normalize_search_text(value: str) -> str:
    """Normalize whitespace for search text."""
    return re.sub(r"\s+", " ", value or "").strip()


def jaccard(left: list[str], right: list[str]) -> float:
    """Jaccard overlap over normalized terms."""
    left_set = {normalize_term(term) for term in left if normalize_term(term)}
    right_set = {normalize_term(term) for term in right if normalize_term(term)}
    if not left_set or not right_set:
        return 0.0
    return len(left_set & right_set) / len(left_set | right_set)


def normalize_term(term: str) -> str:
    """Normalize one tag/use-case term."""
    return re.sub(r"[^a-z0-9]+", " ", str(term).lower()).strip()


def lane_compatibility(left: str, right: str) -> float:
    """Score product-lane compatibility."""
    if left == right:
        return 1.0
    if right in RELATED_LANES.get(left, set()) or left in RELATED_LANES.get(right, set()):
        return 0.55
    return 0.0


def market_cap_similarity(left: Any, right: Any) -> float:
    """Score rough market-cap scale similarity."""
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)) or left <= 0 or right <= 0:
        return 0.0
    gap = abs(math.log10(left) - math.log10(right))
    return max(0.0, 1.0 - min(gap / 4.0, 1.0))


def classify_taxonomy_distance(anchor: dict[str, Any], peer: dict[str, Any]) -> str:
    """Classify ICB distance for a candidate pair."""
    if anchor["icb_subsector_code"] == peer["icb_subsector_code"]:
        return "same_subsector"
    if anchor["icb_sector_code"] == peer["icb_sector_code"]:
        return "same_sector_cross_subsector"
    return "cross_sector_product_service_match"


def build_candidate_risk_flags(
    anchor: dict[str, Any],
    peer: dict[str, Any],
    taxonomy_distance: str,
    score_parts: dict[str, Any],
) -> list[str]:
    """Build risk flags for a candidate."""
    flags = []
    if taxonomy_distance != "same_subsector":
        flags.append("cross_taxonomy")
    if score_parts["hybrid_score"] < HIGH_CONFIDENCE_THRESHOLD:
        flags.append("below_auto_keep_threshold")
    for prefix, product in (("anchor", anchor), ("peer", peer)):
        for flag in product.get("risk_flags", []):
            flags.append(f"{prefix}_{flag}")
    if anchor["product_lane"] != peer["product_lane"]:
        flags.append("different_product_lane")
    return sorted(set(flags))


def classify_review_status(score: float, risk_flags: list[str], matches_existing: bool) -> str:
    """Classify review status from score and risk."""
    lane_rule_blocking_flags = {
        "anchor_generic_or_incomplete_product_evidence",
        "peer_generic_or_incomplete_product_evidence",
        "different_product_lane",
    }
    if matches_existing and not any(flag in lane_rule_blocking_flags for flag in risk_flags):
        if score >= REVIEW_THRESHOLD:
            return "existing_rule_supported_by_nlp"
        return "existing_rule_supported_by_source_backed_lane"

    hard_review_flags = {
        "anchor_sec_sic_outside_typical_technology",
        "peer_sec_sic_outside_typical_technology",
        "anchor_generic_or_incomplete_product_evidence",
        "peer_generic_or_incomplete_product_evidence",
        "cross_taxonomy",
    }
    if risk_flags and any(flag in hard_review_flags for flag in risk_flags):
        return "human_review_required"
    if matches_existing and score >= REVIEW_THRESHOLD:
        return "existing_rule_supported_by_nlp"
    if not matches_existing and score >= HIGH_CONFIDENCE_THRESHOLD:
        return "new_high_confidence_review"
    if score >= HIGH_CONFIDENCE_THRESHOLD:
        return "auto_keep_candidate"
    return "human_review_required"


def confidence_label(score: float) -> str:
    """Map score to label."""
    if score >= 0.82:
        return "high"
    if score >= 0.72:
        return "medium_high"
    if score >= 0.58:
        return "medium"
    return "low"


def shared_signal_terms(anchor: dict[str, Any], peer: dict[str, Any]) -> list[str]:
    """Return overlapping metadata signal terms."""
    left = {
        normalize_term(term): term
        for term in anchor.get("technology_tags", []) + anchor.get("deployment_context", []) + anchor.get("customer_use_cases", [])
    }
    right = {
        normalize_term(term): term
        for term in peer.get("technology_tags", []) + peer.get("deployment_context", []) + peer.get("customer_use_cases", [])
    }
    shared = [left[key] for key in sorted(left.keys() & right.keys())]
    if anchor["product_lane"] == peer["product_lane"]:
        shared.insert(0, anchor["product_lane_label"])
    return shared[:12]


def build_product_description(product: dict[str, Any], evidence: dict[str, Any]) -> str:
    """Build a standardized product/service description for pipeline search."""
    lane_label = product.get("product_lane_label", product.get("product_name", "product/service"))
    company_name = product.get("company_name", "")
    tags = readable_list(product.get("technology_tags", [])[:4])
    use_cases = readable_list(product.get("customer_use_cases", [])[:3])
    matched_term = evidence.get("matched_term", "")
    snippet = evidence.get("snippet", "")

    sentence = f"{company_name}'s mapped product/service is {lane_label}."
    if tags:
        sentence += f" Key technology signals include {tags}."
    if use_cases:
        sentence += f" Relevant use cases include {use_cases}."
    if matched_term:
        sentence += f" SEC evidence matched the term '{matched_term}'."
    if snippet:
        sentence += f" Evidence context: {trim_sentence(snippet, 34)}"
    return sentence


def build_comparison_basis(
    *,
    anchor: dict[str, Any],
    peer: dict[str, Any],
    anchor_description: str,
    peer_description: str,
    shared_terms: list[str],
    score_parts: dict[str, Any],
    taxonomy_distance: str,
) -> str:
    """Build a standardized explanation of why two products/services are comparable."""
    basis = (
        f"Compare {anchor['company_name']} and {peer['company_name']} at the product/service level: "
        f"{anchor['product_name']} versus {peer['product_name']}."
    )
    if anchor["product_lane"] == peer["product_lane"]:
        basis += f" Both map to {anchor['product_lane_label']}."
    else:
        basis += (
            f" The product lanes differ ({anchor['product_lane_label']} vs {peer['product_lane_label']}), "
            "so this is an adjacent-product comparison."
        )
    if shared_terms:
        basis += f" Shared signals include {readable_list(shared_terms[:8])}."
    basis += (
        f" Hybrid NLP score is {score_parts['hybrid_score']} and ICB distance is {taxonomy_distance}. "
        "A keep decision should be based on product/service similarity even if the companies differ at the overall business level."
    )
    return basis


def readable_list(values: list[str]) -> str:
    """Return a compact readable list."""
    cleaned = [str(value).replace("_", " ") for value in values if str(value).strip()]
    return ", ".join(cleaned)


def trim_sentence(text: str, max_words: int) -> str:
    """Trim text to a readable sentence fragment."""
    words = re.sub(r"\s+", " ", text).strip().split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + "..."


def build_candidate_rationale(
    anchor: dict[str, Any],
    peer: dict[str, Any],
    score_parts: dict[str, Any],
    taxonomy_distance: str,
    matches_existing: bool,
    shared_terms: list[str],
) -> list[str]:
    """Build concise rationale for the NLP candidate."""
    rationale = [
        f"Hybrid NLP score is {score_parts['hybrid_score']} using TF-IDF, char ngrams, LSA semantic similarity, tags, lane compatibility, and market-cap scale.",
        f"ICB distance is {taxonomy_distance}.",
    ]
    if shared_terms:
        rationale.append("Shared signals: " + ", ".join(shared_terms[:8]) + ".")
    if matches_existing:
        rationale.append("This pair already exists in the rule-based source-backed comparable set.")
    else:
        rationale.append("This is newly discovered by NLP retrieval and should be reviewed before inclusion.")
    if anchor["product_lane"] != peer["product_lane"]:
        rationale.append("Product lanes differ, so this is at most an adjacent comparable unless analyst review says otherwise.")
    return rationale


def compact_evidence(evidence: dict[str, Any], role: str) -> dict[str, Any]:
    """Compact evidence object for candidate output."""
    if not evidence:
        return {}
    return {
        "source_id": evidence.get("source_id", ""),
        "local_text_path": evidence.get("local_text_path", ""),
        "evidence_role": role,
        "matched_term": evidence.get("matched_term", ""),
        "matched_anchor": evidence.get("matched_anchor", ""),
        "match_level": evidence.get("match_level", ""),
        "snippet": evidence.get("text", evidence.get("snippet", "")),
    }


def review_priority(candidate: dict[str, Any]) -> str:
    """Determine review priority."""
    if any("sec_sic_outside_typical_technology" in flag for flag in candidate["risk_flags"]):
        return "high"
    if candidate["review_status"] == "new_high_confidence_review":
        return "medium"
    return "medium" if candidate["hybrid_score"] >= REVIEW_THRESHOLD else "low"


def review_reason(candidate: dict[str, Any]) -> str:
    """Build review reason."""
    if candidate["review_status"] == "new_high_confidence_review":
        return "NLP found a high-confidence comparable candidate that is not in the rule-based comparable set."
    if candidate["risk_flags"]:
        return "Candidate requires review because of risk flags: " + ", ".join(candidate["risk_flags"]) + "."
    return "Candidate requires human review due to moderate NLP confidence."


def has_non_technology_sic_hint(profile: dict[str, Any]) -> bool:
    """Flag SEC SIC descriptions that warrant industry-classification review."""
    sec = profile.get("sec", {})
    sic = str(sec.get("sic", ""))
    sic_description = sec.get("sic_description", "")
    if sic in NON_TECH_SIC_HINTS:
        return True
    return bool(sic_description and not TECH_SIC_DESCRIPTION_PATTERN.search(sic_description))


def anchor_phrase(text: str, index: int, *, max_chars: int = 140) -> str:
    """Return compact anchor around an index."""
    start = max(0, index - 35)
    end = min(len(text), index + max_chars)
    phrase = re.sub(r"\s+", " ", text[start:end]).strip()
    return phrase[:max_chars].strip()


def short_snippet(text: str, index: int, *, max_words: int = 34) -> str:
    """Return compact snippet around an index."""
    start = max(0, index - 140)
    end = min(len(text), index + 340)
    words = re.sub(r"\s+", " ", text[start:end]).strip().split()
    return " ".join(words[:max_words])


def write_augmented_app_payload(payload: dict[str, Any]) -> None:
    """Add NLP discovery summary to the semiconductor app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["nlp_comparable_discovery"] = {
        "discovery_id": payload["discovery_id"],
        "summary": payload["summary"],
        "outputs": {
            "discovery_payload": str(NLP_DISCOVERY_PATH.relative_to(BASE_DIR)),
            "revenue_context": str(REVENUE_CONTEXT_PATH.relative_to(BASE_DIR)),
            "revenue_product_map": (
                str(REVENUE_PRODUCT_MAP_PATH.relative_to(BASE_DIR))
                if REVENUE_PRODUCT_MAP_PATH.exists()
                else ""
            ),
            "evidence_index": str(NLP_EVIDENCE_INDEX_PATH.relative_to(BASE_DIR)),
            "candidates": str(NLP_CANDIDATES_PATH.relative_to(BASE_DIR)),
            "review_queue": str(NLP_REVIEW_QUEUE_PATH.relative_to(BASE_DIR)),
            "review_decisions_csv": str(NLP_REVIEW_DECISIONS_CSV_PATH.relative_to(BASE_DIR)),
            "review_decisions_json": str(NLP_REVIEW_DECISIONS_JSON_PATH.relative_to(BASE_DIR)),
            "human_judgment_registry": (
                str(HUMAN_JUDGMENT_REGISTRY_JSON_PATH.relative_to(BASE_DIR))
                if HUMAN_JUDGMENT_REGISTRY_JSON_PATH.exists()
                else ""
            ),
            "human_validated_comparable_map": (
                str(HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH.relative_to(BASE_DIR))
                if HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH.exists()
                else ""
            ),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def stable_id(*parts: str) -> str:
    """Build stable id."""
    raw = "_".join(str(part) for part in parts if str(part).strip())
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw.lower()).strip("_")
    return re.sub(r"_+", "_", cleaned)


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


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K, help="Peer candidates retained per primary anchor product.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_nlp_comparable_discovery(top_k=args.top_k)
    print("Semiconductor NLP comparable discovery written.")
    print("Product count:", payload["summary"]["product_count"])
    print("Evidence document count:", payload["summary"]["evidence_document_count"])
    print("Candidate count:", payload["summary"]["candidate_count"])
    print("New candidate count:", payload["summary"]["new_candidate_count"])
    print("Review queue count:", payload["summary"]["review_queue_count"])
    print("Output:", str(NLP_DISCOVERY_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
