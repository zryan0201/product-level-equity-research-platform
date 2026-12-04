from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from .utils import normalize_name, read_csv, safe_float, write_csv, write_json


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TRIAGE = Path("/Users/ryanzhang/Downloads/manual_review_queue_method_triage_completed.csv")
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "output" / "numeric_source_backfill"
REVENUE_ANCHORS = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "interim" / "revenue_anchors.csv"
PRODUCT_CATALOG = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "interim" / "product_catalog.csv"
EXTERNAL_MARKET_DATA = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "input" / "external_market_data.csv"
FILING_BREAKDOWN = (
    PROJECT_ROOT
    / "technology"
    / "forecasting"
    / "technology_hardware_revenue_tables_for_teammates_20260521"
    / "tables"
    / "technology_hardware_revenue_breakdown_with_sources.csv"
)


BACKFILL_FIELDS = [
    "numeric_source_found",
    "numeric_source_type",
    "numeric_source_name",
    "numeric_source_url",
    "numeric_source_table_label",
    "numeric_source_value",
    "numeric_source_currency",
    "source_match_confidence",
    "backfill_method",
    "backfilled_revenue_low",
    "backfilled_revenue_mid",
    "backfilled_revenue_high",
    "backfill_confidence_label",
    "backfill_note",
]


def run_backfill(args: argparse.Namespace) -> dict[str, Any]:
    triage_rows = read_csv(args.triage_csv)
    target_rows = [row for row in triage_rows if row.get("auto_fill_decision") == "NEEDS_NUMERIC_SOURCE_BEFORE_FILL"]
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    catalog_rows = read_csv(PRODUCT_CATALOG)
    catalog_scores = build_catalog_scores(catalog_rows)
    universe_product_counts = Counter(row.get("universe_row_id", "") for row in catalog_rows if row.get("universe_row_id", ""))
    candidates = build_numeric_candidates()
    market_candidates = build_market_candidates(read_csv(EXTERNAL_MARKET_DATA))

    completed = []
    unresolved = []
    for row in target_rows:
        result = backfill_row(row, candidates, market_candidates, catalog_scores, universe_product_counts)
        enriched = dict(row)
        enriched.update(result)
        apply_backfill_final_fields(enriched)
        if result["numeric_source_found"] == "true":
            completed.append(enriched)
        else:
            unresolved.append(enriched)

    all_target = completed + unresolved
    original_fields = list(triage_rows[0].keys()) if triage_rows else []
    fields = original_fields + [field for field in BACKFILL_FIELDS if field not in original_fields]
    write_csv(output_dir / "numeric_source_backfill_completed.csv", completed, fields)
    write_csv(output_dir / "numeric_source_backfill_unresolved.csv", unresolved, fields)
    write_csv(output_dir / "numeric_source_backfill_all_target_rows.csv", all_target, fields)
    integrated_rows = build_integrated_queue(triage_rows, all_target)
    write_csv(output_dir / "manual_review_queue_with_numeric_backfill.csv", integrated_rows, fields)

    summary = build_summary(target_rows, completed, unresolved, candidates)
    write_json(output_dir / "numeric_source_backfill_summary.json", summary)
    return summary


def build_numeric_candidates() -> list[dict[str, Any]]:
    candidates = []
    for row in read_csv(REVENUE_ANCHORS):
        amount = safe_float(row.get("reported_revenue_value"))
        if amount is None or amount <= 0:
            continue
        if not is_safe_anchor_amount(row.get("reported_revenue_name", ""), row.get("evidence_note", ""), amount, row.get("revenue_anchor_class", "")):
            continue
        candidates.append(
            {
                "source_origin": "local_revenue_anchor",
                "universe_row_id": row.get("universe_row_id", ""),
                "ticker": row.get("ticker", ""),
                "fiscal_year": row.get("fiscal_year", ""),
                "name": row.get("reported_revenue_name", ""),
                "value": amount,
                "currency": row.get("currency", "USD") or "USD",
                "numeric_source_type": row.get("revenue_anchor_class", ""),
                "source_url": row.get("source_url", ""),
                "table_label": row.get("evidence_note", ""),
                "source_name": row.get("source_name", "revenue_anchors"),
                "period_scope": row.get("period_type", "annual"),
            }
        )

    for row in read_csv(FILING_BREAKDOWN):
        if row.get("period_scope") != "annual":
            continue
        if not is_revenue_table_label(row.get("source_table_title", "")):
            continue
        amount = normalize_filing_amount(row)
        if amount is None or amount <= 0:
            continue
        candidates.append(
            {
                "source_origin": "filing_breakdown_table",
                "universe_row_id": row.get("universe_row_id", ""),
                "ticker": row.get("ticker", ""),
                "fiscal_year": row.get("fiscal_year", ""),
                "name": row.get("revenue_source_name", ""),
                "value": amount,
                "currency": row.get("currency", "USD") or "USD",
                "numeric_source_type": f"{row.get('breakdown_type', '')}_revenue",
                "source_url": row.get("source_url", ""),
                "table_label": row.get("source_table_title", ""),
                "source_name": "technology_hardware_revenue_breakdown_with_sources",
                "period_scope": row.get("period_scope", "annual"),
            }
        )
    return candidates


def is_revenue_table_label(label: str) -> bool:
    normalized = normalize_name(label)
    if not normalized:
        return False
    if "cost of" in normalized:
        return False
    blocked_phrases = [
        "cost of revenue",
        "cost of revenues",
        "cost of sales",
        "operating expenses",
        "legal fees",
        "liability revenue recognized",
        "contract with customer liability",
    ]
    if any(phrase in normalized for phrase in blocked_phrases):
        return False
    if any(term in normalized for term in ["adjusted ebit", "ebitda", "operating income", "gross profit"]):
        return False
    return any(keyword in normalized for keyword in ["revenue", "revenues", "net sales", "sales"])


def is_safe_anchor_amount(name: str, note: str, amount: float, anchor_class: str) -> bool:
    label = normalize_name(f"{name} {note}")
    if any(term in label for term in ["adjusted ebit", "ebitda", "operating income", "gross profit", "margin"]):
        return False
    if "cost of" in label or "expense" in label:
        return False
    if anchor_class == "total_revenue":
        return True
    if abs(amount) < 100_000 and not any(unit in label for unit in ["million", "millions", "thousand", "thousands", "as reported"]):
        return False
    return True


def normalize_filing_amount(row: dict[str, str]) -> float | None:
    amount = safe_float(row.get("revenue_amount"))
    if amount is None:
        return None
    label = (row.get("source_table_title", "") or "").lower()
    if "million" in label and abs(amount) < 100_000:
        return amount * 1_000_000
    if "thousand" in label and abs(amount) < 100_000_000:
        return amount * 1_000
    if abs(amount) < 100_000:
        return None
    return amount


def build_market_candidates(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    candidates = []
    for row in rows:
        market_size = safe_float(row.get("market_size"))
        market_share = safe_float(row.get("market_share"))
        units = safe_float(row.get("shipment_units"))
        asp = safe_float(row.get("asp"))
        if market_size is not None and market_share is not None:
            candidates.append(
                {
                    "ticker": row.get("ticker", ""),
                    "fiscal_year": row.get("fiscal_year", ""),
                    "name": row.get("product_category", ""),
                    "value": market_size * market_share,
                    "currency": "USD",
                    "method": "market_share_x_market_size",
                    "confidence": row.get("confidence", "medium") or "medium",
                    "source_name": row.get("source_name", ""),
                    "source_type": row.get("source_type", ""),
                    "note": row.get("evidence_note", ""),
                }
            )
        if units is not None and asp is not None:
            candidates.append(
                {
                    "ticker": row.get("ticker", ""),
                    "fiscal_year": row.get("fiscal_year", ""),
                    "name": row.get("product_category", ""),
                    "value": units * asp,
                    "currency": "USD",
                    "method": "unit_x_asp",
                    "confidence": row.get("confidence", "medium") or "medium",
                    "source_name": row.get("source_name", ""),
                    "source_type": row.get("source_type", ""),
                    "note": row.get("evidence_note", ""),
                }
            )
    return candidates


def backfill_row(
    row: dict[str, str],
    candidates: list[dict[str, Any]],
    market_candidates: list[dict[str, Any]],
    catalog_scores: dict[tuple[str, str, str], tuple[float, float]],
    universe_product_counts: Counter,
) -> dict[str, str]:
    direct_candidate = choose_best_candidate(row, candidates, require_product_match=True)
    if direct_candidate and direct_candidate["match_score"] >= 0.88:
        return completed_result(
            row=row,
            candidate=direct_candidate,
            method="direct_reported",
            low=direct_candidate["value"],
            mid=direct_candidate["value"],
            high=direct_candidate["value"],
            confidence="high",
            note="Official product/service numeric source directly matched product family/name.",
        )

    segment_candidate = choose_best_candidate(row, candidates, require_product_match=False)
    if segment_candidate and segment_candidate["match_score"] >= 0.70 and segment_candidate["numeric_source_type"] != "total_revenue":
        low, mid, high, allocation_note = allocate_segment_value(row, segment_candidate["value"], catalog_scores)
        confidence = "medium" if segment_candidate["match_score"] >= 0.82 else "low"
        source_type = segment_candidate["numeric_source_type"]
        if source_type.startswith(("customer", "geographic")):
            confidence = "low"
            allocation_note += " Source is not product revenue; treat as contextual numeric anchor."
        return completed_result(
            row=row,
            candidate=segment_candidate,
            method="segment_allocated",
            low=low,
            mid=mid,
            high=high,
            confidence=confidence,
            note=f"Official numeric source matched reported segment/category; {allocation_note}",
        )

    market_candidate = choose_market_candidate(row, market_candidates)
    if market_candidate:
        value = market_candidate["value"]
        method = market_candidate["method"]
        band = 0.15 if method == "market_share_x_market_size" else 0.20
        return {
            "numeric_source_found": "true",
            "numeric_source_type": market_candidate["source_type"] or method,
            "numeric_source_name": market_candidate["source_name"],
            "numeric_source_url": "",
            "numeric_source_table_label": market_candidate["note"],
            "numeric_source_value": f"{value:.2f}",
            "numeric_source_currency": market_candidate["currency"],
            "source_match_confidence": "0.7000",
            "backfill_method": method,
            "backfilled_revenue_low": f"{value * (1 - band):.2f}",
            "backfilled_revenue_mid": f"{value:.2f}",
            "backfilled_revenue_high": f"{value * (1 + band):.2f}",
            "backfill_confidence_label": market_candidate["confidence"],
            "backfill_note": "External market/volume data matched product category.",
        }

    total_candidate = choose_total_candidate(row, candidates, universe_product_counts)
    if total_candidate:
        return completed_result(
            row=row,
            candidate=total_candidate,
            method="segment_allocated",
            low=total_candidate["value"] * 0.75,
            mid=total_candidate["value"],
            high=total_candidate["value"] * 1.25,
            confidence="medium",
            note="Only company total revenue was found, but this universe row has a single product evidence row, so it is treated as a conservative single-line allocation.",
        )

    return {
        "numeric_source_found": "false",
        "numeric_source_type": "",
        "numeric_source_name": "",
        "numeric_source_url": "",
        "numeric_source_table_label": "",
        "numeric_source_value": "",
        "numeric_source_currency": "",
        "source_match_confidence": "0.0000",
        "backfill_method": "needs_more_research",
        "backfilled_revenue_low": "",
        "backfilled_revenue_mid": "",
        "backfilled_revenue_high": "",
        "backfill_confidence_label": "needs_more_research",
        "backfill_note": "No numeric official, filing-backed, market-size, shipment, or ASP source matched. Text-only evidence did not produce a number.",
    }


def choose_best_candidate(
    row: dict[str, str],
    candidates: list[dict[str, Any]],
    require_product_match: bool,
) -> dict[str, Any] | None:
    scored = []
    for candidate in candidates:
        if candidate.get("ticker") != row.get("ticker"):
            continue
        if candidate.get("fiscal_year") and row.get("fiscal_year") and candidate.get("fiscal_year") != row.get("fiscal_year"):
            continue
        if require_product_match and candidate.get("numeric_source_type") not in {"product_or_service_revenue", "product_revenue"}:
            continue
        score = candidate_match_score(row, candidate, require_product_match=require_product_match)
        if score <= 0:
            continue
        scoped_score = score
        if candidate.get("universe_row_id") == row.get("universe_row_id"):
            scoped_score += 0.08
        elif candidate.get("universe_row_id"):
            scoped_score -= 0.06
        candidate_with_score = dict(candidate)
        candidate_with_score["match_score"] = round(min(1.0, scoped_score), 4)
        scored.append(candidate_with_score)
    if not scored:
        return None
    return sorted(scored, key=lambda item: (item["match_score"], source_priority(item), item["value"]), reverse=True)[0]


def candidate_match_score(row: dict[str, str], candidate: dict[str, Any], require_product_match: bool) -> float:
    name = str(candidate.get("name", ""))
    if not normalize_name(name):
        return 0.0
    fields = [
        row.get("reported_segment", ""),
        row.get("product_category", ""),
        row.get("product_family", ""),
        row.get("product_name", ""),
    ]
    if require_product_match:
        fields = [row.get("product_family", ""), row.get("product_name", "")]
    scores = [text_similarity(name, field) for field in fields if field]
    if not scores:
        return 0.0
    return max(scores)


def text_similarity(left: str, right: str) -> float:
    left_norm = normalize_name(left)
    right_norm = normalize_name(right)
    if not left_norm or not right_norm:
        return 0.0
    if left_norm == right_norm:
        return 1.0
    if left_norm in right_norm or right_norm in left_norm:
        shorter = min(len(left_norm), len(right_norm))
        longer = max(len(left_norm), len(right_norm))
        return 0.82 + 0.12 * (shorter / longer)
    left_tokens = set(left_norm.split())
    right_tokens = set(right_norm.split())
    if not left_tokens or not right_tokens:
        return 0.0
    overlap = len(left_tokens & right_tokens)
    jaccard = overlap / len(left_tokens | right_tokens)
    coverage = overlap / min(len(left_tokens), len(right_tokens))
    if coverage >= 0.8 and jaccard >= 0.35:
        return 0.78
    if jaccard >= 0.55:
        return 0.74
    if jaccard >= 0.40:
        return 0.62
    return 0.0


def source_priority(candidate: dict[str, Any]) -> int:
    origin = candidate.get("source_origin")
    source_type = candidate.get("numeric_source_type")
    if source_type == "product_or_service_revenue":
        return 5
    if origin == "filing_breakdown_table":
        return 4
    if source_type == "segment_revenue":
        return 3
    if source_type == "end_market_revenue":
        return 2
    return 1


def allocate_segment_value(
    row: dict[str, str],
    segment_value: float,
    catalog_scores: dict[tuple[str, str, str], tuple[float, float]],
) -> tuple[float, float, float, str]:
    key = (
        row.get("universe_row_id", ""),
        normalize_name(row.get("reported_segment", "")),
        normalize_name(row.get("product_name", "")),
    )
    product_score, segment_score_sum = catalog_scores.get(key, (1.0, 1.0))
    weight = product_score / segment_score_sum if segment_score_sum else 1.0
    mid = segment_value * weight
    return mid * 0.75, mid, mid * 1.25, f"allocated by product evidence strength weight={weight:.4f}."


def build_catalog_scores(rows: list[dict[str, str]]) -> dict[tuple[str, str, str], tuple[float, float]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row.get("universe_row_id", ""), normalize_name(row.get("reported_segment_guess", "")))].append(row)
    result = {}
    for (universe_id, segment), group in grouped.items():
        total = sum(safe_float(row.get("evidence_strength_score")) or 0.3 for row in group) or 1.0
        for row in group:
            key = (universe_id, segment, normalize_name(row.get("product_name", "")))
            result[key] = (safe_float(row.get("evidence_strength_score")) or 0.3, total)
    return result


def choose_market_candidate(row: dict[str, str], candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    scored = []
    for candidate in candidates:
        if candidate.get("ticker") != row.get("ticker"):
            continue
        if candidate.get("fiscal_year") and candidate.get("fiscal_year") != row.get("fiscal_year"):
            continue
        score = max(
            text_similarity(candidate.get("name", ""), row.get("product_category", "")),
            text_similarity(candidate.get("name", ""), row.get("product_family", "")),
        )
        if score >= 0.65:
            item = dict(candidate)
            item["score"] = score
            scored.append(item)
    return sorted(scored, key=lambda item: item["score"], reverse=True)[0] if scored else None


def choose_total_candidate(
    row: dict[str, str],
    candidates: list[dict[str, Any]],
    universe_product_counts: Counter,
) -> dict[str, Any] | None:
    if universe_product_counts.get(row.get("universe_row_id", ""), 0) != 1:
        return None
    for candidate in candidates:
        if (
            candidate.get("ticker") == row.get("ticker")
            and candidate.get("universe_row_id") == row.get("universe_row_id")
            and candidate.get("fiscal_year") == row.get("fiscal_year")
            and candidate.get("numeric_source_type") == "total_revenue"
        ):
            item = dict(candidate)
            item["match_score"] = 0.70
            return item
    return None


def completed_result(
    row: dict[str, str],
    candidate: dict[str, Any],
    method: str,
    low: float,
    mid: float,
    high: float,
    confidence: str,
    note: str,
) -> dict[str, str]:
    return {
        "numeric_source_found": "true",
        "numeric_source_type": candidate.get("numeric_source_type", ""),
        "numeric_source_name": candidate.get("name", ""),
        "numeric_source_url": candidate.get("source_url", ""),
        "numeric_source_table_label": candidate.get("table_label", ""),
        "numeric_source_value": f"{candidate.get('value', 0.0):.2f}",
        "numeric_source_currency": candidate.get("currency", "USD"),
        "source_match_confidence": f"{candidate.get('match_score', 0.0):.4f}",
        "backfill_method": method,
        "backfilled_revenue_low": f"{low:.2f}",
        "backfilled_revenue_mid": f"{mid:.2f}",
        "backfilled_revenue_high": f"{high:.2f}",
        "backfill_confidence_label": confidence,
        "backfill_note": note,
    }


def build_summary(
    targets: list[dict[str, str]],
    completed: list[dict[str, str]],
    unresolved: list[dict[str, str]],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "run_date": date.today().isoformat(),
        "target_decision": "NEEDS_NUMERIC_SOURCE_BEFORE_FILL",
        "target_rows": len(targets),
        "target_universe_rows": len({row.get("universe_row_id", "") for row in targets}),
        "target_tickers": len({row.get("ticker", "") for row in targets}),
        "numeric_candidates_loaded": len(candidates),
        "completed_rows": len(completed),
        "unresolved_rows": len(unresolved),
        "completed_rate": round(len(completed) / len(targets), 4) if targets else 0,
        "completed_by_method": dict(Counter(row.get("backfill_method", "") for row in completed)),
        "completed_by_confidence": dict(Counter(row.get("backfill_confidence_label", "") for row in completed)),
        "completed_by_numeric_source_type": dict(Counter(row.get("numeric_source_type", "") for row in completed)),
        "unresolved_by_subsector": dict(Counter(row.get("subsector_code", "") for row in unresolved)),
        "integrated_queue_file": "manual_review_queue_with_numeric_backfill.csv",
        "important_rule": "Text-only evidence never creates a numeric revenue estimate; unresolved rows remain needs_more_research.",
    }


def build_integrated_queue(triage_rows: list[dict[str, str]], backfilled_targets: list[dict[str, str]]) -> list[dict[str, str]]:
    target_by_key = {target_key(row): row for row in backfilled_targets}
    integrated = []
    for row in triage_rows:
        output = dict(row)
        match = target_by_key.get(target_key(row))
        if not match:
            for field in BACKFILL_FIELDS:
                output.setdefault(field, "")
            integrated.append(output)
            continue
        output.update({field: match.get(field, "") for field in BACKFILL_FIELDS})
        apply_backfill_final_fields(output)
        integrated.append(output)
    return integrated


def apply_backfill_final_fields(row: dict[str, str]) -> None:
    if row.get("numeric_source_found") == "true":
        row["final_estimated_product_revenue_mid"] = row.get("backfilled_revenue_mid", "")
        row["final_method"] = row.get("backfill_method", "")
        row["final_confidence_label"] = row.get("backfill_confidence_label", "")
        row["final_manual_review_status"] = "no_review_needed" if row.get("backfill_confidence_label") == "high" else "review_recommended"
        row["resolution_note"] = row.get("backfill_note", "")
        row["codex_next_step"] = "Backfilled with numeric source; review confidence/source fields before promoting to final model table."
    elif row.get("numeric_source_found") == "false":
        row["final_method"] = "textual_prior_only"
        row["final_confidence_label"] = "needs_more_research"
        row["final_manual_review_status"] = "needs_more_research"
        row["resolution_note"] = row.get("backfill_note", "")
        row["codex_next_step"] = "Still unresolved: find an official numeric source, market-size/share source, or shipment/ASP source."


def target_key(row: dict[str, str]) -> tuple[str, str, str, str, str]:
    return (
        row.get("universe_row_id", ""),
        row.get("ticker", ""),
        row.get("fiscal_year", ""),
        row.get("reported_segment", ""),
        row.get("product_name", ""),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backfill numeric sources for manual review queue rows that need numeric evidence.")
    parser.add_argument("--triage-csv", default=str(DEFAULT_TRIAGE))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    return parser


def main() -> None:
    summary = run_backfill(build_parser().parse_args())
    print("Numeric source backfill complete.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
