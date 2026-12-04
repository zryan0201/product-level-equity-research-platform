"""Build an app-ready payload from the current pipeline outputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import (
    APP_PAYLOAD_PATH,
    CIENA_CLASSIFICATION_PATH,
    CIENA_MASTER_PATH,
    CIENA_ROUTING_PATH,
    CIENA_SOURCE_INVENTORY_PATH,
    COMPARISONS_PATH,
    PEER_PUBLIC_COMPANY_AUDIT_PATH,
    PEER_RECORDS_PATH,
    PEER_SOURCE_INVENTORY_PATH,
    PIPELINE_PATH,
)
from scripts.schemas import APP_DASHBOARD_SCHEMA, validate_record
from scripts.research_integrity import validate_research_links
from scripts.utils_io import load_json, write_json

SOURCE_SCOPES = {
    "anchor": "anchor",
    "peer": "peer",
}


def build_app_payload(
    *,
    anchor_master_path: str | Path = CIENA_MASTER_PATH,
    anchor_classification_path: str | Path = CIENA_CLASSIFICATION_PATH,
    anchor_routing_path: str | Path = CIENA_ROUTING_PATH,
    anchor_source_inventory_path: str | Path = CIENA_SOURCE_INVENTORY_PATH,
    peer_records_path: str | Path = PEER_RECORDS_PATH,
    peer_source_inventory_path: str | Path = PEER_SOURCE_INVENTORY_PATH,
    public_company_audit_path: str | Path = PEER_PUBLIC_COMPANY_AUDIT_PATH,
    comparisons_path: str | Path = COMPARISONS_PATH,
    pipeline_path: str | Path = PIPELINE_PATH,
    output_path: str | Path = APP_PAYLOAD_PATH,
) -> dict[str, Any]:
    """Aggregate current pipeline outputs into one app-ready payload."""
    anchor = load_json(anchor_master_path)
    classification = load_json(anchor_classification_path)
    routing = load_json(anchor_routing_path)
    anchor_sources = load_json(anchor_source_inventory_path)
    peer_records = load_json(peer_records_path)
    peer_sources = load_json(peer_source_inventory_path)
    public_company_audit = load_json(public_company_audit_path)
    comparisons = load_json(comparisons_path)
    pipeline = load_json(pipeline_path)

    validate_research_links(anchor, peer_records, comparisons, anchor_sources, peer_sources)
    if comparisons != pipeline["comparison_records"]:
        raise ValueError("Comparison file and ranked pipeline belong to different builds. Rebuild the pipeline.")
    source_lookup = build_source_lookup(anchor_sources, peer_sources)
    segment_lookup = {segment["segment_id"]: segment for segment in anchor["segments"]}
    product_lookup = {product["product_id"]: product for product in anchor["products"]}
    comparisons_by_anchor_product = group_by(comparisons, "anchor_product_id")
    comparisons_by_peer_company = group_by(comparisons, "peer_company_id")

    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "payload_version": "1.0",
        "app_kind": "company_comparison_dashboard",
        "anchor_company_id": anchor["company_id"],
        "anchor_company_name": anchor["name"],
        "company_snapshot": build_company_snapshot(
            anchor=anchor,
            classification=classification,
            routing=routing,
            source_lookup=source_lookup,
            segment_lookup=segment_lookup,
            comparisons_by_anchor_product=comparisons_by_anchor_product,
        ),
        "peer_universe": build_peer_universe(
            peer_records=peer_records,
            ranked_companies=pipeline.get("ranked_comparable_companies", []),
            public_company_audit=public_company_audit,
            comparisons_by_peer_company=comparisons_by_peer_company,
            source_lookup=source_lookup,
        ),
        "comparison_hub": build_comparison_hub(
            comparisons=comparisons,
            anchor=anchor,
            product_lookup=product_lookup,
            segment_lookup=segment_lookup,
            source_lookup=source_lookup,
        ),
        "review_queue": build_review_queue(
            comparisons=comparisons,
            anchor=anchor,
            product_lookup=product_lookup,
            source_lookup=source_lookup,
        ),
        "source_index": build_source_index(source_lookup),
        "methodology": build_methodology(pipeline),
    }
    validate_record(payload, APP_DASHBOARD_SCHEMA, schema_name="app_dashboard_payload")
    write_json(output_path, payload)
    return payload


def build_company_snapshot(
    *,
    anchor: dict[str, Any],
    classification: dict[str, Any],
    routing: dict[str, Any],
    source_lookup: dict[str, dict[str, Any]],
    segment_lookup: dict[str, dict[str, Any]],
    comparisons_by_anchor_product: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Build the app-friendly anchor-company section."""
    products = []
    for product in anchor["products"]:
        product_matches = sorted(
            comparisons_by_anchor_product.get(product["product_id"], []),
            key=lambda item: (item["overall_relevance_score"], item["confidence_score"]),
            reverse=True,
        )
        segment = segment_lookup.get(product["segment_id"], {})
        products.append(
            {
                "product_id": product["product_id"],
                "product_name": product["product_name"],
                "product_family": product["product_family"],
                "segment_id": product["segment_id"],
                "segment_name": segment.get("segment_name", ""),
                "description": product["description"],
                "technology_tags": product["technology_tags"],
                "deployment_context": product["deployment_context"],
                "customer_use_cases": product["customer_use_cases"],
                "importance_note": product["importance_note"],
                "top_match_count": len(product_matches),
                "top_matches": [
                    build_match_chip(item) for item in product_matches[:3]
                ],
                "sources": resolve_sources(product["sources"], source_lookup),
            }
        )

    segments = []
    for segment in anchor["segments"]:
        segment_products = [product for product in products if product["segment_id"] == segment["segment_id"]]
        segments.append(
            {
                "segment_id": segment["segment_id"],
                "segment_name": segment["segment_name"],
                "description": segment["description"],
                "revenue": segment["revenue"],
                "revenue_percent": segment["revenue_percent"],
                "product_count": len(segment_products),
                "products": [
                    {
                        "product_id": product["product_id"],
                        "product_name": product["product_name"],
                        "top_match_count": product["top_match_count"],
                    }
                    for product in segment_products
                ],
                "sources": resolve_sources(segment["sources"], source_lookup),
            }
        )

    official_classifications = classification.get("official_classifications", [])
    primary_classification = next(
        (entry for entry in official_classifications if entry.get("is_primary")),
        official_classifications[0] if official_classifications else {},
    )

    return {
        "company_id": anchor["company_id"],
        "name": anchor["name"],
        "ticker": anchor["ticker"],
        "description": anchor["description"],
        "official_classification": primary_classification,
        "internal_profile": classification.get("internal_profile", {}),
        "routing_decision": routing,
        "segment_count": len(segments),
        "product_count": len(products),
        "segments": segments,
        "products": products,
        "sources": resolve_sources(anchor["sources"], source_lookup),
    }


def build_peer_universe(
    *,
    peer_records: list[dict[str, Any]],
    ranked_companies: list[dict[str, Any]],
    public_company_audit: dict[str, Any],
    comparisons_by_peer_company: dict[str, list[dict[str, Any]]],
    source_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the peer-universe section for the app."""
    ranking_lookup = {item["peer_company_id"]: item for item in ranked_companies}
    eligible_cards = []
    for record in peer_records:
        peer_company = record["peer_company"]
        peer_id = peer_company["company_id"]
        company_matches = sorted(
            comparisons_by_peer_company.get(peer_id, []),
            key=lambda item: (item["overall_relevance_score"], item["confidence_score"]),
            reverse=True,
        )
        ranking = ranking_lookup.get(peer_id, {})
        eligible_cards.append(
            {
                "peer_company_id": peer_id,
                "name": peer_company["name"],
                "ticker": peer_company["ticker"],
                "exchange": peer_company.get("exchange", ""),
                "description": peer_company["description"],
                "primary_market_focus": peer_company.get("primary_market_focus", []),
                "company_status": peer_company.get("company_status", ""),
                "matched_product_count": ranking.get("matched_product_count", len(company_matches)),
                "peer_rank_score": ranking.get("peer_rank_score"),
                "average_confidence_score": ranking.get("average_confidence_score"),
                "top_matches": [build_match_chip(item) for item in company_matches[:3]],
                "products": [
                    {
                        "product_id": product["product_id"],
                        "product_name": product["product_name"],
                        "product_family": product["product_family"],
                        "technology_tags": product["technology_tags"],
                        "deployment_context": product["deployment_context"],
                    }
                    for product in record.get("products", [])
                ],
                "sources": resolve_sources(peer_company.get("sources", []), source_lookup),
                "public_company_verification": peer_company.get("public_company_verification", {}),
            }
        )

    excluded_cards = []
    for record in public_company_audit.get("excluded_companies", []):
        excluded_cards.append(
            {
                "peer_company_id": record.get("company_id", ""),
                "name": record.get("name", ""),
                "ticker": record.get("ticker", ""),
                "exchange": record.get("exchange", ""),
                "company_status": record.get("company_status", ""),
                "exclusion_reasons": record.get("exclusion_reasons", []),
                "public_company_verification": record.get("public_company_verification", {}),
            }
        )

    return {
        "verification_enabled": bool(public_company_audit.get("verification_enabled", False)),
        "comparable_universe_rule": public_company_audit.get("comparable_universe_rule", ""),
        "eligible_company_count": len(eligible_cards),
        "excluded_company_count": len(excluded_cards),
        "ranked_companies": ranked_companies,
        "eligible_companies": eligible_cards,
        "excluded_companies": excluded_cards,
    }


def build_comparison_hub(
    *,
    comparisons: list[dict[str, Any]],
    anchor: dict[str, Any],
    product_lookup: dict[str, dict[str, Any]],
    segment_lookup: dict[str, dict[str, Any]],
    source_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the comparison section that the app can render directly."""
    sorted_comparisons = sorted(
        comparisons,
        key=lambda item: (item["overall_relevance_score"], item["confidence_score"]),
        reverse=True,
    )
    status_counts = dict(Counter(item["status"] for item in comparisons))
    confidence_counts = dict(Counter(item["confidence_label"] for item in comparisons))
    match_type_counts = dict(Counter(item["match_type"] for item in comparisons))

    grouped_cards = []
    grouped = group_by(comparisons, "anchor_product_id")
    for anchor_product in anchor["products"]:
        matches = sorted(
            grouped.get(anchor_product["product_id"], []),
            key=lambda item: (item["overall_relevance_score"], item["confidence_score"]),
            reverse=True,
        )
        segment = segment_lookup.get(anchor_product["segment_id"], {})
        grouped_cards.append(
            {
                "anchor_product_id": anchor_product["product_id"],
                "anchor_product_name": anchor_product["product_name"],
                "segment_name": segment.get("segment_name", ""),
                "match_count": len(matches),
                "top_matches": [enrich_comparison(item, source_lookup) for item in matches[:3]],
            }
        )

    return {
        "comparison_count": len(comparisons),
        "status_counts": status_counts,
        "confidence_counts": confidence_counts,
        "match_type_counts": match_type_counts,
        "top_comparisons": [enrich_comparison(item, source_lookup) for item in sorted_comparisons[:10]],
        "by_anchor_product": grouped_cards,
    }


def build_review_queue(
    *,
    comparisons: list[dict[str, Any]],
    anchor: dict[str, Any],
    product_lookup: dict[str, dict[str, Any]],
    source_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Split comparisons into front-end review queues."""
    candidates = []
    needs_review = []
    anchor_name_lookup = {product["product_id"]: product["product_name"] for product in anchor["products"]}
    for comparison in sorted(
        comparisons,
        key=lambda item: (item["status"], item["overall_relevance_score"], item["confidence_score"]),
        reverse=True,
    ):
        card = {
            "comparison_id": comparison["comparison_id"],
            "status": comparison["status"],
            "confidence_label": comparison["confidence_label"],
            "confidence_score": comparison["confidence_score"],
            "anchor_product_id": comparison["anchor_product_id"],
            "anchor_product_name": anchor_name_lookup.get(comparison["anchor_product_id"], ""),
            "peer_company_id": comparison["peer_company_id"],
            "peer_product_id": comparison["peer_product_id"],
            "match_type": comparison["match_type"],
            "overall_relevance_score": comparison["overall_relevance_score"],
            "rationale": comparison["rationale"],
            "analyst_note": comparison["analyst_note"],
            "evidence": enrich_evidence(comparison.get("evidence", []), source_lookup),
        }
        if comparison["status"] == "candidate_for_review":
            candidates.append(card)
        else:
            needs_review.append(card)

    return {
        "candidate_for_review_count": len(candidates),
        "needs_review_count": len(needs_review),
        "candidate_for_review": candidates,
        "needs_review": needs_review,
    }


def build_source_index(source_lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Build a normalized source catalog for the app."""
    return [
        {
            "source_id": source_id,
            "scope": source["scope"],
            "title": source["title"],
            "type": source["type"],
            "url": source["url"],
            "date": source["date"],
            "notes": source["notes"],
        }
        for source_id, source in sorted(source_lookup.items())
    ]


def build_methodology(pipeline: dict[str, Any]) -> dict[str, Any]:
    """Expose methodology notes directly for the app/help panel."""
    return {
        "goal": pipeline.get("goal", ""),
        "status": pipeline.get("status", ""),
        "what_is_complete": pipeline.get("what_is_complete", []),
        "what_still_requires_human_review": pipeline.get("what_still_requires_human_review", []),
        "revenue_model": pipeline.get("revenue_model", {}),
        "ranking_method": pipeline.get("ranking_method", {}),
        "available_views": [
            "company_overview",
            "segments_and_products",
            "peer_universe",
            "top_comparisons",
            "review_queue",
            "source_evidence",
        ],
    }


def build_source_lookup(
    anchor_sources: list[dict[str, Any]],
    peer_sources: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Merge anchor and peer source inventories into one lookup."""
    source_lookup = {}
    for source in anchor_sources:
        source_lookup[source["source_id"]] = normalize_source_record(source, scope=SOURCE_SCOPES["anchor"])
    for source in peer_sources:
        source_lookup[source["source_id"]] = normalize_source_record(source, scope=SOURCE_SCOPES["peer"])
    return source_lookup


def normalize_source_record(source: dict[str, Any], *, scope: str) -> dict[str, Any]:
    """Normalize a source-inventory entry for UI use."""
    return {
        "source_id": source.get("source_id", ""),
        "scope": scope,
        "title": source.get("title", ""),
        "type": source.get("type", ""),
        "url": source.get("url", ""),
        "date": source.get("date", ""),
        "notes": source.get("notes", ""),
        "fetch_status": source.get("fetch_status", "unknown"),
    }


def resolve_sources(source_ids: list[str], source_lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve source IDs into display-ready source cards."""
    resolved = []
    for source_id in source_ids:
        source = source_lookup.get(source_id)
        if source is None:
            resolved.append(
                {
                    "source_id": source_id,
                    "scope": "",
                    "title": "",
                    "type": "",
                    "url": "",
                    "date": "",
                    "notes": "",
                }
            )
            continue
        resolved.append(source)
    return resolved


def enrich_evidence(
    evidence_items: list[dict[str, str]],
    source_lookup: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach source metadata to evidence snippets."""
    enriched = []
    for item in evidence_items:
        source_id = item.get("source_id", "")
        source = source_lookup.get(source_id, {})
        enriched.append(
            {
                "source_id": source_id,
                "claim": item.get("claim", ""),
                "claim_kind": item.get("claim_kind", "product_description_summary"),
                "source_title": source.get("title", ""),
                "source_url": source.get("url", ""),
                "source_type": source.get("type", ""),
                "source_scope": source.get("scope", ""),
                "source_fetch_status": source.get("fetch_status", "unknown"),
            }
        )
    return enriched


def enrich_comparison(
    comparison: dict[str, Any],
    source_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build a UI-ready comparison card."""
    return {
        "comparison_id": comparison["comparison_id"],
        "status": comparison["status"],
        "match_type": comparison["match_type"],
        "confidence_label": comparison["confidence_label"],
        "confidence_score": comparison["confidence_score"],
        "overall_relevance_score": comparison["overall_relevance_score"],
        "anchor_product_id": comparison["anchor_product_id"],
        "peer_company_id": comparison["peer_company_id"],
        "peer_product_id": comparison["peer_product_id"],
        "rationale": comparison["rationale"],
        "analyst_note": comparison["analyst_note"],
        **{key: value for key, value in comparison.items() if "revenue" in key},
        "evidence": enrich_evidence(comparison.get("evidence", []), source_lookup),
    }


def build_match_chip(comparison: dict[str, Any]) -> dict[str, Any]:
    """Build a compact match reference for summary cards."""
    return {
        "comparison_id": comparison["comparison_id"],
        "peer_company_id": comparison["peer_company_id"],
        "peer_product_id": comparison["peer_product_id"],
        "status": comparison["status"],
        "confidence_label": comparison["confidence_label"],
        "confidence_score": comparison["confidence_score"],
        "overall_relevance_score": comparison["overall_relevance_score"],
    }


def group_by(items: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    """Group records by one string field."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[str(item.get(key, ""))].append(item)
    return grouped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-path",
        default=str(APP_PAYLOAD_PATH),
        help="Optional destination path for the app-ready payload JSON.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_app_payload(output_path=args.output_path)
    print("Wrote app-ready payload:")
    print("-", Path(args.output_path))
    print("Anchor company:", payload["anchor_company_name"])
    print("Eligible peer count:", payload["peer_universe"]["eligible_company_count"])
    print("Comparison count:", payload["comparison_hub"]["comparison_count"])


__all__ = [
    "build_app_payload",
]


if __name__ == "__main__":
    main()
