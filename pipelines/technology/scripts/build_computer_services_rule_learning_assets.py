"""Build manual-confirmation and rule-learning assets for Computer Services."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_computer_services_subsector_pipeline import COMPUTER_SERVICES_DIR
from import_computer_services_manual_review import clean, clean_code, clean_ticker, dedupe_text


TODAY = date.today().strftime("%Y%m%d")
FINAL_ALL_DATA = COMPUTER_SERVICES_DIR / "outputs" / "computer_services_final_all_data.csv"
FOLLOWUP_REVIEW = COMPUTER_SERVICES_DIR / "review" / "computer_services_scope_followup_review_completed_20260524.csv"
MACHINE_CONFIRMATION_REVIEW = COMPUTER_SERVICES_DIR / "review" / "computer_services_machine_classified_confirmation_completed_20260524.csv"
OUTPUT_DIR = COMPUTER_SERVICES_DIR / "review" / "machine_rule_learning"

CONFIRMATION_QUEUE_CSV = OUTPUT_DIR / f"computer_services_machine_classified_confirmation_queue_{TODAY}.csv"
RULE_CANDIDATES_CSV = OUTPUT_DIR / f"computer_services_rule_learning_candidates_{TODAY}.csv"
RULEBOOK_JSON = OUTPUT_DIR / f"computer_services_rulebook_seed_{TODAY}.json"
SUMMARY_JSON = OUTPUT_DIR / "computer_services_rule_learning_summary.json"

CONFIRMATION_QUEUE_FIELDS = [
    "review_priority",
    "ticker",
    "company_name",
    "rank",
    "market_cap_usd_approx",
    "current_effective_scope_status",
    "current_fit_status",
    "product_lane",
    "product_lane_label",
    "source_1_name",
    "source_1_revenue",
    "source_1_products",
    "source_2_name",
    "source_2_revenue",
    "source_2_products",
    "source_3_name",
    "source_3_revenue",
    "source_3_products",
    "product_entities",
    "product_entity_granularity_summary",
    "product_comparable_top_matches",
    "product_entity_comparable_top_matches",
    "llm_revenue_reasoning_result_summary",
    "machine_rule_if_confirmed",
    "review_question",
    "suggested_next_action",
    "reviewer_final_decision",
    "reviewer_corrected_fit_status",
    "reviewer_keep_in_active_display",
    "reviewer_business_lane",
    "reviewer_revenue_source_status",
    "reviewer_corrected_source_1_name",
    "reviewer_corrected_source_2_name",
    "reviewer_corrected_source_3_name",
    "reviewer_notes",
    "reviewer_source_url",
    "reviewer_completion_status",
]

RULE_CANDIDATE_FIELDS = [
    "rule_id",
    "rule_type",
    "rule_status",
    "trigger_terms",
    "expected_machine_action",
    "matched_review_count",
    "expected_outcome_count",
    "precision_seed",
    "outcome_counts",
    "example_tickers",
    "negative_example_tickers",
    "promotion_criteria",
    "validation_check",
    "human_review_requirement",
    "notes",
]

RULE_SPECS = [
    {
        "rule_id": "cs_scope_keep_cloud_hpc_hosting",
        "rule_type": "scope_classification",
        "trigger_terms": ["data center hosting", "cloud services", "hpc hosting", "gpu cloud", "cloud infrastructure"],
        "expected_outcomes": {"keep_core_peer", "keep_partial_peer"},
        "expected_machine_action": "keep_as_core_or_partial_computer_services_when revenue/source text confirms service delivery",
        "validation_check": "Require at least one source/revenue label containing hosting, cloud, HPC, data center, or managed infrastructure.",
    },
    {
        "rule_id": "cs_scope_keep_banking_payments_processing",
        "rule_type": "scope_classification",
        "trigger_terms": ["banking core processing", "payment processing", "card", "merchant", "financial transaction processing"],
        "expected_outcomes": {"keep_core_peer", "keep_partial_peer"},
        "expected_machine_action": "keep_as_core_or_partial_computer_services_for processing/integration/service revenue lanes",
        "validation_check": "Reject pure consumer banking or lender labels unless processing/infrastructure service revenue is explicit.",
    },
    {
        "rule_id": "cs_scope_keep_payroll_hcm_outsourcing",
        "rule_type": "scope_classification",
        "trigger_terms": ["payroll", "hcm", "human capital", "outsourced hr", "business process outsourcing"],
        "expected_outcomes": {"keep_core_peer", "keep_partial_peer"},
        "expected_machine_action": "keep_as_partial_or_core_when recurring platform/service fees are the main lane",
        "validation_check": "Require recurring fees, processing fees, implementation services, or outsourcing service revenue.",
    },
    {
        "rule_id": "cs_scope_adjacent_fintech_consumer_platform",
        "rule_type": "scope_classification",
        "trigger_terms": ["consumer fintech", "neobank", "digital asset exchange", "trading service", "lending platform"],
        "expected_outcomes": {"keep_adjacent_reference", "keep_broad_reference"},
        "expected_machine_action": "reference_only_unless service/infrastructure revenue is explicit",
        "validation_check": "Do not promote to active display from fintech platform wording alone.",
    },
    {
        "rule_id": "cs_scope_adjacent_research_advisory_conferences",
        "rule_type": "scope_classification",
        "trigger_terms": ["research", "advisory", "conferences", "insights", "subscription"],
        "expected_outcomes": {"keep_adjacent_reference", "keep_broad_reference"},
        "expected_machine_action": "reference_only_or_broad_reference_for research/advisory economics",
        "validation_check": "Keep consulting only if IT implementation/integration service is material and source-backed.",
    },
    {
        "rule_id": "cs_scope_exclude_non_service_or_unclear",
        "rule_type": "scope_classification",
        "trigger_terms": ["reject_not_computer_services", "not computer services", "do_not_use"],
        "expected_outcomes": {"exclude_from_scope"},
        "expected_machine_action": "exclude_from_active_and_reference_unless a later source proves Computer Services service revenue",
        "validation_check": "Keep audit trace but remove from display and comparable anchors.",
    },
    {
        "rule_id": "cs_revenue_do_not_use_non_operating_numeric",
        "rule_type": "revenue_source_validation",
        "trigger_terms": [
            "interest income",
            "lease",
            "customer deposit",
            "liability",
            "current portion",
            "related party",
            "other income",
        ],
        "expected_outcomes": {"do_not_use_numeric"},
        "expected_machine_action": "do_not_use_numeric_for_product_or_revenue_breakdown",
        "validation_check": "Numeric values from balance-sheet, financing, lease, or non-operating rows must not feed product/revenue model.",
    },
    {
        "rule_id": "cs_revenue_replace_extracted_source_scaffold",
        "rule_type": "revenue_source_validation",
        "trigger_terms": ["replace_extracted_sources"],
        "expected_outcomes": {"replace_extracted_sources"},
        "expected_machine_action": "replace_machine_top3_with_reviewer_corrected_source_names",
        "validation_check": "Corrected source names should be preferred over noisy filing table rows.",
    },
    {
        "rule_id": "cs_product_entity_noise_filter",
        "rule_type": "product_entity_cleaning",
        "trigger_terms": [
            "transferred over time",
            "related party",
            "customer deposits",
            "current portion",
            "technology and development",
            "sales and marketing",
            "not computer services",
        ],
        "expected_outcomes": {"filter_noise"},
        "expected_machine_action": "remove_from_product_entities_and_named_product_layer",
        "validation_check": "Noise terms should not appear in product_entities, named_products, or entity comparable anchors.",
    },
    {
        "rule_id": "cs_comparable_tier_core_partial_only_active",
        "rule_type": "comparable_tier_policy",
        "trigger_terms": ["core_peer", "partial_peer", "adjacent_ecosystem", "broad_reference", "exclude_out_of_scope"],
        "expected_outcomes": {"tier_policy"},
        "expected_machine_action": "core/partial feed active display; adjacent/broad feed reference; reject excluded",
        "validation_check": "Active display contains core/partial only; adjacent and broad do not become comparable anchors.",
    },
]


def build_rule_learning_assets() -> dict[str, Any]:
    """Build review queue and seed rulebook from current final data plus manual labels."""
    final_rows = load_csv(FINAL_ALL_DATA)
    manual_label_rows = load_manual_label_rows()
    queue_rows = build_confirmation_queue(final_rows)
    write_csv(CONFIRMATION_QUEUE_CSV, queue_rows, CONFIRMATION_QUEUE_FIELDS)

    rule_rows = build_rule_candidate_rows(manual_label_rows)
    write_csv(RULE_CANDIDATES_CSV, rule_rows, RULE_CANDIDATE_FIELDS)

    rulebook = build_rulebook_json(rule_rows)
    write_json(RULEBOOK_JSON, rulebook)

    summary = {
        "asset_id": "computer_services_rule_learning_assets_v1",
        "status": "generated",
        "generated_at": date.today().isoformat(),
        "final_all_data": str(FINAL_ALL_DATA),
        "manual_label_files": [str(path) for path in manual_label_files()],
        "manual_label_row_count": len(manual_label_rows),
        "machine_classified_confirmation_queue_count": len(queue_rows),
        "rule_candidate_count": len(rule_rows),
        "auto_promotable_rule_count": sum(1 for row in rule_rows if row["rule_status"] == "auto_promotable_seed"),
        "needs_more_labels_rule_count": sum(1 for row in rule_rows if row["rule_status"] == "needs_more_labels"),
        "outputs": {
            "confirmation_queue_csv": str(CONFIRMATION_QUEUE_CSV),
            "rule_candidates_csv": str(RULE_CANDIDATES_CSV),
            "rulebook_seed_json": str(RULEBOOK_JSON),
        },
    }
    write_json(SUMMARY_JSON, summary)
    return summary


def build_confirmation_queue(final_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Create the manual confirmation queue for remaining machine-classified companies."""
    candidates = [
        row
        for row in final_rows
        if clean_code(row.get("effective_scope_status")) == "machine_classification_unreviewed"
    ]
    candidates.sort(key=lambda row: (priority_rank(row), safe_float(row.get("rank"), 999999)))
    return [confirmation_queue_row(row) for row in candidates]


def confirmation_queue_row(row: dict[str, str]) -> dict[str, str]:
    """Build one manual queue row."""
    return {
        "review_priority": machine_confirmation_priority(row),
        "ticker": clean_ticker(row.get("ticker")),
        "company_name": clean(row.get("company_name")),
        "rank": clean(row.get("rank")),
        "market_cap_usd_approx": clean(row.get("market_cap_usd_approx")),
        "current_effective_scope_status": clean(row.get("effective_scope_status")),
        "current_fit_status": clean(row.get("effective_fit_status") or row.get("subsector_fit_status")),
        "product_lane": clean(row.get("product_lane")),
        "product_lane_label": clean(row.get("product_lane_label")),
        "source_1_name": clean(row.get("source_1_name")),
        "source_1_revenue": clean(row.get("source_1_revenue")),
        "source_1_products": clean(row.get("source_1_products")),
        "source_2_name": clean(row.get("source_2_name")),
        "source_2_revenue": clean(row.get("source_2_revenue")),
        "source_2_products": clean(row.get("source_2_products")),
        "source_3_name": clean(row.get("source_3_name")),
        "source_3_revenue": clean(row.get("source_3_revenue")),
        "source_3_products": clean(row.get("source_3_products")),
        "product_entities": clean(row.get("product_entities")),
        "product_entity_granularity_summary": clean(row.get("product_entity_granularity_summary")),
        "product_comparable_top_matches": clean(row.get("product_comparable_top_matches")),
        "product_entity_comparable_top_matches": clean(row.get("product_entity_comparable_top_matches")),
        "llm_revenue_reasoning_result_summary": clean(row.get("llm_revenue_reasoning_result_summary")),
        "machine_rule_if_confirmed": suggested_rule_if_confirmed(row),
        "review_question": (
            "Confirm whether this company should be active Computer Services core/partial, reference-only adjacent/broad, "
            "or excluded. If source labels are wrong, replace top-3 source names."
        ),
        "suggested_next_action": "Fill reviewer_* columns; importer can convert the result into manual registry plus rule candidates.",
        "reviewer_final_decision": "",
        "reviewer_corrected_fit_status": "",
        "reviewer_keep_in_active_display": "",
        "reviewer_business_lane": "",
        "reviewer_revenue_source_status": "",
        "reviewer_corrected_source_1_name": "",
        "reviewer_corrected_source_2_name": "",
        "reviewer_corrected_source_3_name": "",
        "reviewer_notes": "",
        "reviewer_source_url": "",
        "reviewer_completion_status": "",
    }


def build_rule_candidate_rows(followup_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Evaluate seed rule specs against current manual labels."""
    output = []
    for spec in RULE_SPECS:
        matched = [row for row in followup_rows if rule_matches(spec, row)]
        expected = [row for row in matched if expected_outcome_match(spec, row)]
        precision = len(expected) / len(matched) if matched else 0.0
        status = rule_status(matched, precision, spec)
        output.append(
            {
                "rule_id": spec["rule_id"],
                "rule_type": spec["rule_type"],
                "rule_status": status,
                "trigger_terms": " | ".join(spec["trigger_terms"]),
                "expected_machine_action": spec["expected_machine_action"],
                "matched_review_count": str(len(matched)),
                "expected_outcome_count": str(len(expected)),
                "precision_seed": f"{precision:.4f}",
                "outcome_counts": outcome_counts(spec, matched),
                "example_tickers": " | ".join(row.get("ticker", "") for row in expected[:12]),
                "negative_example_tickers": " | ".join(row.get("ticker", "") for row in matched if row not in expected)[:240],
                "promotion_criteria": "support>=3 and precision_seed>=0.90; otherwise keep as candidate requiring human confirmation",
                "validation_check": spec["validation_check"],
                "human_review_requirement": "manual confirmation required before hard-promotion" if status != "auto_promotable_seed" else "spot-check before hard-promotion",
                "notes": rule_notes(spec, matched, expected, precision),
            }
        )
    return output


def rule_matches(spec: dict[str, Any], row: dict[str, str]) -> bool:
    """Return whether one rule spec matches a manual row."""
    rule_type = spec["rule_type"]
    if rule_type == "revenue_source_validation":
        status = clean_code(row.get("reviewer_revenue_source_status"))
        if any(outcome in status for outcome in spec["expected_outcomes"]):
            return True
    if rule_type == "comparable_tier_policy":
        return bool(clean(row.get("reviewer_comparable_tier")) or comparable_tier_from_fit(row))
    if rule_type == "product_entity_cleaning":
        haystack = row_text(row, include_review_notes=True)
    else:
        haystack = row_text(row, include_review_notes=False)
    return any(term.lower() in haystack for term in spec["trigger_terms"])


def expected_outcome_match(spec: dict[str, Any], row: dict[str, str]) -> bool:
    """Return whether one manual row supports the expected rule outcome."""
    if spec["rule_type"] == "revenue_source_validation":
        status = clean_code(row.get("reviewer_revenue_source_status"))
        return any(outcome in status for outcome in spec["expected_outcomes"])
    if spec["rule_type"] == "product_entity_cleaning":
        return True
    if spec["rule_type"] == "comparable_tier_policy":
        tier = clean_code(row.get("reviewer_comparable_tier")) or comparable_tier_from_fit(row)
        display = clean_code(row.get("reviewer_keep_in_active_display"))
        return (
            tier in {"core_peer", "partial_peer"} and display in {"yes_core", "yes_partial", "true"}
        ) or (
            tier in {"adjacent_ecosystem", "broad_reference"} and display in {"reference_only", "false"}
        ) or (
            tier == "exclude_out_of_scope" and display in {"no_exclude", "false"}
        )
    return normalized_final_decision(row) in spec["expected_outcomes"]


def rule_status(matched: list[dict[str, str]], precision: float, spec: dict[str, Any]) -> str:
    """Classify whether a seed rule can become active automatically."""
    if spec["rule_type"] in {"product_entity_cleaning", "comparable_tier_policy"}:
        return "auto_promotable_seed" if matched else "needs_more_labels"
    if len(matched) >= 3 and precision >= 0.9:
        return "auto_promotable_seed"
    if matched:
        return "candidate_needs_more_labels_or_guardrails"
    return "needs_more_labels"


def outcome_counts(spec: dict[str, Any], rows: list[dict[str, str]]) -> str:
    """Build outcome count summary for one rule."""
    if spec["rule_type"] == "revenue_source_validation":
        counter = Counter(clean_code(row.get("reviewer_revenue_source_status")) for row in rows)
    elif spec["rule_type"] == "comparable_tier_policy":
        counter = Counter(clean_code(row.get("reviewer_comparable_tier")) or comparable_tier_from_fit(row) for row in rows)
    else:
        counter = Counter(normalized_final_decision(row) for row in rows)
    return " | ".join(f"{key}:{value}" for key, value in sorted(counter.items()) if key)


def rule_notes(spec: dict[str, Any], matched: list[dict[str, str]], expected: list[dict[str, str]], precision: float) -> str:
    """Build a compact note for one rule row."""
    if not matched:
        return "No current follow-up rows matched; keep as future seed only."
    examples = dedupe_text(row.get("reviewer_business_lane", "") for row in expected)[:4]
    return (
        f"Matched {len(matched)} reviewed rows; {len(expected)} support expected action; "
        f"precision_seed={precision:.2%}. Example lanes: {' | '.join(examples)}"
    )


def build_rulebook_json(rule_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Build a JSON seed rulebook for future pipeline integration."""
    rules = []
    for row in rule_rows:
        rules.append(
            {
                "rule_id": row["rule_id"],
                "rule_type": row["rule_type"],
                "status": row["rule_status"],
                "trigger_terms": split_pipe(row["trigger_terms"]),
                "expected_machine_action": row["expected_machine_action"],
                "support": {
                    "matched_review_count": safe_int(row["matched_review_count"]),
                    "expected_outcome_count": safe_int(row["expected_outcome_count"]),
                    "precision_seed": safe_float(row["precision_seed"]),
                    "outcome_counts": row["outcome_counts"],
                    "example_tickers": split_pipe(row["example_tickers"]),
                    "negative_example_tickers": split_pipe(row["negative_example_tickers"]),
                },
                "promotion_criteria": row["promotion_criteria"],
                "validation_check": row["validation_check"],
                "human_review_requirement": row["human_review_requirement"],
                "notes": row["notes"],
            }
        )
    return {
        "rulebook_id": "computer_services_machine_rulebook_seed_v1",
        "status": "seed_generated_from_manual_followup_review",
        "generated_at": date.today().isoformat(),
        "source_policy": (
            "Manual confirmation is used as labeled feedback. Rules start as seed candidates; only high-support, "
            "high-precision rules should become automatic. All automatic actions must remain visible in audit fields."
        ),
        "promotion_policy": {
            "auto_promotable_seed": "May be moved into active machine validation after spot-check.",
            "candidate_needs_more_labels_or_guardrails": "Needs more manual labels or stricter guardrails before automation.",
            "needs_more_labels": "Do not automate; keep as review hint only.",
        },
        "rules": rules,
    }


def row_text(row: dict[str, str], *, include_review_notes: bool) -> str:
    """Build searchable row text for rule matching."""
    keys = [
        "company_name",
        "reviewer_business_lane",
        "reviewer_corrected_source_1_name",
        "reviewer_corrected_source_2_name",
        "reviewer_corrected_source_3_name",
        "source_1_name",
        "source_2_name",
        "source_3_name",
        "source_1_products",
        "source_2_products",
        "source_3_products",
        "product_entities",
        "reviewer_revenue_source_status",
        "reviewer_corrected_fit_status",
    ]
    if include_review_notes:
        keys.extend(["reviewer_notes", "manual_issue_note", "manual_evidence_summary"])
    return " ".join(clean(row.get(key)).lower() for key in keys)


def normalized_final_decision(row: dict[str, str]) -> str:
    """Normalize legacy and machine-confirmation final decisions to one vocabulary."""
    value = clean_code(row.get("reviewer_final_decision"))
    return {
        "confirmed_keep_core": "keep_core_peer",
        "confirmed_keep_partial": "keep_partial_peer",
        "corrected_keep_adjacent_reference": "keep_adjacent_reference",
    }.get(value, value)


def comparable_tier_from_fit(row: dict[str, str]) -> str:
    """Infer comparable tier from fit status when the explicit tier column is absent."""
    status = clean_code(row.get("reviewer_corrected_fit_status"))
    if status in {"core_subsector", "core_computer_services"}:
        return "core_peer"
    if status in {"partial_product_fit", "partial_computer_services"}:
        return "partial_peer"
    if status in {"adjacent_product_fit", "adjacent_ecosystem"}:
        return "adjacent_ecosystem"
    if status == "broad_reference":
        return "broad_reference"
    if status == "reject_not_computer_services":
        return "exclude_out_of_scope"
    return ""


def suggested_rule_if_confirmed(row: dict[str, str]) -> str:
    """Suggest what machine rule could learn if the row is confirmed."""
    source_text = " ".join(clean(row.get(key)).lower() for key in ["source_1_name", "source_2_name", "source_3_name"])
    if noisy_source_label(source_text):
        return "revenue_source_validation: corrected source names should replace noisy filing/table labels before scope automation."
    lane = clean(row.get("product_lane")).lower()
    text = " ".join(
        clean(row.get(key)).lower()
        for key in ["product_lane", "product_lane_label", "source_1_name", "source_2_name", "product_entities"]
    )
    if "business_process" in lane or any(term in text for term in ["payroll", "hcm", "outsourcing", "human capital"]):
        return "scope_keep_payroll_hcm_outsourcing if reviewer confirms recurring/service lane."
    if "cloud" in lane or any(term in text for term in ["cloud", "hosting", "hpc", "data center"]):
        return "scope_keep_cloud_hpc_hosting if reviewer confirms core/partial service revenue."
    if "payments" in lane or any(term in text for term in ["payment", "merchant", "card", "financial transaction"]):
        return "scope_keep_banking_payments_processing if reviewer confirms processing/service lane."
    return "new_rule_candidate: learn from reviewer business lane + corrected top-3 source names."


def machine_confirmation_priority(row: dict[str, str]) -> str:
    """Rank machine-classified rows for human confirmation."""
    source_text = " ".join(clean(row.get(key)).lower() for key in ["source_1_name", "source_2_name", "source_3_name"])
    if noisy_source_label(source_text):
        return "high_verify_source_scope"
    if clean(row.get("source_1_name")) and clean(row.get("source_2_name")) and clean(row.get("product_entities")):
        return "medium_confirm_machine_keep"
    if clean(row.get("source_1_name")):
        return "medium_verify_source_scope"
    return "high_research_missing_source_context"


def noisy_source_label(text: str) -> bool:
    """Return whether source labels look like non-revenue or table-scaffold noise."""
    return bool(
        re.search(
            r"\bborrowings?\b|\bspend volume\b|^segment$|'-|interest income|interest expense|"
            r"liabilit|current portion|customer deposit|related party|shareholder|stockholder|"
            r"operating income|net income|cost of revenue|"
            r"\bsegment\b|redemption of cryptocurrency|future contracts?|bitcoin earned|"
            r"fast-moving consumer goods|fmcg",
            text,
        )
    )


def priority_rank(row: dict[str, str]) -> int:
    """Sort high priority rows first."""
    priority = machine_confirmation_priority(row)
    return {"high_research_missing_source_context": 1, "medium_verify_source_scope": 2, "medium_confirm_machine_keep": 3}.get(priority, 9)


def split_pipe(value: str) -> list[str]:
    """Split pipe-delimited values."""
    return [item.strip() for item in str(value or "").split("|") if item.strip()]


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def manual_label_files() -> list[Path]:
    """Return manual label files currently available for rule learning."""
    return [path for path in [FOLLOWUP_REVIEW, MACHINE_CONFIRMATION_REVIEW] if path.exists()]


def load_manual_label_rows() -> list[dict[str, str]]:
    """Load all completed manual label rows used for rule learning."""
    rows = []
    for path in manual_label_files():
        for row in load_csv(path):
            item = dict(row)
            item["_manual_label_file"] = str(path)
            rows.append(item)
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def safe_float(value: Any, default: float = 0.0) -> float:
    """Parse float safely."""
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default


def safe_int(value: Any) -> int:
    """Parse int safely."""
    try:
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    summary = build_rule_learning_assets()
    print("Computer Services rule-learning assets written.")
    print("Machine-classified confirmation queue:", summary["machine_classified_confirmation_queue_count"])
    print("Rule candidates:", summary["rule_candidate_count"])
    print("Auto-promotable rule seeds:", summary["auto_promotable_rule_count"])
    print("Outputs:", summary["outputs"])


if __name__ == "__main__":
    main()
