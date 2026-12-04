"""Merge analyst comparable judgments into the Semiconductor pipeline."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_subsector_pipeline import REVIEW_DIR, SEMICONDUCTOR_DIR
from icb_technology_taxonomy import BASE_DIR
from semiconductor_peer_tiers import PEER_TIER_SCHEMA, count_peer_tiers, human_peer_tier, peer_tier_metadata

OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
HUMAN_JUDGMENT_REGISTRY_CSV_PATH = REVIEW_DIR / "human_judgment_registry.csv"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = REVIEW_DIR / "human_judgment_registry.json"
HUMAN_VALIDATED_COMPARABLE_MAP_CSV_PATH = OUTPUTS_DIR / "human_validated_comparable_map.csv"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = OUTPUTS_DIR / "human_validated_comparable_map.json"
NLP_CANDIDATES_PATH = OUTPUTS_DIR / "nlp_comparable_candidates.json"
MANUAL_JUDGMENT_INPUTS_DIR = SEMICONDUCTOR_DIR / "inputs" / "manual_judgments"

DEFAULT_SOURCE_FILES = [
    MANUAL_JUDGMENT_INPUTS_DIR / "semiconductor_final_batch_judgment.csv",
    MANUAL_JUDGMENT_INPUTS_DIR / "semiconductor_comparables_review_38_visible_rows.csv",
    MANUAL_JUDGMENT_INPUTS_DIR / "semiconductor_next_batch_judgment_only.csv",
    MANUAL_JUDGMENT_INPUTS_DIR / "semiconductor_review_diod_adi_to_latest.csv",
]

DECISION_POLICY = {
    "keep": {
        "final_action": "keep_product_peer",
        "include_as": "product_peer",
        "relationship_strength": "strong",
        "product_peer_eligible": True,
        "pipeline_weight": 1.0,
    },
    "keep_but_partial": {
        "final_action": "keep_partial_product_peer",
        "include_as": "partial_product_peer",
        "relationship_strength": "partial",
        "product_peer_eligible": True,
        "pipeline_weight": 0.65,
    },
    "reject_or_adjacent_only": {
        "final_action": "keep_adjacent_reference_only",
        "include_as": "adjacent_ecosystem_reference",
        "relationship_strength": "adjacent",
        "product_peer_eligible": False,
        "pipeline_weight": 0.25,
    },
    "reject_or_broad_only": {
        "final_action": "exclude_from_product_peers",
        "include_as": "broad_market_only",
        "relationship_strength": "broad",
        "product_peer_eligible": False,
        "pipeline_weight": 0.0,
    },
    "reject": {
        "final_action": "exclude",
        "include_as": "not_comparable",
        "relationship_strength": "none",
        "product_peer_eligible": False,
        "pipeline_weight": 0.0,
    },
    "special_case_not_independent_peer": {
        "final_action": "exclude_as_independent_peer",
        "include_as": "corporate_relationship_special_case",
        "relationship_strength": "special_case",
        "product_peer_eligible": False,
        "pipeline_weight": 0.0,
    },
}

REGISTRY_FIELDS = [
    "canonical_pair_key",
    "ticker_a",
    "ticker_b",
    "manual_decision",
    "final_action",
    "include_as",
    "relationship_strength",
    "peer_tier",
    "peer_tier_rank",
    "peer_tier_label",
    "product_peer_eligible",
    "pipeline_weight",
    "review_confidence",
    "product_function_comparable",
    "main_business_comparable",
    "comparability_level",
    "suggested_tag",
    "recommended_action",
    "review_reason",
    "source_files",
    "source_rows",
    "source_decisions",
    "duplicate_count",
    "conflict_status",
]

VALIDATED_MAP_FIELDS = [
    "canonical_pair_key",
    "ticker_a",
    "ticker_b",
    "manual_decision",
    "final_action",
    "include_as",
    "relationship_strength",
    "peer_tier",
    "peer_tier_rank",
    "peer_tier_label",
    "product_peer_eligible",
    "pipeline_weight",
    "review_confidence",
    "comparability_level",
    "suggested_tag",
    "review_reason",
    "representative_candidate_id",
    "representative_anchor_ticker",
    "representative_anchor_product_name",
    "representative_anchor_product_description",
    "representative_peer_ticker",
    "representative_peer_product_name",
    "representative_peer_product_description",
    "max_hybrid_score",
    "matches_existing_rule_candidate",
    "taxonomy_distance_values",
    "risk_flags",
    "comparison_basis",
]


def build_human_judgment_registry(
    source_files: list[Path] | None = None,
    *,
    allow_existing_fallback: bool = True,
    strict_sources: bool = False,
) -> dict[str, Any]:
    """Build the merged pair-level human judgment registry."""
    paths = source_files or DEFAULT_SOURCE_FILES
    source_status = source_file_status(paths)
    available_paths = [item["path"] for item in source_status if item["exists"]]
    if not available_paths:
        if allow_existing_fallback and HUMAN_JUDGMENT_REGISTRY_JSON_PATH.exists():
            return load_json(HUMAN_JUDGMENT_REGISTRY_JSON_PATH)
        if strict_sources:
            raise FileNotFoundError("No human judgment source CSV files were found.")

    if strict_sources:
        missing = [str(item["path"]) for item in source_status if not item["exists"]]
        if missing:
            raise FileNotFoundError(f"Missing human judgment source CSV files: {missing}")

    raw_records: list[dict[str, Any]] = []
    for path in available_paths:
        raw_records.extend(read_source_file(path))

    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in raw_records:
        grouped.setdefault(record["canonical_pair_key"], []).append(record)

    registry_records = [
        merge_pair_records(pair_key, records)
        for pair_key, records in sorted(grouped.items())
    ]
    decision_counts = count_values(registry_records, "manual_decision")
    final_action_counts = count_values(registry_records, "final_action")
    peer_tier_counts = count_peer_tiers(registry_records)
    conflict_count = sum(1 for record in registry_records if record["conflict_status"] == "conflict")

    payload = {
        "registry_id": "semiconductor_human_comparable_judgment_registry",
        "status": "generated_from_analyst_review_tables",
        "source_policy": (
            "Judgments are pair-level and product/service-level. A company can be kept as a comparable "
            "even when its overall ICB sector differs, if the reviewed product or service is comparable."
        ),
        "source_files": [
            {
                "path": str(item["path"]),
                "exists": item["exists"],
                "row_count": item.get("row_count", 0),
            }
            for item in source_status
        ],
        "raw_row_count": len(raw_records),
        "pair_count": len(registry_records),
        "conflict_count": conflict_count,
        "decision_counts": dict(sorted(decision_counts.items())),
        "final_action_counts": dict(sorted(final_action_counts.items())),
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "peer_tier_counts": peer_tier_counts,
        "records": registry_records,
    }
    write_json(HUMAN_JUDGMENT_REGISTRY_JSON_PATH, payload)
    write_csv(HUMAN_JUDGMENT_REGISTRY_CSV_PATH, registry_records, REGISTRY_FIELDS)
    comparable_map = build_validated_comparable_map(registry_records)
    payload["validated_comparable_map"] = {
        "path": str(HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH.relative_to(BASE_DIR)),
        "pair_count": comparable_map["pair_count"],
        "peer_tier_counts": comparable_map["peer_tier_counts"],
        "product_peer_eligible_pair_count": comparable_map["product_peer_eligible_pair_count"],
    }
    write_json(HUMAN_JUDGMENT_REGISTRY_JSON_PATH, payload)
    return payload


def source_file_status(paths: list[Path]) -> list[dict[str, Any]]:
    """Return availability and row counts for source CSVs."""
    status = []
    for path in paths:
        exists = path.exists()
        row_count = 0
        if exists:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                row_count = sum(1 for _ in csv.DictReader(handle))
        status.append({"path": path, "exists": exists, "row_count": row_count})
    return status


def read_source_file(path: Path) -> list[dict[str, Any]]:
    """Read one analyst CSV and normalize rows to a common shape."""
    records = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader, start=2):
            tickers = pair_tickers(row)
            if not tickers:
                continue
            ticker_a, ticker_b = tickers
            decision = normalize_decision(row.get("review_decision", ""))
            records.append(
                {
                    "canonical_pair_key": canonical_pair_key(ticker_a, ticker_b),
                    "ticker_a": min(ticker_a, ticker_b),
                    "ticker_b": max(ticker_a, ticker_b),
                    "manual_decision": decision,
                    "review_confidence": clean_cell(row.get("review_confidence", "")),
                    "product_function_comparable": product_function_value(row),
                    "main_business_comparable": clean_cell(row.get("main_business_comparable", "")),
                    "comparability_level": clean_cell(row.get("comparability_level", "")),
                    "suggested_tag": clean_cell(row.get("suggested_tag", "")),
                    "recommended_action": clean_cell(
                        row.get("suggested_action", "") or row.get("recommended_action", "")
                    ),
                    "review_reason": clean_cell(row.get("review_reason", "") or row.get("review_reason_short", "")),
                    "source_file": str(path),
                    "source_file_name": path.name,
                    "source_row": clean_cell(
                        row.get("source_row_num", "")
                        or row.get("row_no", "")
                        or row.get("original_order", "")
                        or str(index)
                    ),
                    "source_decision": decision,
                }
            )
    return records


def pair_tickers(row: dict[str, str]) -> tuple[str, str] | None:
    """Extract pair tickers from any of the source CSV schemas."""
    ticker_a = normalize_ticker(row.get("anchor_ticker", "") or row.get("ticker_a", ""))
    ticker_b = normalize_ticker(row.get("peer_ticker", "") or row.get("ticker_b", ""))
    if ticker_a and ticker_b:
        return ticker_a, ticker_b

    pair_value = (
        row.get("canonical_pair", "")
        or row.get("normalized_pair_key", "")
        or row.get("pair", "")
        or row.get("pair_direction", "")
    )
    tokens = [normalize_ticker(token) for token in re.split(r"[^A-Za-z0-9.]+", pair_value)]
    tokens = [token for token in tokens if token]
    if len(tokens) >= 2:
        return tokens[0], tokens[1]
    return None


def product_function_value(row: dict[str, str]) -> str:
    """Return product-function comparability, deriving it when source schema only has keep flag."""
    explicit = clean_cell(row.get("product_function_comparable", ""))
    if explicit:
        return explicit
    should_keep = clean_cell(row.get("should_keep_as_product_peer", "")).lower()
    if should_keep in {"yes", "true", "1", "y"}:
        return "yes"
    if should_keep in {"no", "false", "0", "n"}:
        return "no"
    return ""


def merge_pair_records(pair_key: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge duplicated source rows for one canonical ticker pair."""
    decisions = unique_values(record["manual_decision"] for record in records)
    if len(decisions) == 1 and decisions[0] in DECISION_POLICY:
        manual_decision = decisions[0]
        conflict_status = "none"
        policy = DECISION_POLICY[manual_decision]
    else:
        manual_decision = "conflict_mixed"
        conflict_status = "conflict"
        policy = {
            "final_action": "needs_reconciliation",
            "include_as": "needs_reconciliation",
            "relationship_strength": "unknown",
            "product_peer_eligible": False,
            "pipeline_weight": 0.0,
        }

    ticker_a, ticker_b = pair_key.split("-")
    tier_metadata = peer_tier_metadata(
        human_peer_tier(
            {
                "manual_decision": manual_decision,
                "include_as": policy["include_as"],
                "relationship_strength": policy["relationship_strength"],
            }
        )
    )
    return {
        "canonical_pair_key": pair_key,
        "ticker_a": ticker_a,
        "ticker_b": ticker_b,
        "manual_decision": manual_decision,
        "final_action": policy["final_action"],
        "include_as": policy["include_as"],
        "relationship_strength": policy["relationship_strength"],
        "peer_tier": tier_metadata["peer_tier"],
        "peer_tier_rank": tier_metadata["peer_tier_rank"],
        "peer_tier_label": tier_metadata["peer_tier_label"],
        "product_peer_eligible": policy["product_peer_eligible"],
        "pipeline_weight": policy["pipeline_weight"],
        "review_confidence": join_unique(record["review_confidence"] for record in records),
        "product_function_comparable": join_unique(record["product_function_comparable"] for record in records),
        "main_business_comparable": join_unique(record["main_business_comparable"] for record in records),
        "comparability_level": join_unique(record["comparability_level"] for record in records),
        "suggested_tag": join_unique(record["suggested_tag"] for record in records),
        "recommended_action": join_unique(record["recommended_action"] for record in records),
        "review_reason": join_unique(record["review_reason"] for record in records),
        "source_files": join_unique(record["source_file_name"] for record in records),
        "source_rows": join_unique(f"{record['source_file_name']}:{record['source_row']}" for record in records),
        "source_decisions": join_unique(record["source_decision"] for record in records),
        "duplicate_count": len(records),
        "conflict_status": conflict_status,
    }


def build_validated_comparable_map(registry_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Join human judgments to current NLP candidates for product-level search."""
    candidates = []
    if NLP_CANDIDATES_PATH.exists():
        candidates_payload = load_json(NLP_CANDIDATES_PATH)
        candidates = candidates_payload.get("candidate_records", [])

    candidates_by_pair: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        pair_key = canonical_pair_key(candidate.get("anchor_ticker", ""), candidate.get("peer_ticker", ""))
        candidates_by_pair.setdefault(pair_key, []).append(candidate)

    pair_records = []
    company_index: dict[str, list[dict[str, Any]]] = {}
    for registry_record in registry_records:
        pair_key = registry_record["canonical_pair_key"]
        pair_candidates = candidates_by_pair.get(pair_key, [])
        best_candidate = best_candidate_for_pair(pair_candidates)
        pair_record = validated_pair_record(registry_record, pair_candidates, best_candidate)
        pair_records.append(pair_record)
        for ticker in (registry_record["ticker_a"], registry_record["ticker_b"]):
            company_index.setdefault(ticker, []).append(
                company_index_record(ticker, registry_record, best_candidate)
            )

    payload = {
        "map_id": "semiconductor_human_validated_comparable_map",
        "status": "generated_from_human_judgment_registry",
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "pair_count": len(pair_records),
        "peer_tier_counts": count_peer_tiers(pair_records),
        "core_peer_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "core_peer"),
        "partial_peer_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "partial_peer"),
        "product_peer_eligible_pair_count": sum(
            1 for record in pair_records if record["product_peer_eligible"] is True
        ),
        "adjacent_reference_pair_count": sum(
            1 for record in pair_records if record["peer_tier"] == "adjacent_ecosystem"
        ),
        "broad_reference_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "broad_reference"),
        "excluded_pair_count": sum(
            1 for record in pair_records if record["peer_tier"] == "reject"
        ),
        "pair_records": pair_records,
        "company_index": {
            ticker: sorted(records, key=lambda item: (item["peer_tier_rank"], -item["pipeline_weight"], item["peer_ticker"]))
            for ticker, records in sorted(company_index.items())
        },
    }
    write_json(HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH, payload)
    write_csv(HUMAN_VALIDATED_COMPARABLE_MAP_CSV_PATH, pair_records, VALIDATED_MAP_FIELDS)
    return payload


def validated_pair_record(
    registry_record: dict[str, Any],
    pair_candidates: list[dict[str, Any]],
    best_candidate: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build one CSV/JSON row for the human-validated comparable map."""
    taxonomy_values = sorted({candidate.get("taxonomy_distance", "") for candidate in pair_candidates if candidate.get("taxonomy_distance")})
    risk_flags = sorted(
        {
            flag
            for candidate in pair_candidates
            for flag in candidate.get("risk_flags", [])
        }
    )
    return {
        "canonical_pair_key": registry_record["canonical_pair_key"],
        "ticker_a": registry_record["ticker_a"],
        "ticker_b": registry_record["ticker_b"],
        "manual_decision": registry_record["manual_decision"],
        "final_action": registry_record["final_action"],
        "include_as": registry_record["include_as"],
        "relationship_strength": registry_record["relationship_strength"],
        "peer_tier": registry_record["peer_tier"],
        "peer_tier_rank": registry_record["peer_tier_rank"],
        "peer_tier_label": registry_record["peer_tier_label"],
        "product_peer_eligible": registry_record["product_peer_eligible"],
        "pipeline_weight": registry_record["pipeline_weight"],
        "review_confidence": registry_record["review_confidence"],
        "comparability_level": registry_record["comparability_level"],
        "suggested_tag": registry_record["suggested_tag"],
        "review_reason": registry_record["review_reason"],
        "representative_candidate_id": best_candidate.get("candidate_id", "") if best_candidate else "",
        "representative_anchor_ticker": best_candidate.get("anchor_ticker", "") if best_candidate else "",
        "representative_anchor_product_name": best_candidate.get("anchor_product_name", "") if best_candidate else "",
        "representative_anchor_product_description": best_candidate.get("anchor_product_description", "") if best_candidate else "",
        "representative_peer_ticker": best_candidate.get("peer_ticker", "") if best_candidate else "",
        "representative_peer_product_name": best_candidate.get("peer_product_name", "") if best_candidate else "",
        "representative_peer_product_description": best_candidate.get("peer_product_description", "") if best_candidate else "",
        "max_hybrid_score": best_candidate.get("hybrid_score", "") if best_candidate else "",
        "matches_existing_rule_candidate": any(
            candidate.get("matches_existing_rule_candidate", False) for candidate in pair_candidates
        ),
        "taxonomy_distance_values": " | ".join(taxonomy_values),
        "risk_flags": " | ".join(risk_flags),
        "comparison_basis": best_candidate.get("comparison_basis", "") if best_candidate else "",
    }


def company_index_record(
    ticker: str,
    registry_record: dict[str, Any],
    best_candidate: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build one company-centric comparable entry."""
    peer_ticker = registry_record["ticker_b"] if ticker == registry_record["ticker_a"] else registry_record["ticker_a"]
    product_side = candidate_side_for_ticker(best_candidate, ticker) if best_candidate else {}
    peer_side = candidate_side_for_ticker(best_candidate, peer_ticker) if best_candidate else {}
    return {
        "peer_ticker": peer_ticker,
        "canonical_pair_key": registry_record["canonical_pair_key"],
        "manual_decision": registry_record["manual_decision"],
        "final_action": registry_record["final_action"],
        "include_as": registry_record["include_as"],
        "relationship_strength": registry_record["relationship_strength"],
        "peer_tier": registry_record["peer_tier"],
        "peer_tier_rank": registry_record["peer_tier_rank"],
        "peer_tier_label": registry_record["peer_tier_label"],
        "peer_tier_source": "human_judgment",
        "product_peer_eligible": registry_record["product_peer_eligible"],
        "pipeline_weight": registry_record["pipeline_weight"],
        "company_product_name": product_side.get("product_name", ""),
        "company_product_description": product_side.get("product_description", ""),
        "peer_product_name": peer_side.get("product_name", ""),
        "peer_product_description": peer_side.get("product_description", ""),
        "comparison_basis": best_candidate.get("comparison_basis", "") if best_candidate else "",
        "review_reason": registry_record["review_reason"],
    }


def candidate_side_for_ticker(candidate: dict[str, Any] | None, ticker: str) -> dict[str, str]:
    """Return product details for a ticker from a directional candidate."""
    if not candidate:
        return {}
    if candidate.get("anchor_ticker") == ticker:
        return {
            "product_name": candidate.get("anchor_product_name", ""),
            "product_description": candidate.get("anchor_product_description", ""),
        }
    if candidate.get("peer_ticker") == ticker:
        return {
            "product_name": candidate.get("peer_product_name", ""),
            "product_description": candidate.get("peer_product_description", ""),
        }
    return {}


def best_candidate_for_pair(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Choose the highest-score candidate as the representative row."""
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda candidate: (
            float(candidate.get("hybrid_score") or 0),
            bool(candidate.get("matches_existing_rule_candidate", False)),
        ),
        reverse=True,
    )[0]


def normalize_ticker(value: str) -> str:
    """Normalize a ticker-like string."""
    return re.sub(r"[^A-Za-z0-9.]+", "", str(value or "")).upper()


def normalize_decision(value: str) -> str:
    """Normalize one analyst decision value."""
    decision = re.sub(r"\s+", "_", clean_cell(value).lower())
    return decision or "missing_decision"


def canonical_pair_key(left: str, right: str) -> str:
    """Build a directionless ticker-pair key."""
    ticker_left = normalize_ticker(left)
    ticker_right = normalize_ticker(right)
    return "-".join(sorted([ticker_left, ticker_right]))


def clean_cell(value: Any) -> str:
    """Normalize CSV cell whitespace."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def unique_values(values: Any) -> list[str]:
    """Return non-empty unique values in first-seen order."""
    seen = set()
    output = []
    for value in values:
        clean = clean_cell(value)
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return output


def join_unique(values: Any) -> str:
    """Join unique values for CSV cells."""
    return " | ".join(unique_values(values))


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = str(record.get(field, ""))
        counts[value] = counts.get(value, 0) + 1
    return counts


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Write rows to CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field, "")) for field in fieldnames})


def csv_value(value: Any) -> str:
    """Convert values to CSV-friendly strings."""
    if isinstance(value, bool):
        return str(value).lower()
    return str(value)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-file",
        action="append",
        type=Path,
        dest="source_files",
        help="Analyst judgment CSV. Can be passed multiple times. Defaults to the four known local review files.",
    )
    parser.add_argument("--strict-sources", action="store_true", help="Fail if any source file is missing.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_human_judgment_registry(
        source_files=args.source_files,
        strict_sources=args.strict_sources,
    )
    print("Semiconductor human judgment registry written.")
    print("Raw source rows:", payload["raw_row_count"])
    print("Unique pair judgments:", payload["pair_count"])
    print("Conflicts:", payload["conflict_count"])
    print("Output:", str(HUMAN_JUDGMENT_REGISTRY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
