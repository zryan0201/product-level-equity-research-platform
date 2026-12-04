"""Evaluate rule/NLP baseline vs LLM-assisted extraction signals.

This is a retrospective A/B test over completed Technology subsector outputs.

Arm A is the existing deterministic / NLP risk signal:
    - heuristic or fallback revenue extraction
    - low/medium revenue confidence
    - product entity review flags
    - NLP / revenue review queue flags

Arm B is the LLM-assisted filing/revenue reasoning signal:
    - LLM status is needs_update or insufficient_evidence
    - LLM recommends manual review
    - LLM confidence is below threshold

The benchmark target is human/manual review outcome from completed final CSVs.
This does not claim that LLM alone rewrites final rows; it measures whether LLM
is a better extraction QA / routing layer than the older rule/NLP signal.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


BASE_DIR = Path(__file__).resolve().parents[1]
TECHNOLOGY_DIR = BASE_DIR / "technology"
OUTPUT_DIR = TECHNOLOGY_DIR / "outputs" / "llm_ab_test"

FINAL_FILE_NAMES = {
    "semiconductors_final_all_data.csv",
    "electronic_components_final_all_data.csv",
    "production_technology_equipment_final_all_data.csv",
    "computer_hardware_final_all_data.csv",
    "electronic_office_equipment_final_all_data.csv",
    "computer_services_final_all_data.csv",
    "software_final_all_data.csv",
    "consumer_digital_services_final_all_data.csv",
}

KEEP_DECISIONS = {"keep_current", "keep_current_with_caveat"}
CURRENT_SCOPE_STATUSES = {"current_subsector_validated"}
LLM_BAD_STATUSES = {"needs_update", "insufficient_evidence"}
LOW_CONFIDENCE_VALUES = {"low", "medium", "medium_low", "manual_review", "manual_reviewed_low"}

COMPANY_LEVEL_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "manual_attention_target",
    "manual_non_core_target",
    "manual_quality_intervention_target",
    "a_rule_nlp_attention_flag",
    "a_rule_nlp_attention_reasons",
    "b_llm_attention_flag",
    "b_llm_attention_reasons",
    "llm_executed",
    "llm_revenue_reasoning_result_status",
    "llm_revenue_reasoning_result_confidence",
    "source_1_extraction_method",
    "source_1_confidence",
    "revenue_source_count",
    "named_product_count",
    "product_entity_count",
    "specific_product_entity_count",
    "model_or_sku_entity_count",
    "product_entity_description_quality",
    "product_entity_description_trace_coverage_rate",
    "nlp_candidate_count",
    "nlp_review_required_count",
    "human_validated_pair_count",
    "product_comparable_valid_peer_product_rate",
    "product_entity_comparable_valid_peer_entity_rate",
]

SUMMARY_FIELDS = [
    "metric_group",
    "metric",
    "population",
    "n",
    "arm_a_value",
    "arm_b_value",
    "absolute_lift",
    "relative_lift",
    "interpretation",
]

DETECTION_FIELDS = [
    "target",
    "population",
    "arm",
    "n",
    "tp",
    "fp",
    "fn",
    "tn",
    "precision",
    "recall",
    "f1",
    "flag_rate",
]


@dataclass(frozen=True)
class DetectionMetrics:
    target: str
    population: str
    arm: str
    n: int
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def flag_rate(self) -> float:
        return (self.tp + self.fp) / self.n if self.n else 0.0

    def as_row(self) -> dict[str, str]:
        return {
            "target": self.target,
            "population": self.population,
            "arm": self.arm,
            "n": str(self.n),
            "tp": str(self.tp),
            "fp": str(self.fp),
            "fn": str(self.fn),
            "tn": str(self.tn),
            "precision": f"{self.precision:.4f}",
            "recall": f"{self.recall:.4f}",
            "f1": f"{self.f1:.4f}",
            "flag_rate": f"{self.flag_rate:.4f}",
        }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = load_completed_rows()
    evaluated = [evaluate_row(row) for row in rows]

    write_csv(OUTPUT_DIR / "llm_vs_nlp_ab_test_company_level.csv", evaluated, COMPANY_LEVEL_FIELDS)

    detection_rows = build_detection_rows(evaluated)
    write_csv(
        OUTPUT_DIR / "llm_vs_nlp_ab_test_detection_metrics.csv",
        [row.as_row() for row in detection_rows],
        DETECTION_FIELDS,
    )

    summary_rows = build_summary_rows(evaluated, detection_rows)
    write_csv(OUTPUT_DIR / "llm_vs_nlp_ab_test_summary.csv", summary_rows, SUMMARY_FIELDS)

    examples = build_disagreement_examples(evaluated)
    write_csv(
        OUTPUT_DIR / "llm_vs_nlp_ab_test_disagreement_examples.csv",
        examples,
        COMPANY_LEVEL_FIELDS + ["disagreement_type"],
    )

    report = build_report(evaluated, detection_rows, summary_rows, examples)
    (OUTPUT_DIR / "llm_vs_nlp_ab_test_report.md").write_text(report, encoding="utf-8")
    write_json(
        OUTPUT_DIR / "llm_vs_nlp_ab_test_run_summary.json",
        {
            "status": "completed",
            "row_count": len(evaluated),
            "output_files": [
                "llm_vs_nlp_ab_test_company_level.csv",
                "llm_vs_nlp_ab_test_detection_metrics.csv",
                "llm_vs_nlp_ab_test_summary.csv",
                "llm_vs_nlp_ab_test_disagreement_examples.csv",
                "llm_vs_nlp_ab_test_report.md",
            ],
            "note": (
                "Retrospective A/B test using completed pipeline outputs. "
                "Arm A is deterministic/NLP risk routing; Arm B is LLM-assisted "
                "filing/revenue reasoning routing; manual review fields are the benchmark."
            ),
        },
    )

    print(f"rows: {len(evaluated)}")
    print(f"outputs: {OUTPUT_DIR.relative_to(BASE_DIR)}")


def load_completed_rows() -> list[dict[str, str]]:
    """Load one final all-data file per completed subsector."""
    files = [
        path
        for path in sorted((TECHNOLOGY_DIR / "sectors").glob("**/*_final_all_data.csv"))
        if path.name in FINAL_FILE_NAMES
        and "frontend_standardized_current" not in str(path)
        and "frontend_submission_ready" not in str(path)
        and "submission_package" not in str(path)
    ]
    rows: list[dict[str, str]] = []
    for path in files:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                row["_source_path"] = str(path.relative_to(BASE_DIR))
                rows.append({key: clean(value) for key, value in row.items()})
    return rows


def evaluate_row(row: dict[str, str]) -> dict[str, str]:
    """Build one company-level A/B evaluation row."""
    manual_decision = row.get("manual_accuracy_decision", "")
    manual_scope = row.get("manual_effective_scope_status", "")
    manual_attention_target = is_manual_attention_target(manual_decision, manual_scope)
    manual_non_core_target = manual_scope not in CURRENT_SCOPE_STATUSES if manual_scope else manual_attention_target
    manual_quality_intervention_target = is_manual_quality_intervention_target(row)

    a_flag, a_reasons = rule_nlp_attention_signal(row)
    b_flag, b_reasons = llm_attention_signal(row)
    llm_status = row.get("llm_revenue_reasoning_result_status", "")

    return {
        "subsector_code": row.get("subsector_code", ""),
        "subsector_label": row.get("subsector_label", ""),
        "ticker": row.get("ticker", ""),
        "company_name": row.get("company_name", ""),
        "manual_accuracy_decision": manual_decision,
        "manual_effective_scope_status": manual_scope,
        "manual_attention_target": bool_text(manual_attention_target),
        "manual_non_core_target": bool_text(manual_non_core_target),
        "manual_quality_intervention_target": bool_text(manual_quality_intervention_target),
        "a_rule_nlp_attention_flag": bool_text(a_flag),
        "a_rule_nlp_attention_reasons": " | ".join(a_reasons),
        "b_llm_attention_flag": bool_text(b_flag),
        "b_llm_attention_reasons": " | ".join(b_reasons),
        "llm_executed": bool_text(llm_status == "executed"),
        "llm_revenue_reasoning_result_status": llm_status,
        "llm_revenue_reasoning_result_confidence": row.get("llm_revenue_reasoning_result_confidence", ""),
        "source_1_extraction_method": row.get("source_1_extraction_method", ""),
        "source_1_confidence": row.get("source_1_confidence", ""),
        "revenue_source_count": row.get("revenue_source_count", ""),
        "named_product_count": row.get("named_product_count", ""),
        "product_entity_count": row.get("product_entity_count", ""),
        "specific_product_entity_count": row.get("specific_product_entity_count", ""),
        "model_or_sku_entity_count": row.get("model_or_sku_entity_count", ""),
        "product_entity_description_quality": row.get("product_entity_description_quality", ""),
        "product_entity_description_trace_coverage_rate": row.get("product_entity_description_trace_coverage_rate", ""),
        "nlp_candidate_count": row.get("nlp_candidate_count", ""),
        "nlp_review_required_count": row.get("nlp_review_required_count", ""),
        "human_validated_pair_count": row.get("human_validated_pair_count", ""),
        "product_comparable_valid_peer_product_rate": row.get("product_comparable_valid_peer_product_rate", ""),
        "product_entity_comparable_valid_peer_entity_rate": row.get("product_entity_comparable_valid_peer_entity_rate", ""),
    }


def is_manual_attention_target(manual_decision: str, manual_scope: str) -> bool:
    """Return whether human review says the row needs nontrivial correction/routing."""
    if manual_decision:
        return manual_decision not in KEEP_DECISIONS
    if manual_scope:
        return manual_scope not in CURRENT_SCOPE_STATUSES
    return False


def is_manual_quality_intervention_target(row: dict[str, str]) -> bool:
    """Return whether humans materially filled or corrected revenue/product/comparable evidence."""
    manual_decision = lower(row.get("manual_decision"))
    source_method = lower(row.get("source_1_extraction_method"))
    source_confidence = lower(row.get("source_1_confidence"))
    entity_flags = lower(row.get("product_entity_review_flags"))
    comparable_flags = lower(row.get("product_comparable_review_flags"))
    if row.get("manual_revenue_override_status"):
        return True
    if "manual_revenue" in manual_decision or "manual_revenue" in source_method:
        return True
    if "manual_review" in source_confidence:
        return True
    if "manual_review_entity_verified" in entity_flags:
        return True
    if "has_human_review_recommended_product_matches" in comparable_flags:
        return True
    if int_or_zero(row.get("human_validated_pair_count")) > 0:
        return True
    return False


def rule_nlp_attention_signal(row: dict[str, str]) -> tuple[bool, list[str]]:
    """Existing deterministic/NLP signal for rows that need attention."""
    reasons: list[str] = []
    method = lower(row.get("source_1_extraction_method"))
    confidence = lower(row.get("source_1_confidence"))
    review_flags = lower(row.get("review_queue_flags"))
    entity_flags = lower(row.get("product_entity_review_flags"))
    comparable_flags = lower(row.get("product_comparable_review_flags"))

    if any(token in method for token in ["heuristic", "fallback", "text_segment"]):
        reasons.append("weak_or_heuristic_revenue_method")
    if confidence.startswith("low"):
        reasons.append("low_source_confidence")
    if "critical:" in review_flags or "high:" in review_flags:
        reasons.append("high_priority_existing_review_queue_flag")
    if int_or_zero(row.get("nlp_review_required_count")) >= 3:
        reasons.append("multiple_nlp_candidates_need_review")
    if any(
        token in entity_flags
        for token in [
            "text_extracted_entity_review_recommended",
            "missing_product_evidence_path",
            "lane_definition_fallback",
            "noise",
        ]
    ):
        reasons.append("hard_product_entity_review_flag")
    if "has_product_without_peer_candidate" in comparable_flags:
        reasons.append("product_without_peer_candidate")

    return bool(reasons), reasons


def llm_attention_signal(row: dict[str, str]) -> tuple[bool, list[str]]:
    """LLM signal for rows that need attention."""
    reasons: list[str] = []
    status = lower(row.get("llm_revenue_reasoning_result_status"))
    flags = lower(row.get("llm_revenue_reasoning_result_flags"))
    confidence = float_or_none(row.get("llm_revenue_reasoning_result_confidence"))

    if status in LLM_BAD_STATUSES:
        reasons.append(f"llm_status_{status}")
    if "llm_recommends_manual_review" in flags:
        reasons.append("llm_recommends_manual_review")
    if "llm_identified_evidence_gaps" in flags:
        reasons.append("llm_identified_evidence_gaps")
    if confidence is not None and confidence < 0.75:
        reasons.append("llm_confidence_below_0_75")

    return bool(reasons), reasons


def build_detection_rows(rows: list[dict[str, str]]) -> list[DetectionMetrics]:
    """Build precision/recall/F1 rows for both arms."""
    outputs: list[DetectionMetrics] = []
    populations = {
        "all_completed_rows": rows,
        "llm_executed_rows": [row for row in rows if row["llm_executed"] == "true"],
        "manual_reviewed_rows": [
            row for row in rows if row.get("manual_accuracy_decision") or row.get("manual_effective_scope_status")
        ],
    }
    targets = {
        "manual_attention_target": "manual_attention_target",
        "manual_non_core_target": "manual_non_core_target",
        "manual_quality_intervention_target": "manual_quality_intervention_target",
    }
    arms = {
        "A_rule_nlp": "a_rule_nlp_attention_flag",
        "B_llm": "b_llm_attention_flag",
    }
    for population_name, population in populations.items():
        for target_name, target_col in targets.items():
            for arm_name, flag_col in arms.items():
                outputs.append(confusion_metrics(population, target_name, target_col, arm_name, flag_col, population_name))
    return outputs


def confusion_metrics(
    rows: list[dict[str, str]],
    target_name: str,
    target_col: str,
    arm_name: str,
    flag_col: str,
    population_name: str,
) -> DetectionMetrics:
    tp = fp = fn = tn = 0
    for row in rows:
        target = row.get(target_col) == "true"
        flag = row.get(flag_col) == "true"
        if target and flag:
            tp += 1
        elif not target and flag:
            fp += 1
        elif target and not flag:
            fn += 1
        else:
            tn += 1
    return DetectionMetrics(target_name, population_name, arm_name, len(rows), tp, fp, fn, tn)


def build_summary_rows(rows: list[dict[str, str]], metrics: list[DetectionMetrics]) -> list[dict[str, str]]:
    """Build compact A/B summary rows."""
    summary: list[dict[str, str]] = []
    metric_index = {(m.target, m.population, m.arm): m for m in metrics}

    for target in ["manual_attention_target", "manual_non_core_target", "manual_quality_intervention_target"]:
        for population in ["all_completed_rows", "llm_executed_rows", "manual_reviewed_rows"]:
            a = metric_index[(target, population, "A_rule_nlp")]
            b = metric_index[(target, population, "B_llm")]
            metric_group = (
                "manual_quality_intervention_detection"
                if target == "manual_quality_intervention_target"
                else "manual_correction_detection"
            )
            summary.extend(
                [
                    metric_row(
                        metric_group,
                        f"{target}_precision",
                        population,
                        a.n,
                        a.precision,
                        b.precision,
                        "Higher precision means fewer clean rows are sent to unnecessary review.",
                    ),
                    metric_row(
                        metric_group,
                        f"{target}_recall",
                        population,
                        a.n,
                        a.recall,
                        b.recall,
                        "Higher recall means more human-identified problem rows are caught.",
                    ),
                    metric_row(
                        metric_group,
                        f"{target}_f1",
                        population,
                        a.n,
                        a.f1,
                        b.f1,
                        "F1 balances precision and recall.",
                    ),
                    metric_row(
                        metric_group,
                        f"{target}_flag_rate",
                        population,
                        a.n,
                        a.flag_rate,
                        b.flag_rate,
                        "Lower flag rate is useful only if recall does not collapse.",
                    ),
                ]
            )

    summary.extend(build_coverage_summary(rows))
    return summary


def build_coverage_summary(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Build extraction-quality coverage summaries that do not need a gold label."""
    outputs: list[dict[str, str]] = []
    populations = {
        "all_completed_rows": rows,
        "llm_executed_rows": [row for row in rows if row["llm_executed"] == "true"],
    }
    for name, population in populations.items():
        n = len(population)
        outputs.append(metric_single("coverage", "source_1_name_coverage", name, n, rate_nonblank(population, "source_1_extraction_method"), "Rows with a source-1 extraction method."))
        outputs.append(metric_single("coverage", "top_3_revenue_source_name_coverage", name, n, top3_revenue_name_coverage(population), "Rows with source_1/source_2/source_3 names populated."))
        outputs.append(metric_single("coverage", "named_product_coverage", name, n, rate_int_positive(population, "named_product_count"), "Rows with at least one named product/family."))
        outputs.append(metric_single("coverage", "specific_product_entity_coverage", name, n, rate_int_positive(population, "specific_product_entity_count"), "Rows with a specific product/platform/SKU entity."))
        outputs.append(metric_single("coverage", "model_or_sku_entity_coverage", name, n, rate_int_positive(population, "model_or_sku_entity_count"), "Rows with explicit model/SKU-level entity."))
        outputs.append(metric_single("coverage", "clean_description_coverage", name, n, rate_contains(population, "product_entity_description_quality", "clean"), "Rows with cleaned one-sentence product descriptions."))
        outputs.append(metric_single("coverage", "entity_peer_coverage", name, n, rate_float_positive(population, "product_entity_comparable_valid_peer_entity_rate"), "Rows with valid entity-level peer coverage."))
        outputs.append(metric_single("coverage", "llm_executed_coverage", name, n, rate_equals(population, "llm_executed", "true"), "Rows with executed LLM reasoning."))
    return outputs


def metric_row(
    group: str,
    metric: str,
    population: str,
    n: int,
    arm_a: float,
    arm_b: float,
    interpretation: str,
) -> dict[str, str]:
    lift = arm_b - arm_a
    relative = lift / arm_a if arm_a else 0.0
    return {
        "metric_group": group,
        "metric": metric,
        "population": population,
        "n": str(n),
        "arm_a_value": f"{arm_a:.4f}",
        "arm_b_value": f"{arm_b:.4f}",
        "absolute_lift": f"{lift:.4f}",
        "relative_lift": f"{relative:.4f}",
        "interpretation": interpretation,
    }


def metric_single(group: str, metric: str, population: str, n: int, value: float, interpretation: str) -> dict[str, str]:
    return {
        "metric_group": group,
        "metric": metric,
        "population": population,
        "n": str(n),
        "arm_a_value": f"{value:.4f}",
        "arm_b_value": "",
        "absolute_lift": "",
        "relative_lift": "",
        "interpretation": interpretation,
    }


def build_disagreement_examples(rows: list[dict[str, str]], limit: int = 80) -> list[dict[str, str]]:
    """Export a manageable set of disagreement examples for inspection."""
    examples_by_type: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        target = row["manual_quality_intervention_target"] == "true"
        a_flag = row["a_rule_nlp_attention_flag"] == "true"
        b_flag = row["b_llm_attention_flag"] == "true"
        kind = ""
        if target and not a_flag and b_flag:
            kind = "llm_caught_manual_issue_a_missed"
        elif target and a_flag and not b_flag:
            kind = "rule_nlp_caught_manual_issue_llm_missed"
        elif not target and a_flag and not b_flag:
            kind = "llm_reduced_false_positive"
        elif not target and not a_flag and b_flag:
            kind = "llm_added_false_positive_or_conservative_review"
        if kind:
            item = dict(row)
            item["disagreement_type"] = kind
            examples_by_type[kind].append(item)
    examples: list[dict[str, str]] = []
    per_type_limit = max(1, limit // max(1, len(examples_by_type)))
    for kind in sorted(examples_by_type):
        examples.extend(examples_by_type[kind][:per_type_limit])
    return examples[:limit]


def build_report(
    rows: list[dict[str, str]],
    metrics: list[DetectionMetrics],
    summary_rows: list[dict[str, str]],
    examples: list[dict[str, str]],
) -> str:
    """Build a concise markdown report."""
    rows_by_subsector = Counter(row["subsector_label"] for row in rows)
    llm_executed = sum(row["llm_executed"] == "true" for row in rows)
    manual_attention = sum(row["manual_attention_target"] == "true" for row in rows)
    manual_non_core = sum(row["manual_non_core_target"] == "true" for row in rows)
    manual_quality = sum(row["manual_quality_intervention_target"] == "true" for row in rows)

    metric_lookup = {(m.target, m.population, m.arm): m for m in metrics}
    a = metric_lookup[("manual_attention_target", "llm_executed_rows", "A_rule_nlp")]
    b = metric_lookup[("manual_attention_target", "llm_executed_rows", "B_llm")]
    a_scope = metric_lookup[("manual_non_core_target", "llm_executed_rows", "A_rule_nlp")]
    b_scope = metric_lookup[("manual_non_core_target", "llm_executed_rows", "B_llm")]
    a_quality = metric_lookup[("manual_quality_intervention_target", "llm_executed_rows", "A_rule_nlp")]
    b_quality = metric_lookup[("manual_quality_intervention_target", "llm_executed_rows", "B_llm")]

    lines = [
        "# LLM vs Rule/NLP Extraction A/B Test",
        "",
        "## What This Test Measures",
        "",
        "This is a retrospective A/B test over completed Technology pipeline outputs. Arm A is the older deterministic/rule/NLP risk-routing signal. Arm B is the LLM-assisted filing/revenue reasoning signal. The benchmark target is the human/manual review decision already connected to the completed final CSVs.",
        "",
        "Important boundary: this does not prove that an unconstrained LLM should replace the pipeline. It measures whether LLM reasoning is a better QA and extraction-routing layer than rule/NLP-only signals.",
        "",
        "## Test Universe",
        "",
        f"- Total completed rows: {len(rows)}",
        f"- Rows with executed LLM reasoning: {llm_executed}",
        f"- Human/manual attention target rows: {manual_attention}",
        f"- Human/manual non-core or reroute target rows: {manual_non_core}",
        f"- Human/manual revenue/product/comparable intervention target rows: {manual_quality}",
        "",
        "Subsector row counts:",
    ]
    for label, count in sorted(rows_by_subsector.items()):
        lines.append(f"- {label}: {count}")

    lines.extend(
        [
            "",
            "## Main Result on LLM-Executed Rows",
            "",
            "| Target | Arm | Precision | Recall | F1 | Flag rate |",
            "|---|---:|---:|---:|---:|---:|",
            result_line("Manual attention", "Rule/NLP", a),
            result_line("Manual attention", "LLM", b),
            result_line("Manual non-core/reroute", "Rule/NLP", a_scope),
            result_line("Manual non-core/reroute", "LLM", b_scope),
            result_line("Manual extraction intervention", "Rule/NLP", a_quality),
            result_line("Manual extraction intervention", "LLM", b_quality),
            "",
            "## Interpretation",
            "",
        ]
    )

    if b.precision > a.precision:
        lines.append(f"- LLM has higher precision for manual-attention routing on executed rows ({b.precision:.1%} vs {a.precision:.1%}), so it is less noisy as a review trigger.")
    else:
        lines.append(f"- Rule/NLP has higher precision for manual-attention routing on executed rows ({a.precision:.1%} vs {b.precision:.1%}).")
    if b.recall > a.recall:
        lines.append(f"- LLM has higher recall for manual-attention routing ({b.recall:.1%} vs {a.recall:.1%}), so it catches more human-identified issues.")
    else:
        lines.append(f"- Rule/NLP has higher recall for manual-attention routing ({a.recall:.1%} vs {b.recall:.1%}).")
    lines.append("- The best product design is still hybrid: use NLP/rules for broad candidate recall, then use LLM for evidence-aware triage, explanation, and structured extraction validation.")
    lines.append("- LLM should not be allowed to invent revenue numbers. It should operate on retrieved official evidence and pass deterministic validators.")

    lines.extend(
        [
            "",
            "## Output Files",
            "",
            "- `llm_vs_nlp_ab_test_company_level.csv`: one row per company with A/B signals and benchmark labels.",
            "- `llm_vs_nlp_ab_test_detection_metrics.csv`: precision/recall/F1 for both arms.",
            "- `llm_vs_nlp_ab_test_summary.csv`: compact summary and coverage metrics.",
            "- `llm_vs_nlp_ab_test_disagreement_examples.csv`: examples where LLM and rule/NLP disagree.",
            "",
            "## Recommended Next Step",
            "",
            "Run a small live LLM extraction experiment on 30-50 rows where the current final table still depends on heuristic fallback or manual review. The live prompt should require JSON output, evidence snippets, source URLs, and validator-compatible fields. Then compare the new live LLM output to these same manual labels.",
            "",
        ]
    )
    return "\n".join(lines)


def result_line(target: str, arm: str, metric: DetectionMetrics) -> str:
    return (
        f"| {target} | {arm} | {metric.precision:.1%} | "
        f"{metric.recall:.1%} | {metric.f1:.1%} | {metric.flag_rate:.1%} |"
    )


def top3_revenue_name_coverage(rows: list[dict[str, str]]) -> float:
    if not rows:
        return 0.0
    covered = 0
    for row in rows:
        # source_1_extraction_method is always present in final CSVs; actual names are not
        # in COMPANY_LEVEL_FIELDS, so use revenue_source_count >= 3 as top-3 source coverage.
        if int_or_zero(row.get("revenue_source_count")) >= 3:
            covered += 1
    return covered / len(rows)


def rate_nonblank(rows: list[dict[str, str]], col: str) -> float:
    return sum(bool(row.get(col)) for row in rows) / len(rows) if rows else 0.0


def rate_int_positive(rows: list[dict[str, str]], col: str) -> float:
    return sum(int_or_zero(row.get(col)) > 0 for row in rows) / len(rows) if rows else 0.0


def rate_float_positive(rows: list[dict[str, str]], col: str) -> float:
    return sum(float_or_none(row.get(col)) not in {None, 0.0} for row in rows) / len(rows) if rows else 0.0


def rate_contains(rows: list[dict[str, str]], col: str, needle: str) -> float:
    return sum(needle in lower(row.get(col)) for row in rows) / len(rows) if rows else 0.0


def rate_equals(rows: list[dict[str, str]], col: str, value: str) -> float:
    return sum(row.get(col) == value for row in rows) / len(rows) if rows else 0.0


def clean(value: object) -> str:
    return " ".join(str(value or "").split())


def lower(value: object) -> str:
    return clean(value).lower()


def bool_text(value: bool) -> str:
    return "true" if value else "false"


def int_or_zero(value: object) -> int:
    try:
        return int(float(clean(value).replace(",", "")))
    except ValueError:
        return 0


def float_or_none(value: object) -> float | None:
    text = clean(value).replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def write_csv(path: Path, rows: Iterable[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
