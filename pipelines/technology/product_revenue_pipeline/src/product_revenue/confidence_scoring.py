from __future__ import annotations

from typing import Any


BASE_SCORES = {
    "direct_reported": 0.95,
    "official_segment_allocated": 0.75,
    "segment_allocated": 0.70,
    "market_share_x_market_size": 0.65,
    "unit_x_asp": 0.65,
    "customer_contract_based": 0.60,
    "backlog_based": 0.55,
    "textual_prior_only": 0.25,
    "insufficient_evidence": 0.10,
}


def clamp_score(value: float) -> float:
    return max(0.0, min(1.0, value))


def label_for_score(score: float) -> str:
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    if score >= 0.40:
        return "low"
    return "needs_more_research"


def score_row(row: dict[str, Any]) -> tuple[float, str]:
    method = str(row.get("method") or "insufficient_evidence")
    score = BASE_SCORES.get(method, 0.10)
    source_type = str(row.get("source_1_type") or "").lower()
    evidence_count = int(float(row.get("evidence_count") or 0))
    evidence_strength = float(row.get("evidence_strength_score") or 0)

    if "10-k" in source_type or "filing" in source_type or "annual report" in source_type:
        score += 0.05
    if evidence_count >= 2:
        score += 0.05
    if evidence_strength >= 0.80:
        score += 0.05
    if evidence_count <= 1 and evidence_strength < 0.40:
        score -= 0.10
    if str(row.get("validation_status") or "") == "fail":
        score -= 0.15
    if str(row.get("anchor_classification_status") or "") == "uncertain":
        score -= 0.20

    final = round(clamp_score(score), 4)
    return final, label_for_score(final)
