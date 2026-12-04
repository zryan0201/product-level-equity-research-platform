"""Train and run a human-locked hybrid comparable reranker in shadow mode."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, classification_report, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler, normalize
from sklearn.pipeline import Pipeline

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


MODEL_VERSION = "hybrid_comparable_reranker_v2"
TIERS = ["reject", "broad_reference", "adjacent_ecosystem", "partial_peer", "core_peer"]
KEEP_TIERS = set(TIERS[1:])
SPECIFICITY = {
    "needs_review": 0.1,
    "product_category": 0.35,
    "named_product_line": 0.72,
    "specific_product": 1.0,
}

OUTPUT_FIELDS = [
    "match_id",
    "candidate_origin",
    "ticker",
    "anchor_product",
    "peer_ticker",
    "peer_product",
    "current_score",
    "current_tier",
    "baseline_tier",
    "word_similarity",
    "char_similarity",
    "lsa_similarity",
    "token_jaccard",
    "same_subsector",
    "cross_icb",
    "anchor_specificity",
    "peer_specificity",
    "human_label",
    "human_locked",
    "model_suggested_tier",
    "proposed_tier",
    "v2_confidence",
    "keep_probability",
    "promotion_status",
    "review_priority",
    "review_priority_score",
    "review_reason",
    "human_decision",
    "human_tier",
    "human_note",
    "human_evidence_url",
    "reviewed_at",
    "model_version",
]

QUEUE_FIELDS = [
    "review_id",
    "match_id",
    "candidate_origin",
    "ticker",
    "anchor_product",
    "peer_ticker",
    "peer_product",
    "current_tier",
    "model_suggested_tier",
    "proposed_tier",
    "current_score",
    "v2_confidence",
    "keep_probability",
    "cross_icb",
    "review_priority",
    "review_priority_score",
    "review_reason",
    "review_question",
    "suggested_next_action",
    "human_decision",
    "human_tier",
    "human_note",
    "human_evidence_url",
    "reviewed_at",
]

DRIFT_FIELDS = [
    "match_id",
    "ticker",
    "anchor_product",
    "peer_ticker",
    "peer_product",
    "prior_proposed_tier",
    "current_proposed_tier",
    "human_locked",
    "keep_boundary_changed",
    "drift_status",
    "review_question",
]

FEATURE_NAMES = [
    "current_score",
    "word_similarity",
    "char_similarity",
    "lsa_similarity",
    "token_jaccard",
    "same_subsector",
    "anchor_specificity",
    "peer_specificity",
    "anchor_has_description",
    "peer_has_description",
]


def build_hybrid_comparable_engine_v2(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
    review_limit: int = 500,
    nonregression_baseline: Path | None = None,
) -> dict[str, Any]:
    """Fit a supervised reranker and write proposals without changing current tiers."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "comparable_candidates_v2.csv"
    prior_output_rows = read_csv(nonregression_baseline) if nonregression_baseline else read_csv(output_path)
    matches, product_lookup, company_meta, company_pair_labels = load_inputs(db_path)
    matches.extend(load_discovery_candidates(output_dir))
    match_labels = load_shadow_match_labels(output_dir)
    prior_review_rows = {
        row["review_id"]: row
        for row in read_csv(output_dir / "comparable_active_learning_review_queue.csv")
        if row.get("review_id")
    }
    product_registry = load_registry_lookup(output_dir)
    features, feature_rows = build_features(matches, product_lookup, product_registry, company_meta)

    labels_by_index = {
        index: match_labels.get(str(row["match_id"]))
        or (
            company_pair_labels.get(canonical_company_pair(row))
            if row.get("candidate_origin") == "existing_pipeline"
            else None
        )
        for index, row in enumerate(feature_rows)
    }
    labeled_indices = [index for index, label in labels_by_index.items() if label]
    if len(labeled_indices) < 100:
        raise RuntimeError(f"Insufficient human-labeled comparable rows: {len(labeled_indices)}")
    labels = np.array([labels_by_index[index] for index in labeled_indices])
    labeled_features = features[labeled_indices]
    groups = np.array([canonical_company_pair(feature_rows[index]) for index in labeled_indices])
    train_idx, test_idx = choose_group_split(labeled_features, labels, groups)

    evaluation_model = make_model()
    evaluation_model.fit(labeled_features[train_idx], labels[train_idx])
    raw_v2_test = evaluation_model.predict(labeled_features[test_idx])
    baseline_test = np.array([baseline_tier(feature_rows[labeled_indices[index]]) for index in test_idx])
    v2_test = np.array(
        [guardrailed_tier(base, model) for base, model in zip(baseline_test, raw_v2_test)]
    )
    evaluation = evaluate_predictions(
        labels[test_idx],
        baseline_test,
        v2_test,
        train_groups=set(groups[train_idx]),
        test_groups=set(groups[test_idx]),
    )
    evaluation["raw_model_metrics"] = compact_prediction_metrics(labels[test_idx], raw_v2_test)
    evaluation["safety_policy"] = (
        "The supervised model can rerank tiers within the current keep/reject boundary. "
        "Any model suggestion that crosses the boundary is review-only."
    )

    final_model = make_model()
    final_model.fit(labeled_features, labels)
    probabilities = final_model.predict_proba(features)
    predicted = final_model.classes_[np.argmax(probabilities, axis=1)]
    confidence = np.max(probabilities, axis=1)
    class_index = {label: index for index, label in enumerate(final_model.classes_)}
    keep_probability = np.array(
        [sum(row[class_index[tier]] for tier in KEEP_TIERS if tier in class_index) for row in probabilities]
    )

    output_rows = []
    for index, row in enumerate(feature_rows):
        pair = canonical_company_pair(row)
        human_label = match_labels.get(str(row["match_id"])) or (
            company_pair_labels.get(pair, "") if row.get("candidate_origin") == "existing_pipeline" else ""
        )
        human_locked = bool(human_label)
        model_suggested = str(predicted[index])
        base = baseline_tier(row)
        binary_disagreement = (model_suggested in KEEP_TIERS) != (base in KEEP_TIERS)
        proposed = human_label or guardrailed_tier(base, model_suggested)
        model_confidence = 1.0 if human_locked else float(confidence[index])
        promotion_status = promotion_state(
            human_locked,
            proposed,
            model_confidence,
            binary_disagreement=binary_disagreement,
        )
        priority_score, priority, reasons = review_priority(
            row=row,
            proposed=model_suggested,
            confidence=model_confidence,
            human_locked=human_locked,
            company_meta=company_meta,
        )
        output_rows.append(
            {
                **row,
                "baseline_tier": baseline_tier(row),
                "human_label": human_label,
                "human_locked": str(human_locked).lower(),
                "model_suggested_tier": model_suggested,
                "proposed_tier": proposed,
                "v2_confidence": f"{model_confidence:.4f}",
                "keep_probability": f"{float(keep_probability[index]):.4f}",
                "promotion_status": promotion_status,
                "review_priority": priority,
                "review_priority_score": f"{priority_score:.4f}",
                "review_reason": " | ".join(reasons),
                "human_decision": "",
                "human_tier": "",
                "human_note": "",
                "human_evidence_url": "",
                "reviewed_at": "",
                "model_version": MODEL_VERSION,
            }
        )

    queue = build_review_queue(output_rows, prior_review_rows=prior_review_rows, limit=review_limit)
    drift_rows, drift_summary = build_comparable_drift_audit(prior_output_rows, output_rows)
    if prior_output_rows:
        write_csv(output_dir / "comparable_candidates_v2_previous.csv", prior_output_rows, OUTPUT_FIELDS)
    write_csv(output_path, output_rows, OUTPUT_FIELDS)
    write_csv(output_dir / "comparable_active_learning_review_queue.csv", queue, QUEUE_FIELDS)
    write_csv(output_dir / "comparable_incremental_tier_drift_review.csv", drift_rows, DRIFT_FIELDS)
    write_json(output_dir / "comparable_v2_evaluation.json", evaluation)

    summary = {
        "status": "generated_shadow_only",
        "generated_at": utc_now(),
        "model_version": MODEL_VERSION,
        "candidate_count": len(output_rows),
        "candidate_origin_counts": dict(Counter(row["candidate_origin"] for row in output_rows)),
        "human_labeled_candidate_count": sum(row["human_locked"] == "true" for row in output_rows),
        "human_labeled_company_pair_count": len(company_pair_labels),
        "shadow_human_labeled_match_count": len(match_labels),
        "review_queue_count": len(queue),
        "promotion_status_counts": dict(Counter(row["promotion_status"] for row in output_rows)),
        "proposed_tier_counts": dict(Counter(row["proposed_tier"] for row in output_rows)),
        "feature_names": FEATURE_NAMES,
        "evaluation": evaluation,
        "incremental_tier_drift": drift_summary,
        "important_rule": "Human labels are immutable. Model outputs remain shadow proposals until audit promotion gates pass.",
        "production_database_mutated": False,
    }
    write_json(output_dir / "comparable_v2_summary.json", summary)
    return summary


def build_comparable_drift_audit(
    prior_rows: list[dict[str, str]],
    current_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Expose incremental tier drift while protecting IDs and keep/reject boundaries."""
    prior_by_id = {str(row.get("match_id") or ""): row for row in prior_rows if row.get("match_id")}
    current_by_id = {str(row.get("match_id") or ""): row for row in current_rows if row.get("match_id")}
    drift_rows: list[dict[str, str]] = []
    missing_ids = set(prior_by_id) - set(current_by_id)
    human_locked_changes = 0
    keep_boundary_changes = 0
    for match_id in sorted(set(prior_by_id) & set(current_by_id)):
        prior = prior_by_id[match_id]
        current = current_by_id[match_id]
        prior_tier = str(prior.get("proposed_tier") or "")
        current_tier = str(current.get("proposed_tier") or "")
        if prior_tier == current_tier:
            continue
        human_locked = str(prior.get("human_locked") or "").lower() == "true"
        boundary_changed = (prior_tier in KEEP_TIERS) != (current_tier in KEEP_TIERS)
        human_locked_changes += int(human_locked)
        keep_boundary_changes += int(boundary_changed)
        drift_rows.append(
            {
                "match_id": match_id,
                "ticker": current.get("ticker", ""),
                "anchor_product": current.get("anchor_product", ""),
                "peer_ticker": current.get("peer_ticker", ""),
                "peer_product": current.get("peer_product", ""),
                "prior_proposed_tier": prior_tier,
                "current_proposed_tier": current_tier,
                "human_locked": str(human_locked).lower(),
                "keep_boundary_changed": str(boundary_changed).lower(),
                "drift_status": "blocked_boundary_regression" if boundary_changed else "review_only_internal_tier_drift",
                "review_question": "Do updated product descriptions justify this within-boundary peer-tier change?",
            }
        )
    return drift_rows, {
        "prior_candidate_count": len(prior_by_id),
        "current_candidate_count": len(current_by_id),
        "missing_prior_match_count": len(missing_ids),
        "new_match_count": len(set(current_by_id) - set(prior_by_id)),
        "changed_tier_count": len(drift_rows),
        "human_locked_tier_change_count": human_locked_changes,
        "keep_boundary_change_count": keep_boundary_changes,
    }


def load_inputs(
    db_path: Path,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str], dict[str, str]], dict[str, dict[str, Any]], dict[str, str]]:
    with connect_read_only(db_path) as connection:
        matches = [dict(row) for row in connection.execute("SELECT * FROM product_matches ORDER BY id").fetchall()]
        products = [dict(row) for row in connection.execute("SELECT ticker,name,description,name_class FROM products").fetchall()]
        companies = [dict(row) for row in connection.execute("SELECT ticker,primary_subsector_code,market_cap_usd FROM companies").fetchall()]
        peers = [dict(row) for row in connection.execute("SELECT ticker,peer_ticker,tier FROM peers WHERE source='human'").fetchall()]
    product_lookup: dict[tuple[str, str], dict[str, str]] = {}
    for row in products:
        key = (row["ticker"], normalize_text(row["name"]))
        current = product_lookup.get(key)
        if current is None or len(str(row.get("description") or "")) > len(str(current.get("description") or "")):
            product_lookup[key] = row
    company_meta = {row["ticker"]: row for row in companies}
    human_labels: dict[str, str] = {}
    for row in peers:
        pair = "|".join(sorted([row["ticker"], row["peer_ticker"]]))
        label = row["tier"] if row["tier"] in TIERS else "reject"
        existing = human_labels.get(pair)
        if existing and existing != label:
            raise ValueError(f"Conflicting human labels for {pair}: {existing} vs {label}")
        human_labels[pair] = label
    return matches, product_lookup, company_meta, human_labels


def load_registry_lookup(output_dir: Path) -> dict[tuple[str, str], dict[str, str]]:
    lookup = {}
    verified_registry_path = output_dir / "canonical_product_registry_verified.csv"
    registry_path = verified_registry_path if verified_registry_path.exists() else output_dir / "canonical_product_registry.csv"
    for row in read_csv(registry_path):
        lookup[(row["ticker"], row["normalized_name"])] = row
    return lookup


def load_discovery_candidates(output_dir: Path) -> list[dict[str, Any]]:
    matches = []
    for row in read_csv(output_dir / "new_comparable_discovery_candidates.csv"):
        matches.append(
            {
                "id": row["match_id"],
                "ticker": row["ticker"],
                "anchor_product": row["anchor_product"],
                "peer_ticker": row["peer_ticker"],
                "peer_product": row["peer_product"],
                "score": row.get("retrieval_score", ""),
                "tier": row.get("baseline_tier", ""),
                "candidate_origin": row.get("candidate_origin") or "hybrid_registry_discovery_v2",
            }
        )
    return matches


def load_shadow_match_labels(output_dir: Path) -> dict[str, str]:
    """Load reviewed product-pair labels without mutating the production peer table."""
    labels: dict[str, str] = {}
    for row in read_csv(output_dir / "human_comparable_label_registry.csv"):
        match_id = str(row.get("match_id") or "")
        tier = str(row.get("human_tier") or "")
        if match_id and tier in TIERS:
            labels[match_id] = tier
    return labels


def build_features(
    matches: list[dict[str, Any]],
    product_lookup: dict[tuple[str, str], dict[str, str]],
    registry_lookup: dict[tuple[str, str], dict[str, str]],
    company_meta: dict[str, dict[str, Any]],
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    endpoint_keys: list[tuple[str, str]] = []
    for row in matches:
        endpoint_keys.append((row["ticker"], normalize_text(row["anchor_product"])))
        endpoint_keys.append((row["peer_ticker"], normalize_text(row["peer_product"])))
    unique_keys = list(dict.fromkeys(endpoint_keys))
    key_index = {key: index for index, key in enumerate(unique_keys)}
    texts = []
    for key in unique_keys:
        product = product_lookup.get(key) or registry_lookup.get(key, {})
        texts.append(f"{key[1]} {product.get('description') or ''}".strip())

    word_vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True, max_features=60000)
    char_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True, max_features=50000)
    word_matrix = word_vectorizer.fit_transform(texts)
    char_matrix = char_vectorizer.fit_transform(texts)
    n_components = max(2, min(64, word_matrix.shape[0] - 1, word_matrix.shape[1] - 1))
    lsa_matrix = normalize(TruncatedSVD(n_components=n_components, random_state=17).fit_transform(word_matrix))

    features: list[list[float]] = []
    feature_rows = []
    for row in matches:
        anchor_key = (row["ticker"], normalize_text(row["anchor_product"]))
        peer_key = (row["peer_ticker"], normalize_text(row["peer_product"]))
        anchor_index = key_index[anchor_key]
        peer_index = key_index[peer_key]
        word_similarity = float(word_matrix[anchor_index].multiply(word_matrix[peer_index]).sum())
        char_similarity = float(char_matrix[anchor_index].multiply(char_matrix[peer_index]).sum())
        lsa_similarity = float(np.dot(lsa_matrix[anchor_index], lsa_matrix[peer_index]))
        anchor_product = product_lookup.get(anchor_key) or registry_lookup.get(anchor_key, {})
        peer_product = product_lookup.get(peer_key) or registry_lookup.get(peer_key, {})
        anchor_registry = registry_lookup.get(anchor_key, {})
        peer_registry = registry_lookup.get(peer_key, {})
        anchor_class = anchor_registry.get("entity_class") or anchor_product.get("name_class") or "needs_review"
        peer_class = peer_registry.get("entity_class") or peer_product.get("name_class") or "needs_review"
        anchor_subsector = str(company_meta.get(row["ticker"], {}).get("primary_subsector_code") or "")
        peer_subsector = str(company_meta.get(row["peer_ticker"], {}).get("primary_subsector_code") or "")
        same_subsector = float(bool(anchor_subsector and anchor_subsector == peer_subsector))
        values = [
            safe_float(row.get("score")),
            word_similarity,
            char_similarity,
            lsa_similarity,
            jaccard(row["anchor_product"], row["peer_product"]),
            same_subsector,
            SPECIFICITY.get(anchor_class, 0.1),
            SPECIFICITY.get(peer_class, 0.1),
            float(bool(anchor_product.get("description"))),
            float(bool(peer_product.get("description"))),
        ]
        features.append(values)
        feature_rows.append(
            {
                "match_id": row["id"],
                "candidate_origin": row.get("candidate_origin") or "existing_pipeline",
                "ticker": row["ticker"],
                "anchor_product": row["anchor_product"],
                "peer_ticker": row["peer_ticker"],
                "peer_product": row["peer_product"],
                "current_score": f"{safe_float(row.get('score')):.4f}",
                "current_tier": row.get("tier") or "",
                "word_similarity": f"{word_similarity:.4f}",
                "char_similarity": f"{char_similarity:.4f}",
                "lsa_similarity": f"{lsa_similarity:.4f}",
                "token_jaccard": f"{values[4]:.4f}",
                "same_subsector": str(bool(same_subsector)).lower(),
                "cross_icb": str(bool(anchor_subsector and peer_subsector and anchor_subsector != peer_subsector)).lower(),
                "anchor_specificity": f"{values[6]:.4f}",
                "peer_specificity": f"{values[7]:.4f}",
                "_feature_values": values,
            }
        )
    return np.asarray(features, dtype=float), feature_rows


def make_model() -> Pipeline:
    return Pipeline(
        [
            ("scale", StandardScaler()),
            ("classifier", LogisticRegression(max_iter=3000, class_weight="balanced", solver="lbfgs", random_state=17)),
        ]
    )


def choose_group_split(features: np.ndarray, labels: np.ndarray, groups: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    all_labels = set(labels)
    for seed in range(17, 117):
        splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
        train_idx, test_idx = next(splitter.split(features, labels, groups))
        if set(labels[train_idx]) == all_labels and set(labels[test_idx]) == all_labels:
            return train_idx, test_idx
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=17)
    return next(splitter.split(features, labels, groups))


def evaluate_predictions(
    truth: np.ndarray,
    baseline: np.ndarray,
    v2: np.ndarray,
    *,
    train_groups: set[str],
    test_groups: set[str],
) -> dict[str, Any]:
    truth_keep = np.array([label in KEEP_TIERS for label in truth])
    baseline_keep = np.array([label in KEEP_TIERS for label in baseline])
    v2_keep = np.array([label in KEEP_TIERS for label in v2])
    baseline_macro = f1_score(truth, baseline, labels=TIERS, average="macro", zero_division=0)
    v2_macro = f1_score(truth, v2, labels=TIERS, average="macro", zero_division=0)
    baseline_keep_f1 = f1_score(truth_keep, baseline_keep, zero_division=0)
    v2_keep_f1 = f1_score(truth_keep, v2_keep, zero_division=0)
    return {
        "status": "evaluated_on_group_holdout",
        "split_unit": "canonical_company_pair",
        "test_row_count": int(len(truth)),
        "train_group_count": len(train_groups),
        "test_group_count": len(test_groups),
        "group_overlap_count": len(train_groups & test_groups),
        "class_counts_test": dict(Counter(str(label) for label in truth)),
        "baseline_macro_f1": round(float(baseline_macro), 4),
        "v2_macro_f1": round(float(v2_macro), 4),
        "macro_f1_lift": round(float(v2_macro - baseline_macro), 4),
        "baseline_keep_reject_f1": round(float(baseline_keep_f1), 4),
        "v2_keep_reject_f1": round(float(v2_keep_f1), 4),
        "keep_reject_f1_lift": round(float(v2_keep_f1 - baseline_keep_f1), 4),
        "baseline_balanced_accuracy": round(float(balanced_accuracy_score(truth, baseline)), 4),
        "v2_balanced_accuracy": round(float(balanced_accuracy_score(truth, v2)), 4),
        "v2_classification_report": classification_report(truth, v2, labels=TIERS, output_dict=True, zero_division=0),
        "promotion_target_pass": bool(v2_keep_f1 >= baseline_keep_f1 and len(train_groups & test_groups) == 0),
    }


def compact_prediction_metrics(truth: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    truth_keep = np.array([label in KEEP_TIERS for label in truth])
    predicted_keep = np.array([label in KEEP_TIERS for label in predicted])
    return {
        "macro_f1": round(float(f1_score(truth, predicted, labels=TIERS, average="macro", zero_division=0)), 4),
        "keep_reject_f1": round(float(f1_score(truth_keep, predicted_keep, zero_division=0)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(truth, predicted)), 4),
    }


def baseline_tier(row: dict[str, Any]) -> str:
    current = str(row.get("current_tier") or "")
    if "reject" in current:
        return "reject"
    if "core" in current:
        return "core_peer"
    if "human_validated" in current or "partial" in current:
        return "partial_peer"
    if "adjacent" in current:
        return "adjacent_ecosystem"
    if "reference" in current or "category" in current or "source_backed" in current:
        return "broad_reference"
    score = safe_float(row.get("current_score"))
    if score >= 0.90:
        return "core_peer"
    if score >= 0.82:
        return "partial_peer"
    if score >= 0.72:
        return "adjacent_ecosystem"
    if score >= 0.62:
        return "broad_reference"
    return "reject"


def canonical_company_pair(row: dict[str, Any]) -> str:
    return "|".join(sorted([str(row["ticker"]), str(row["peer_ticker"])]))


def guardrailed_tier(baseline: str, model_suggested: str) -> str:
    """Allow tier refinement but never cross keep/reject without human review."""
    if (baseline in KEEP_TIERS) != (model_suggested in KEEP_TIERS):
        return baseline
    return model_suggested


def promotion_state(
    human_locked: bool,
    proposed: str,
    confidence: float,
    *,
    binary_disagreement: bool = False,
) -> str:
    if human_locked:
        return "human_locked"
    if binary_disagreement:
        return "review_required"
    if confidence < 0.62:
        return "review_required"
    if proposed == "reject":
        return "auto_reject_shadow"
    if confidence >= 0.78:
        return "auto_high_confidence_shadow"
    return "review_required"


def review_priority(
    *,
    row: dict[str, Any],
    proposed: str,
    confidence: float,
    human_locked: bool,
    company_meta: dict[str, dict[str, Any]],
) -> tuple[float, str, list[str]]:
    if human_locked:
        return 0.0, "none", ["human_label_locked"]
    uncertainty = 1.0 - confidence
    market_cap = max(safe_float(company_meta.get(row["ticker"], {}).get("market_cap_usd")), 0.0)
    impact = min(math.log10(market_cap + 1) / 13.0, 1.0)
    cross_icb = row.get("cross_icb") == "true"
    disagreement = baseline_tier(row) != proposed
    score = 0.50 * uncertainty + 0.25 * impact + 0.15 * float(cross_icb) + 0.10 * float(disagreement)
    reasons = []
    if uncertainty >= 0.35:
        reasons.append("low_model_margin")
    if cross_icb:
        reasons.append("cross_icb_candidate")
    if disagreement:
        reasons.append("v2_disagrees_with_current_tier")
    if impact >= 0.75:
        reasons.append("high_impact_company")
    if not reasons:
        reasons.append("calibration_sample")
    if row.get("candidate_origin") != "existing_pipeline":
        reasons.append("new_graph_expansion_candidate")
        score = min(score + 0.12, 1.0)
        priority = "high" if score >= 0.62 else "medium" if score >= 0.42 else "low"
    priority = "high" if score >= 0.62 else "medium" if score >= 0.42 else "low"
    return score, priority, reasons


def build_review_queue(
    rows: list[dict[str, Any]],
    *,
    prior_review_rows: dict[str, dict[str, str]] | None = None,
    limit: int,
) -> list[dict[str, Any]]:
    candidates = [row for row in rows if row["promotion_status"] == "review_required"]
    candidates.sort(key=lambda row: (-safe_float(row["review_priority_score"]), row["ticker"], row["peer_ticker"], row["anchor_product"]))
    discovery = [row for row in candidates if row.get("candidate_origin") != "existing_pipeline"]
    existing = [row for row in candidates if row.get("candidate_origin") == "existing_pipeline"]
    discovery_quota = min(len(discovery), max(1, min(100, limit // 5))) if limit else 0
    candidates = discovery[:discovery_quota] + existing[: max(limit - discovery_quota, 0)]
    queue = []
    for row in candidates[:limit]:
        review_id = stable_id("cmp_review", row["ticker"], row["anchor_product"], row["peer_ticker"], row["peer_product"])
        prior = (prior_review_rows or {}).get(review_id, {})
        queue.append(
            {
                "review_id": review_id,
                **row,
                "review_question": (
                    f"Does {row['anchor_product']} from {row['ticker']} perform a sufficiently similar product-level function "
                    f"to {row['peer_product']} from {row['peer_ticker']}?"
                ),
                "suggested_next_action": "verify_product_function_use_case_and_official_evidence_then_assign_peer_tier",
                "human_decision": prior.get("human_decision", ""),
                "human_tier": prior.get("human_tier", ""),
                "human_note": prior.get("human_note", ""),
                "human_evidence_url": prior.get("human_evidence_url", ""),
                "reviewed_at": prior.get("reviewed_at", ""),
            }
        )
    return queue


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    parser.add_argument("--review-limit", type=int, default=500)
    parser.add_argument("--nonregression-baseline", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_hybrid_comparable_engine_v2(
        output_dir=args.output_dir,
        db_path=args.db_path,
        review_limit=args.review_limit,
        nonregression_baseline=args.nonregression_baseline,
    )
    print("Hybrid comparable v2 generated in shadow mode.")
    print("candidates:", summary["candidate_count"])
    print("review queue:", summary["review_queue_count"])
    print("evaluation:", json.dumps(summary["evaluation"], indent=2))


if __name__ == "__main__":
    main()
