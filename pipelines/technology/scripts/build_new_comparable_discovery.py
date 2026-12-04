"""Discover missing cross-company product comparables from the canonical registry."""

from __future__ import annotations

import argparse
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import normalize

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    CONTINUOUS_OUTPUT_DIR,
    SERVING_DB_PATH,
    connect_read_only,
    jaccard,
    normalize_text,
    read_csv,
    safe_float,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)


OUTPUT_FIELDS = [
    "match_id",
    "review_id",
    "candidate_origin",
    "ticker",
    "anchor_product_id",
    "anchor_product",
    "anchor_entity_class",
    "peer_ticker",
    "peer_product_id",
    "peer_product",
    "peer_entity_class",
    "retrieval_score",
    "word_similarity",
    "char_similarity",
    "token_jaccard",
    "same_subsector",
    "cross_icb",
    "baseline_tier",
    "retrieval_confidence",
    "promotion_status",
    "discovery_reason",
    "anchor_evidence_url",
    "peer_evidence_url",
    "human_decision",
    "human_tier",
    "human_note",
    "human_evidence_url",
    "reviewed_at",
]

DISCOVERY_NOISE = re.compile(
    r"^(these\b|other\b|segment$|social$|tax$|saas$|out of scope)|"
    r"\b(general review|manual lane|offerings)$|"
    r"\b(partner solutions?|expansive portfolio)\b|"
    r"\b(?:compliant|certified|compatible)\b",
    re.I,
)

TECHNICAL_PRODUCT_TERMS = {
    "accelerator", "adapter", "amplifier", "antenna", "asic", "camera", "chip", "chipset",
    "connector", "controller", "cpu", "device", "drive", "equipment", "fpga", "gpu", "ic",
    "inverter", "laser", "memory", "module", "processor", "sensor", "server", "ssd", "switch",
    "system", "tool", "transceiver",
}

NON_PRODUCT_TECHNICAL_LABELS = {
    "co2", "covid 19", "eal5", "fido2", "i2c", "ip67", "m2m", "pam4", "u2f", "v2x",
}


def build_new_comparable_discovery(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
    neighbors: int = 30,
    max_per_product: int = 5,
    minimum_score: float = 0.46,
    global_limit: int = 20000,
) -> dict[str, Any]:
    """Generate review-only candidates that are absent from the existing product-match graph."""
    verified_registry_path = output_dir / "canonical_product_registry_verified.csv"
    registry_path = verified_registry_path if verified_registry_path.exists() else output_dir / "canonical_product_registry.csv"
    registry = [
        row
        for row in read_csv(registry_path)
        if row.get("active_status") == "active"
        and row.get("entity_class") in {"specific_product", "named_product_line"}
        and row.get("canonical_name")
        and discovery_product_is_eligible(row)
    ]
    if len(registry) < 2:
        raise RuntimeError("Canonical product registry is missing or too small for comparable discovery.")
    company_meta, existing_pairs = load_context(db_path)
    prior_reviews = {
        row["match_id"]: row
        for row in read_csv(output_dir / "new_comparable_discovery_candidates.csv")
        if row.get("match_id")
    }
    texts = [f"{row['canonical_name']} {row.get('description') or ''}".strip() for row in registry]
    word_vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        max_features=70000,
    )
    char_vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        sublinear_tf=True,
        min_df=1,
        max_features=60000,
    )
    word_matrix = normalize(word_vectorizer.fit_transform(texts))
    char_matrix = normalize(char_vectorizer.fit_transform(texts))
    combined = normalize(hstack([word_matrix * math.sqrt(0.58), char_matrix * math.sqrt(0.42)]).tocsr())
    neighbor_count = min(max(neighbors, max_per_product + 1), len(registry))
    model = NearestNeighbors(metric="cosine", algorithm="brute", n_neighbors=neighbor_count, n_jobs=-1)
    model.fit(combined)
    distances, indices = model.kneighbors(combined, return_distance=True)

    candidates_by_pair: dict[str, dict[str, Any]] = {}
    for anchor_index, (neighbor_distances, neighbor_indices) in enumerate(zip(distances, indices)):
        anchor = registry[anchor_index]
        kept_for_anchor = 0
        for distance, peer_index in zip(neighbor_distances, neighbor_indices):
            if int(peer_index) == anchor_index:
                continue
            peer = registry[int(peer_index)]
            if anchor["ticker"] == peer["ticker"]:
                continue
            exact_pair_key = endpoint_pair_key(anchor["ticker"], anchor["canonical_name"], peer["ticker"], peer["canonical_name"])
            if exact_pair_key in existing_pairs:
                continue
            retrieval_score = 1.0 - float(distance)
            if retrieval_score < minimum_score:
                continue
            left, right = canonical_endpoints(anchor, peer)
            pair_id = stable_id("new_cmp", left["product_id"], right["product_id"])
            review_id = stable_id("new_cmp_review", pair_id)
            prior_review = prior_reviews.get(pair_id, {})
            word_similarity = float(word_matrix[anchor_index].multiply(word_matrix[int(peer_index)]).sum())
            char_similarity = float(char_matrix[anchor_index].multiply(char_matrix[int(peer_index)]).sum())
            anchor_subsector = str(company_meta.get(left["ticker"], {}).get("primary_subsector_code") or "")
            peer_subsector = str(company_meta.get(right["ticker"], {}).get("primary_subsector_code") or "")
            same_subsector = bool(anchor_subsector and anchor_subsector == peer_subsector)
            token_similarity = jaccard(left["canonical_name"], right["canonical_name"])
            confidence = min(
                0.97,
                0.65 * retrieval_score
                + 0.15 * token_similarity
                + 0.10 * same_subsector
                + 0.05 * safe_float(left.get("registry_confidence"))
                + 0.05 * safe_float(right.get("registry_confidence")),
            )
            tier = retrieval_tier(retrieval_score, same_subsector)
            row = {
                "match_id": pair_id,
                "review_id": review_id,
                "candidate_origin": "hybrid_registry_discovery_v2",
                "ticker": left["ticker"],
                "anchor_product_id": left["product_id"],
                "anchor_product": left["canonical_name"],
                "anchor_entity_class": left["entity_class"],
                "peer_ticker": right["ticker"],
                "peer_product_id": right["product_id"],
                "peer_product": right["canonical_name"],
                "peer_entity_class": right["entity_class"],
                "retrieval_score": f"{retrieval_score:.4f}",
                "word_similarity": f"{word_similarity:.4f}",
                "char_similarity": f"{char_similarity:.4f}",
                "token_jaccard": f"{token_similarity:.4f}",
                "same_subsector": str(same_subsector).lower(),
                "cross_icb": str(bool(anchor_subsector and peer_subsector and anchor_subsector != peer_subsector)).lower(),
                "baseline_tier": tier,
                "retrieval_confidence": f"{confidence:.4f}",
                "promotion_status": "review_required",
                "discovery_reason": "missing_exact_product_pair_found_by_word_char_hybrid_nearest_neighbors",
                "anchor_evidence_url": left.get("company_product_evidence_url", ""),
                "peer_evidence_url": right.get("company_product_evidence_url", ""),
                "human_decision": prior_review.get("human_decision", ""),
                "human_tier": prior_review.get("human_tier", ""),
                "human_note": prior_review.get("human_note", ""),
                "human_evidence_url": prior_review.get("human_evidence_url", ""),
                "reviewed_at": prior_review.get("reviewed_at", ""),
            }
            previous = candidates_by_pair.get(pair_id)
            if previous is None or retrieval_score > safe_float(previous.get("retrieval_score")):
                candidates_by_pair[pair_id] = row
            kept_for_anchor += 1
            if kept_for_anchor >= max_per_product:
                break

    candidates = sorted(
        candidates_by_pair.values(),
        key=lambda row: (-safe_float(row["retrieval_confidence"]), -safe_float(row["retrieval_score"]), row["ticker"], row["peer_ticker"]),
    )[:global_limit]
    write_csv(output_dir / "new_comparable_discovery_candidates.csv", candidates, OUTPUT_FIELDS)
    summary = {
        "status": "generated_shadow_review_only",
        "generated_at": utc_now(),
        "eligible_canonical_product_count": len(registry),
        "new_candidate_count": len(candidates),
        "company_count": len({row["ticker"] for row in candidates} | {row["peer_ticker"] for row in candidates}),
        "same_subsector_count": sum(row["same_subsector"] == "true" for row in candidates),
        "cross_icb_count": sum(row["cross_icb"] == "true" for row in candidates),
        "tier_counts": dict(Counter(row["baseline_tier"] for row in candidates)),
        "minimum_score": minimum_score,
        "promotion_policy": "All graph-expansion candidates require review or later calibrated evidence. None are served automatically.",
        "production_database_mutated": False,
    }
    write_json(output_dir / "new_comparable_discovery_summary.json", summary)
    return summary


def load_context(db_path: Path) -> tuple[dict[str, dict[str, Any]], set[str]]:
    with connect_read_only(db_path) as connection:
        company_rows = [dict(row) for row in connection.execute("SELECT ticker,primary_subsector_code FROM companies").fetchall()]
        match_rows = [dict(row) for row in connection.execute("SELECT ticker,anchor_product,peer_ticker,peer_product FROM product_matches").fetchall()]
    existing_pairs = {
        endpoint_pair_key(row["ticker"], row["anchor_product"], row["peer_ticker"], row["peer_product"])
        for row in match_rows
    }
    return {row["ticker"]: row for row in company_rows}, existing_pairs


def endpoint_pair_key(ticker: str, product: str, peer_ticker: str, peer_product: str) -> str:
    endpoints = sorted([(ticker, normalize_text(product)), (peer_ticker, normalize_text(peer_product))])
    return "||".join(f"{left}|{right}" for left, right in endpoints)


def canonical_endpoints(left: dict[str, str], right: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    return tuple(sorted([left, right], key=lambda row: (row["ticker"], row["product_id"])))  # type: ignore[return-value]


def retrieval_tier(score: float, same_subsector: bool) -> str:
    if score >= 0.86 and same_subsector:
        return "partial_peer"
    if score >= 0.72:
        return "adjacent_ecosystem"
    return "broad_reference"


def discovery_product_is_eligible(row: dict[str, str]) -> bool:
    """Exclude taxonomy placeholders and synthetic lane labels from graph expansion."""
    name = str(row.get("canonical_name") or "").strip()
    normalized = normalize_text(name)
    description = str(row.get("description") or "")
    if not normalized or len(name) > 100 or DISCOVERY_NOISE.search(normalized):
        return False
    if normalized in NON_PRODUCT_TECHNICAL_LABELS or normalized.split()[0] in {"many", "this", "these"}:
        return False
    if normalized.split()[0] in {"common", "generic", "standard"} and set(normalized.split()) & TECHNICAL_PRODUCT_TERMS:
        return False
    if re.search(r"\b(out of scope|manual lane|review placeholder|not a product)\b", description, re.I):
        return False
    tokens = set(normalized.split())
    has_model_shape = bool(
        re.search(r"\b[A-Z]{2,}[A-Z0-9-]*\d[A-Z0-9-]*\b", name)
        or re.search(r"\b[A-Z][A-Za-z]+[- ]?[A-Z]*\d{2,}\w*\b", name)
    )
    if row.get("entity_class") == "specific_product":
        return True
    if len(tokens) == 1 and not has_model_shape:
        return False
    return has_model_shape or bool(tokens & TECHNICAL_PRODUCT_TERMS)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    parser.add_argument("--neighbors", type=int, default=30)
    parser.add_argument("--max-per-product", type=int, default=5)
    parser.add_argument("--minimum-score", type=float, default=0.46)
    parser.add_argument("--global-limit", type=int, default=20000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_new_comparable_discovery(
        output_dir=args.output_dir,
        db_path=args.db_path,
        neighbors=args.neighbors,
        max_per_product=args.max_per_product,
        minimum_score=args.minimum_score,
        global_limit=args.global_limit,
    )
    print("New comparable discovery generated in shadow mode.")
    print(summary)


if __name__ == "__main__":
    main()
