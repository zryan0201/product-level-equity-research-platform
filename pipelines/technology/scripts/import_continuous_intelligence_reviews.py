"""Import completed shadow review queues into durable human-label registries."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    CONTINUOUS_OUTPUT_DIR,
    read_csv,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)


TIERS = {"core_peer", "partial_peer", "adjacent_ecosystem", "broad_reference", "reject"}
PRODUCT_CLASSES = {"specific_product", "named_product_line", "product_category", "needs_review"}

COMPARABLE_LABEL_FIELDS = [
    "label_id",
    "match_id",
    "review_id",
    "ticker",
    "anchor_product",
    "peer_ticker",
    "peer_product",
    "human_tier",
    "human_note",
    "human_evidence_url",
    "reviewed_at",
    "imported_at",
    "source_file",
]

PRODUCT_LABEL_FIELDS = [
    "label_id",
    "candidate_id",
    "ticker",
    "company_name",
    "candidate_name",
    "candidate_description",
    "source_url",
    "human_decision",
    "reviewed_canonical_name",
    "reviewed_entity_class",
    "best_existing_product_id",
    "human_note",
    "reviewed_at",
    "imported_at",
    "source_file",
]


def import_reviews(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    comparable_review_csv: Path | None = None,
    product_review_csv: Path | None = None,
) -> dict[str, Any]:
    """Upsert valid human decisions; invalid or incomplete rows are rejected explicitly."""
    output_dir.mkdir(parents=True, exist_ok=True)
    imported_at = utc_now()
    summary: dict[str, Any] = {
        "status": "imported_to_shadow_registries_only",
        "imported_at": imported_at,
        "comparable_imported": 0,
        "comparable_rejected": 0,
        "product_imported": 0,
        "product_rejected": 0,
        "production_database_mutated": False,
    }

    if comparable_review_csv:
        current_queue = {
            row["review_id"]: row
            for row in read_csv(output_dir / "comparable_active_learning_review_queue.csv")
            if row.get("review_id")
        }
        current_queue.update(
            {
                row["review_id"]: row
                for row in read_csv(output_dir / "new_comparable_discovery_candidates.csv")
                if row.get("review_id")
            }
        )
        registry_path = output_dir / "human_comparable_label_registry.csv"
        registry = {
            row["match_id"]: row
            for row in read_csv(registry_path)
            if row.get("match_id")
        }
        rejected = []
        for submitted in read_csv(comparable_review_csv):
            review_id = str(submitted.get("review_id") or "")
            queue_row = current_queue.get(review_id, {})
            match_id = str(submitted.get("match_id") or queue_row.get("match_id") or "")
            tier = str(submitted.get("human_tier") or "").strip()
            if not review_id or not match_id or tier not in TIERS or not queue_row:
                rejected.append({**submitted, "rejection_reason": "unknown_review_id_match_id_or_invalid_human_tier"})
                continue
            registry[match_id] = {
                "label_id": stable_id("cmp_label", match_id),
                "match_id": match_id,
                "review_id": review_id,
                "ticker": queue_row.get("ticker", ""),
                "anchor_product": queue_row.get("anchor_product", ""),
                "peer_ticker": queue_row.get("peer_ticker", ""),
                "peer_product": queue_row.get("peer_product", ""),
                "human_tier": tier,
                "human_note": submitted.get("human_note", ""),
                "human_evidence_url": submitted.get("human_evidence_url", ""),
                "reviewed_at": submitted.get("reviewed_at") or imported_at,
                "imported_at": imported_at,
                "source_file": str(comparable_review_csv),
            }
        write_csv(registry_path, registry.values(), COMPARABLE_LABEL_FIELDS)
        write_csv(
            output_dir / "rejected_comparable_review_imports.csv",
            rejected,
            list(rejected[0]) if rejected else ["review_id", "rejection_reason"],
        )
        summary["comparable_imported"] = len(read_csv(comparable_review_csv)) - len(rejected)
        summary["comparable_rejected"] = len(rejected)
        summary["comparable_registry_count"] = len(registry)

    if product_review_csv:
        current_queue = {
            row["candidate_id"]: row
            for row in read_csv(output_dir / "new_product_candidate_queue.csv")
            if row.get("candidate_id")
        }
        registry_path = output_dir / "human_product_candidate_registry.csv"
        registry = {
            row["candidate_id"]: row
            for row in read_csv(registry_path)
            if row.get("candidate_id")
        }
        rejected = []
        valid_decisions = {"create_product", "add_alias", "reject"}
        for submitted in read_csv(product_review_csv):
            candidate_id = str(submitted.get("candidate_id") or "")
            queue_row = current_queue.get(candidate_id, {})
            decision = normalize_product_decision(submitted.get("human_decision", ""))
            entity_class = str(submitted.get("reviewed_entity_class") or "needs_review")
            existing_product_id = str(queue_row.get("best_existing_product_id") or "")
            invalid_alias = decision == "add_alias" and not existing_product_id
            if (
                not candidate_id
                or not queue_row
                or decision not in valid_decisions
                or entity_class not in PRODUCT_CLASSES
                or invalid_alias
            ):
                rejected.append({**submitted, "rejection_reason": "unknown_candidate_or_invalid_decision_class_or_alias_target"})
                continue
            registry[candidate_id] = {
                "label_id": stable_id("prd_label", candidate_id),
                "candidate_id": candidate_id,
                "ticker": queue_row.get("ticker", ""),
                "company_name": queue_row.get("company_name", ""),
                "candidate_name": queue_row.get("candidate_name", ""),
                "candidate_description": queue_row.get("candidate_description", ""),
                "source_url": queue_row.get("source_url", ""),
                "human_decision": decision,
                "reviewed_canonical_name": submitted.get("reviewed_canonical_name") or queue_row.get("candidate_name", ""),
                "reviewed_entity_class": entity_class,
                "best_existing_product_id": existing_product_id,
                "human_note": submitted.get("human_note", ""),
                "reviewed_at": submitted.get("reviewed_at") or imported_at,
                "imported_at": imported_at,
                "source_file": str(product_review_csv),
            }
        write_csv(registry_path, registry.values(), PRODUCT_LABEL_FIELDS)
        write_csv(
            output_dir / "rejected_product_review_imports.csv",
            rejected,
            list(rejected[0]) if rejected else ["candidate_id", "rejection_reason"],
        )
        summary["product_imported"] = len(read_csv(product_review_csv)) - len(rejected)
        summary["product_rejected"] = len(rejected)
        summary["product_registry_count"] = len(registry)

    write_json(output_dir / "human_review_import_summary.json", summary)
    return summary


def normalize_product_decision(value: Any) -> str:
    normalized = str(value or "").strip().lower().replace(" ", "_")
    if normalized in {"accept", "accepted", "approve", "approved", "create", "keep", "create_product"}:
        return "create_product"
    if normalized in {"alias", "add_alias", "merge_alias"}:
        return "add_alias"
    if normalized in {"reject", "rejected", "noise", "drop"}:
        return "reject"
    return normalized


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--comparable-review-csv", type=Path)
    parser.add_argument("--product-review-csv", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = import_reviews(
        output_dir=args.output_dir,
        comparable_review_csv=args.comparable_review_csv,
        product_review_csv=args.product_review_csv,
    )
    print("Continuous-intelligence reviews imported into shadow registries.")
    print(summary)


if __name__ == "__main__":
    main()
