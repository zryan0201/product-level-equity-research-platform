"""Import analyst NLP comparable review results for Electronic Components."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

try:
    import pandas as pd
except ImportError:  # pragma: no cover - handled at runtime with a clear message.
    pd = None

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parent))

from build_electronic_components_nlp_retrieval import NLP_CANDIDATES_PATH
from build_electronic_components_subsector_pipeline import ELECTRONIC_COMPONENTS_DIR, REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR
from semiconductor_peer_tiers import PEER_TIER_SCHEMA, count_peer_tiers, peer_tier_metadata

OUTPUTS_DIR = ELECTRONIC_COMPONENTS_DIR / "outputs"
MANUAL_EXPORTS_DIR = REVIEW_DIR / "manual_review_exports"
HUMAN_JUDGMENT_REGISTRY_CSV_PATH = REVIEW_DIR / "human_judgment_registry.csv"
HUMAN_JUDGMENT_REGISTRY_JSON_PATH = REVIEW_DIR / "human_judgment_registry.json"
HUMAN_VALIDATED_COMPARABLE_MAP_CSV_PATH = OUTPUTS_DIR / "human_validated_comparable_map.csv"
HUMAN_VALIDATED_COMPARABLE_MAP_JSON_PATH = OUTPUTS_DIR / "human_validated_comparable_map.json"

DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "manual_review_completed.xlsx"

TIER_POLICY = {
    "core_peer": {
        "manual_decision": "keep",
        "final_action": "include_as_core_peer",
        "include_as": "core_peer",
        "relationship_strength": "strong",
        "product_peer_eligible": True,
        "pipeline_weight": 1.0,
    },
    "partial_peer": {
        "manual_decision": "keep",
        "final_action": "include_as_partial_peer",
        "include_as": "partial_peer",
        "relationship_strength": "medium",
        "product_peer_eligible": True,
        "pipeline_weight": 0.65,
    },
    "adjacent_ecosystem": {
        "manual_decision": "keep",
        "final_action": "include_as_adjacent_ecosystem",
        "include_as": "adjacent_ecosystem",
        "relationship_strength": "weak",
        "product_peer_eligible": False,
        "pipeline_weight": 0.35,
    },
    "broad_reference": {
        "manual_decision": "keep",
        "final_action": "include_as_broad_reference",
        "include_as": "broad_reference",
        "relationship_strength": "weak",
        "product_peer_eligible": False,
        "pipeline_weight": 0.15,
    },
    "reject": {
        "manual_decision": "reject",
        "final_action": "reject_candidate",
        "include_as": "reject",
        "relationship_strength": "none",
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
    "comparability_level",
    "suggested_tag",
    "recommended_action",
    "review_reason",
    "source_files",
    "source_rows",
    "source_decisions",
    "source_include_as",
    "source_candidate_ids",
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


def build_human_judgment_registry(source_file: Path = DEFAULT_SOURCE_FILE, *, sheet_name: str = "Reviewed") -> dict[str, Any]:
    """Build pair-level EC human judgment registry from analyst-completed review workbook."""
    if pd is None:
        raise RuntimeError("pandas is required to read the analyst review workbook.")
    ensure_excel_dependencies(source_file)
    if not source_file.exists():
        raise FileNotFoundError(f"Manual review workbook not found: {source_file}")

    copied_source_path = copy_source_workbook(source_file)
    frame = pd.read_excel(source_file, sheet_name=sheet_name, dtype=str, keep_default_na=False).fillna("")
    raw_records = [
        normalize_review_row(row.to_dict(), source_file=copied_source_path.name, source_row=index + 2)
        for index, row in frame.iterrows()
    ]
    raw_records = [record for record in raw_records if record]

    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in raw_records:
        grouped.setdefault(record["canonical_pair_key"], []).append(record)

    registry_records = [
        merge_pair_records(pair_key, records)
        for pair_key, records in sorted(grouped.items())
    ]
    conflict_count = sum(1 for record in registry_records if record["conflict_status"] == "conflict")
    payload = {
        "registry_id": "electronic_components_human_comparable_judgment_registry",
        "status": "generated_from_analyst_review_workbook",
        "source_policy": (
            "Judgments are pair-level and product/service-level. Directional NLP rows are collapsed to "
            "canonical ticker pairs, and analyst peer tiers override model-inferred tiers on refresh."
        ),
        "source_files": [
            {
                "path": str(copied_source_path.relative_to(BASE_DIR)),
                "source_path": str(source_file),
                "sheet_name": sheet_name,
                "row_count": len(raw_records),
            }
        ],
        "raw_row_count": len(raw_records),
        "pair_count": len(registry_records),
        "conflict_count": conflict_count,
        "decision_counts": count_values(registry_records, "manual_decision"),
        "final_action_counts": count_values(registry_records, "final_action"),
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "peer_tier_counts": count_peer_tiers(registry_records),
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


def normalize_review_row(row: dict[str, Any], *, source_file: str, source_row: int) -> dict[str, Any] | None:
    """Normalize one completed NLP review workbook row."""
    anchor_ticker = normalize_ticker(row.get("anchor_ticker", ""))
    peer_ticker = normalize_ticker(row.get("peer_ticker", ""))
    if not anchor_ticker or not peer_ticker:
        return None

    peer_tier = normalize_peer_tier(row)
    policy = TIER_POLICY[peer_tier]
    manual_decision = clean_code(row.get("human_review_decision", "")) or policy["manual_decision"]
    if peer_tier == "reject":
        manual_decision = "reject"
    elif manual_decision not in {"keep", "reject"}:
        manual_decision = policy["manual_decision"]

    return {
        "canonical_pair_key": canonical_pair_key(anchor_ticker, peer_ticker),
        "ticker_a": min(anchor_ticker, peer_ticker),
        "ticker_b": max(anchor_ticker, peer_ticker),
        "manual_decision": manual_decision,
        "final_action": clean_cell(row.get("human_final_action", "")) or policy["final_action"],
        "include_as": clean_cell(row.get("human_include_as", "")) or policy["include_as"],
        "relationship_strength": clean_cell(row.get("human_relationship_strength", "")) or policy["relationship_strength"],
        "peer_tier": peer_tier,
        "product_peer_eligible": parse_bool(row.get("human_product_peer_eligible", ""), policy["product_peer_eligible"]),
        "pipeline_weight": parse_float(row.get("human_pipeline_weight", ""), policy["pipeline_weight"]),
        "review_confidence": clean_cell(row.get("human_review_confidence", "")),
        "comparability_level": clean_cell(row.get("human_comparability_level", "")),
        "suggested_tag": clean_cell(row.get("human_suggested_tag", "")),
        "recommended_action": clean_cell(row.get("decision", "")),
        "review_reason": clean_cell(row.get("human_review_reason", "") or row.get("notes", "") or row.get("reason", "")),
        "source_file": source_file,
        "source_row": str(source_row),
        "source_decision": clean_cell(row.get("decision", "")),
        "source_include_as": clean_cell(row.get("human_include_as", "")),
        "source_candidate_id": clean_cell(row.get("candidate_id", "")),
    }


def normalize_peer_tier(row: dict[str, Any]) -> str:
    """Resolve workbook include/action fields to the peer-tier taxonomy."""
    include_as = clean_code(row.get("human_include_as", ""))
    if include_as in TIER_POLICY:
        return include_as
    final_action = clean_code(row.get("human_final_action", ""))
    if "core" in final_action:
        return "core_peer"
    if "partial" in final_action:
        return "partial_peer"
    if "adjacent" in final_action:
        return "adjacent_ecosystem"
    if "broad" in final_action:
        return "broad_reference"
    if "reject" in final_action:
        return "reject"
    decision = clean_code(row.get("decision", ""))
    return "reject" if decision == "reject" else "partial_peer"


def merge_pair_records(pair_key: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge directional review rows into one canonical pair judgment."""
    tier_values = unique_values(record["peer_tier"] for record in records)
    decision_values = unique_values(record["manual_decision"] for record in records)
    conflict_status = "none" if len(tier_values) == 1 and len(decision_values) == 1 else "conflict"
    peer_tier = tier_values[0] if len(tier_values) == 1 else "reject"
    policy = TIER_POLICY[peer_tier]
    ticker_a, ticker_b = pair_key.split("-")
    tier_metadata = peer_tier_metadata(peer_tier)
    product_peer_eligible_values = [record["product_peer_eligible"] for record in records]
    pipeline_weights = [record["pipeline_weight"] for record in records]
    return {
        "canonical_pair_key": pair_key,
        "ticker_a": ticker_a,
        "ticker_b": ticker_b,
        "manual_decision": decision_values[0] if len(decision_values) == 1 else "conflict_mixed",
        "final_action": join_unique(record["final_action"] for record in records) or policy["final_action"],
        "include_as": join_unique(record["include_as"] for record in records) or policy["include_as"],
        "relationship_strength": join_unique(record["relationship_strength"] for record in records) or policy["relationship_strength"],
        "peer_tier": tier_metadata["peer_tier"],
        "peer_tier_rank": tier_metadata["peer_tier_rank"],
        "peer_tier_label": tier_metadata["peer_tier_label"],
        "product_peer_eligible": any(product_peer_eligible_values),
        "pipeline_weight": max(pipeline_weights) if pipeline_weights else policy["pipeline_weight"],
        "review_confidence": join_unique(record["review_confidence"] for record in records),
        "comparability_level": join_unique(record["comparability_level"] for record in records),
        "suggested_tag": join_unique(record["suggested_tag"] for record in records),
        "recommended_action": join_unique(record["recommended_action"] for record in records),
        "review_reason": join_unique(record["review_reason"] for record in records),
        "source_files": join_unique(record["source_file"] for record in records),
        "source_rows": join_unique(f"{record['source_file']}:{record['source_row']}" for record in records),
        "source_decisions": join_unique(record["source_decision"] for record in records),
        "source_include_as": join_unique(record["source_include_as"] for record in records),
        "source_candidate_ids": join_unique(record["source_candidate_id"] for record in records),
        "duplicate_count": len(records),
        "conflict_status": conflict_status,
    }


def build_validated_comparable_map(registry_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Join human judgments to current EC NLP candidates for product-level search."""
    candidates = []
    if NLP_CANDIDATES_PATH.exists():
        candidates = load_json(NLP_CANDIDATES_PATH).get("candidate_records", [])

    candidates_by_pair: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        pair_key = canonical_pair_key(candidate.get("anchor_ticker", ""), candidate.get("peer_ticker", ""))
        candidates_by_pair.setdefault(pair_key, []).append(candidate)

    pair_records = []
    company_index: dict[str, list[dict[str, Any]]] = {}
    for registry_record in registry_records:
        pair_candidates = candidates_by_pair.get(registry_record["canonical_pair_key"], [])
        best_candidate = best_candidate_for_pair(pair_candidates)
        pair_record = validated_pair_record(registry_record, pair_candidates, best_candidate)
        pair_records.append(pair_record)
        for ticker in (registry_record["ticker_a"], registry_record["ticker_b"]):
            company_index.setdefault(ticker, []).append(company_index_record(ticker, registry_record, best_candidate))

    payload = {
        "map_id": "electronic_components_human_validated_comparable_map",
        "status": "generated_from_human_judgment_registry",
        "peer_tier_schema": PEER_TIER_SCHEMA,
        "pair_count": len(pair_records),
        "peer_tier_counts": count_peer_tiers(pair_records),
        "core_peer_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "core_peer"),
        "partial_peer_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "partial_peer"),
        "product_peer_eligible_pair_count": sum(1 for record in pair_records if record["product_peer_eligible"] is True),
        "adjacent_reference_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "adjacent_ecosystem"),
        "broad_reference_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "broad_reference"),
        "excluded_pair_count": sum(1 for record in pair_records if record["peer_tier"] == "reject"),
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
    risk_flags = sorted({flag for candidate in pair_candidates for flag in candidate.get("risk_flags", [])})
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
        "matches_existing_rule_candidate": any(candidate.get("matches_existing_rule_candidate", False) for candidate in pair_candidates),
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


def ensure_excel_dependencies(source_file: Path) -> None:
    """Make openpyxl importable for system Python runs."""
    if source_file.suffix.lower() not in {".xlsx", ".xlsm"}:
        return
    try:
        import openpyxl  # noqa: F401

        return
    except ImportError:
        pass

    bundled_site_packages = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "python"
        / "lib"
        / "python3.12"
        / "site-packages"
    )
    if bundled_site_packages.exists() and str(bundled_site_packages) not in sys.path:
        sys.path.append(str(bundled_site_packages))

    try:
        import openpyxl  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to read the analyst review workbook.") from exc


def copy_source_workbook(source_file: Path) -> Path:
    """Copy the analyst workbook into the EC review archive."""
    MANUAL_EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    target = MANUAL_EXPORTS_DIR / source_file.name
    if source_file.resolve() != target.resolve():
        shutil.copy2(source_file, target)
    return target


def canonical_pair_key(left: str, right: str) -> str:
    """Build a directionless ticker-pair key."""
    return "-".join(sorted([normalize_ticker(left), normalize_ticker(right)]))


def normalize_ticker(value: Any) -> str:
    """Normalize a ticker-like string."""
    return re.sub(r"[^A-Za-z0-9.]+", "", str(value or "")).upper()


def clean_cell(value: Any) -> str:
    """Normalize cell whitespace."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def clean_code(value: Any) -> str:
    """Normalize enum-like text."""
    return re.sub(r"\s+", "_", clean_cell(value).lower())


def parse_bool(value: Any, default: bool) -> bool:
    """Parse common spreadsheet booleans."""
    clean = clean_code(value)
    if clean in {"true", "yes", "1", "y"}:
        return True
    if clean in {"false", "no", "0", "n"}:
        return False
    return default


def parse_float(value: Any, default: float) -> float:
    """Parse numbers defensively."""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def unique_values(values: Any) -> list[str]:
    """Return non-empty unique values in first-seen order."""
    output = []
    seen = set()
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
    return dict(sorted(counts.items()))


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
    """Write CSV rows."""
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
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_file", nargs="?", type=Path, default=DEFAULT_SOURCE_FILE)
    parser.add_argument("--sheet", default="Reviewed")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_human_judgment_registry(args.source_file, sheet_name=args.sheet)
    print("Electronic Components human judgment registry written.")
    print("Raw source rows:", payload["raw_row_count"])
    print("Unique pair judgments:", payload["pair_count"])
    print("Conflicts:", payload["conflict_count"])
    print("Peer tiers:", payload["peer_tier_counts"])
    print("Output:", str(HUMAN_JUDGMENT_REGISTRY_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
