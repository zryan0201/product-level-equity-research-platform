"""Run the complete Semiconductor subsector pipeline and validation."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_source_backed_full import build_source_backed_full
from build_semiconductor_source_backed_pilot import build_source_backed_pilot
from build_semiconductor_subsector_pipeline import build_semiconductor_pipeline
from build_semiconductor_review_decisions import build_review_decisions
from build_semiconductor_revenue_product_map import build_revenue_product_map
from merge_semiconductor_revenue_manual_overrides import build_revenue_manual_overrides
from assess_semiconductor_pipeline_quality import build_quality_assessment
from merge_semiconductor_human_judgments import build_human_judgment_registry
from build_semiconductor_nlp_retrieval import build_nlp_comparable_discovery
from validate_semiconductor_pipeline import print_audit, run_audit


def run_all() -> None:
    """Build base, pilot, full source-backed layer, then validate everything."""
    base_payload = build_semiconductor_pipeline()
    pilot_payload = build_source_backed_pilot()
    full_payload = build_source_backed_full()
    decisions_payload = build_review_decisions()
    revenue_manual_payload = build_revenue_manual_overrides()
    revenue_product_payload = build_revenue_product_map()
    quality_payload = build_quality_assessment()
    human_payload = build_human_judgment_registry()
    nlp_payload = build_nlp_comparable_discovery()
    human_payload = build_human_judgment_registry()
    audit = run_audit()
    print_audit(audit)
    if audit.failures:
        raise SystemExit(1)

    print("Complete Semiconductor pipeline written.")
    print("Primary company count:", base_payload["company_universe"]["primary_subsector_company_count"])
    print("Adjacent candidate count:", base_payload["company_universe"]["adjacent_product_service_candidate_count"])
    print("Pilot source-backed products:", pilot_payload["summary"]["product_count"])
    print("Full source-backed products:", full_payload["summary"]["product_count"])
    print("Full source-backed comparisons:", full_payload["summary"]["comparison_count"])
    print("Review decisions pending:", decisions_payload["pending_count"])
    print("Revenue manual overrides:", revenue_manual_payload["override_count"])
    print("Revenue/product map companies:", revenue_product_payload["company_count"])
    print("Revenue/product fallback companies:", revenue_product_payload["companies_with_heuristic_fallback"])
    print("Revenue/product quality average:", quality_payload["quality_score_average"])
    print("Human judgment pairs:", human_payload["pair_count"])
    print("NLP comparable candidates:", nlp_payload["summary"]["candidate_count"])
    print("NLP review queue:", nlp_payload["summary"]["review_queue_count"])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    run_all()


if __name__ == "__main__":
    main()
