from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .forecasting_v2 import build_company_revenue_forecasts, build_product_revenue_forecasts
from .official_numeric_evidence_v2 import (
    backfill_revenue_lanes_from_official_dimensions,
    build_annual_total_cross_source_validation,
    extract_official_numeric_evidence,
    extract_official_quarterly_numeric_evidence,
    merge_company_total_histories,
)
from .product_truth_adapter import build_revenue_lanes, map_verified_products_to_lanes, select_canonical_company_rows
from .revenue_intelligence_v2 import apply_allocation_coverage_policy
from .quality_audit_v2 import (
    build_exception_review_queue,
    build_machine_research_queue,
    run_quality_audit,
    snapshot_hashes,
)
from .revenue_intelligence_v2 import (
    build_company_total_rolling_ttm_anchors,
    build_constrained_product_revenue_estimates,
    build_strict_revenue_lane_anchors,
)
from .revenue_lane_llm import run_revenue_lane_llm_mapping
from .revenue_lane_llm_verifier import verify_revenue_lane_llm_promotions
from .specific_product_revenue_evidence import build_specific_revenue_evidence


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "technology" / "outputs" / "product_revenue_intelligence_v2_shadow"
DEFAULT_FILING_ROOT = PROJECT_ROOT / "data" / "raw" / "sec" / "filings"
DEFAULT_PROCESSED_SHADOW_STATUS = (
    PROJECT_ROOT / "technology" / "outputs" / "continuous_intelligence_v2_shadow" / "processed_source_refresh_status.csv"
)


def _write_frame(frame: pd.DataFrame, path: Path, parquet: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    if parquet:
        parquet_frame = frame.copy()
        for column in parquet_frame.select_dtypes(include="object").columns:
            values = parquet_frame[column].replace("", None)
            numeric = pd.to_numeric(values, errors="coerce")
            if int(numeric.notna().sum()) == int(values.notna().sum()):
                parquet_frame[column] = numeric
            else:
                parquet_frame[column] = values.astype("string")
        parquet_frame.to_parquet(path.with_suffix(".parquet"), index=False)


def _write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def _read_optional_frame(path: Path) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path, low_memory=False, keep_default_na=False, dtype=str)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def _validate_estimate_rows(estimates: pd.DataFrame) -> pd.DataFrame:
    frame = estimates.copy()
    low = pd.to_numeric(frame["estimated_product_revenue_low"], errors="coerce")
    mid = pd.to_numeric(frame["estimated_product_revenue_mid"], errors="coerce")
    high = pd.to_numeric(frame["estimated_product_revenue_high"], errors="coerce")
    numeric = mid.notna()
    invalid_interval = numeric & (low.isna() | high.isna() | low.gt(mid) | mid.gt(high) | low.lt(0))
    missing_source = numeric & ~frame["numeric_source_url"].fillna("").astype(str).str.startswith("https://")
    text_numeric = numeric & frame["method"].astype(str).str.contains("text", case=False, na=False)
    frame["validation_status"] = np.where(invalid_interval | missing_source | text_numeric, "fail", "pass")
    notes = []
    for interval_fail, source_fail, text_fail in zip(invalid_interval, missing_source, text_numeric):
        row_notes = []
        if interval_fail:
            row_notes.append("invalid_or_negative_estimate_interval")
        if source_fail:
            row_notes.append("numeric_estimate_missing_official_source_url")
        if text_fail:
            row_notes.append("text_only_method_created_numeric_value")
        notes.append(" | ".join(row_notes))
    frame["validation_notes"] = notes
    return frame


def _build_core_product_revenue_display(allocation_scenarios: pd.DataFrame) -> pd.DataFrame:
    core = allocation_scenarios[allocation_scenarios["row_type"].eq("verified_specific_product")].copy()
    for bound in ("low", "mid", "high"):
        source_column = f"estimated_product_revenue_{bound}"
        core[f"allocation_scenario_revenue_{bound}"] = core[source_column]
    unsafe = ~core["safe_for_core_product_revenue_display"].eq("yes")
    core_numeric_columns = [
        "estimated_product_revenue_low",
        "estimated_product_revenue_mid",
        "estimated_product_revenue_high",
        "estimated_product_revenue_percent_mid",
    ]
    core[core_numeric_columns] = core[core_numeric_columns].astype(object)
    core.loc[unsafe, core_numeric_columns] = ""
    core.loc[unsafe, "method"] = "parent_revenue_lane_context_product_share_not_disclosed"
    core.loc[unsafe, "direct_or_estimated"] = "not_estimated"
    core.loc[unsafe, "numeric_role"] = "parent_lane_revenue_context_only"
    core.loc[unsafe, "estimate_precision_tier"] = "no_core_product_revenue_number"
    return core


def _baseline_metrics(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    frame = pd.read_csv(path, low_memory=False, keep_default_na=False)
    mid = pd.to_numeric(frame.get("estimated_product_revenue_mid"), errors="coerce")
    total = pd.to_numeric(frame.get("total_revenue"), errors="coerce")
    comparison = frame.assign(_mid=mid, _total=total).groupby(["ticker", "fiscal_year"], dropna=False).agg(
        product_sum=("_mid", "sum"), total=("_total", "max")
    )
    ratio = comparison["product_sum"] / comparison["total"].replace(0, np.nan)
    return {
        "product_rows": len(frame),
        "company_count": int(frame["ticker"].nunique()),
        "numeric_product_rows": int(mid.notna().sum()),
        "validation_fail_rows": int(frame.get("validation_status", pd.Series(dtype=str)).eq("fail").sum()),
        "company_years_product_sum_above_105pct_total": int(ratio.gt(1.05).sum()),
        "specific_product_truth_enforced": False,
        "unallocated_residual_enforced": False,
    }


def _readme_text(summary: dict[str, Any]) -> str:
    return f"""# Product Revenue Intelligence v2 Shadow

This is an accuracy-first, non-destructive upgrade of the product revenue layer.

## What is included

- One canonical identity row per ticker across all eight completed technology subsectors.
- Official and LLM-guarded specific-product truth only.
- Closed-set product-to-revenue-lane mapping using hybrid TF-IDF retrieval plus an optional guarded LLM classifier.
- Strict TTM company revenue anchors built from four deduplicated, contiguous quarterly observations.
- Incremental live-shadow SEC ingestion that prefers a newer 10-K/20-F over the legacy cache and extracts current-quarter 10-Q facts separately.
- Explicit standard-period guards: nonstandard annual periods remain visible but cannot become 12-month anchors.
- Non-overlapping revenue-lane selection and source URLs.
- A core product table that never presents lane-allocation scenarios as reported product revenue.
- A separate constrained allocation-scenario table with low/mid/high ranges and an explicit unallocated residual.
- Four-quarter company forecasts selected by rolling-origin backtesting.
- Core product forecasts only for direct or independently modelled numeric product anchors, plus a separate scenario forecast file.
- A high-impact exception queue instead of universal manual review.

## Accuracy rules

1. Text evidence never creates a revenue number.
2. The LLM can only choose a supplied company revenue lane or return null.
3. A numeric estimate requires an official numeric source URL.
4. Overlapping revenue disclosures are not added together.
5. Product estimates plus the residual reconcile exactly to their selected revenue lane.
6. Forecasts are strictly after the training period and use rolling-origin evaluation.
7. Stable legacy outputs are hash-protected and are not overwritten.
8. A direct product amount requires an exact product name in a reconciled 90%-110% official XBRL ProductOrService partition.
9. A dual-pass LLM agreement cannot auto-promote a heuristic, fallback, or low-confidence revenue lane.

## Important limitation

When a company does not disclose product revenue and no market-share or units-times-ASP evidence exists, the product amount is an explicitly labeled constrained estimate. The unallocated residual prevents the system from pretending that the verified product catalog is exhaustive.

New filing and product evidence is first written to shadow outputs. Production promotion remains a separate explicit decision after both the continuous-intelligence and product-revenue contract audits pass.

## Current run

- Contract status: {summary.get('contract_status', '')}
- Required failures: {summary.get('required_failures', '')}
- Verified products: {summary.get('verified_product_count', '')}
- Core-display numeric verified-product estimates: {summary.get('numeric_verified_product_estimate_count', '')}
- Directional allocation-scenario product rows: {summary.get('allocation_scenario_numeric_count', '')}
- Company forecasts: {summary.get('forecast_company_count', '')}
- Human exception rows: {summary.get('human_exception_review_count', '')}
"""


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "universe": Path(args.universe),
        "verified_products": Path(args.verified_products),
        "coverage": Path(args.coverage),
        "quarterly_total": Path(args.quarterly_total),
        "baseline_estimates": Path(args.baseline_estimates),
        "external_market_data": Path(args.external_market_data),
        "allocation_coverage_policy": Path(args.allocation_coverage_policy),
    }
    protected_paths = [
        paths["universe"],
        paths["verified_products"],
        paths["coverage"],
        paths["quarterly_total"],
        paths["baseline_estimates"],
        paths["external_market_data"],
        paths["allocation_coverage_policy"],
        PROJECT_ROOT / "product_revenue_pipeline" / "data" / "output" / "run_summary.json",
        PROJECT_ROOT / "product_revenue_pipeline" / "data" / "output" / "manual_review_queue.csv",
    ]
    before_hashes = snapshot_hashes(protected_paths)

    universe = pd.read_csv(paths["universe"], low_memory=False, keep_default_na=False)
    verified_products = pd.read_csv(paths["verified_products"], low_memory=False, keep_default_na=False)
    coverage = pd.read_csv(paths["coverage"], low_memory=False, keep_default_na=False)
    quarterly_total = pd.read_csv(paths["quarterly_total"], low_memory=False, keep_default_na=False)
    external_market_data = pd.read_csv(paths["external_market_data"], low_memory=False, keep_default_na=False)

    canonical_companies, identity_audit = select_canonical_company_rows(universe)
    revenue_lanes = build_revenue_lanes(canonical_companies)
    previous_annual_totals = _read_optional_frame(output_dir / "official_annual_company_total_anchors.csv")
    previous_dimensional_facts = _read_optional_frame(output_dir / "official_dimensional_revenue_facts.csv")
    previous_extraction_issues = _read_optional_frame(output_dir / "official_numeric_extraction_issues.csv")
    processed_shadow_status = _read_optional_frame(Path(args.processed_shadow_status))
    (
        official_annual_totals,
        official_dimensional_facts,
        direct_product_evidence,
        official_extraction_issues,
        official_extraction_summary,
    ) = extract_official_numeric_evidence(
        canonical_companies,
        verified_products,
        Path(args.filing_root),
        previous_totals=previous_annual_totals,
        previous_dimensional_facts=previous_dimensional_facts,
        previous_issues=previous_extraction_issues,
        processed_shadow_status=processed_shadow_status,
        ticker_limit=args.official_extraction_ticker_limit,
    )
    previous_quarterly_totals = _read_optional_frame(output_dir / "official_quarterly_company_total_anchors.csv")
    previous_quarterly_facts = _read_optional_frame(output_dir / "official_quarterly_dimensional_revenue_facts.csv")
    previous_quarterly_issues = _read_optional_frame(output_dir / "official_quarterly_numeric_extraction_issues.csv")
    (
        official_quarterly_totals,
        official_quarterly_facts,
        quarterly_direct_product_evidence,
        official_quarterly_issues,
        official_quarterly_summary,
    ) = extract_official_quarterly_numeric_evidence(
        canonical_companies,
        verified_products,
        processed_shadow_status,
        previous_totals=previous_quarterly_totals,
        previous_dimensional_facts=previous_quarterly_facts,
        previous_issues=previous_quarterly_issues,
    )
    if not quarterly_direct_product_evidence.empty:
        direct_product_evidence = pd.concat(
            [direct_product_evidence, quarterly_direct_product_evidence], ignore_index=True, sort=False
        )
        direct_product_evidence["_period_end"] = pd.to_datetime(
            direct_product_evidence["period_end"], errors="coerce"
        )
        direct_product_evidence = direct_product_evidence.sort_values(
            ["verified_product_id", "_period_end", "direct_product_match_score"], kind="stable"
        ).drop_duplicates("verified_product_id", keep="last").drop(columns="_period_end").reset_index(drop=True)
    revenue_lanes, official_lane_backfills = backfill_revenue_lanes_from_official_dimensions(
        revenue_lanes, official_dimensional_facts
    )
    product_mappings_pre_llm = map_verified_products_to_lanes(
        verified_products, canonical_companies, revenue_lanes, coverage
    )
    pre_llm_auto_count = int(product_mappings_pre_llm["automation_decision"].str.startswith("auto_accepted").sum())
    if args.skip_llm:
        product_mappings = product_mappings_pre_llm.copy()
        product_mappings_classifier = product_mappings_pre_llm.copy()
        verifier_results = pd.DataFrame()
        llm_summary = {
            "status": "skipped_by_user",
            "rows_updated": 0,
            "important_guard": "No LLM call was made; deterministic retrieval outputs are preserved.",
        }
        verifier_summary = {"status": "skipped_by_user", "verified_promotions": 0}
    else:
        product_mappings_classifier, llm_summary = run_revenue_lane_llm_mapping(
            product_mappings_pre_llm,
            revenue_lanes,
            output_dir / "llm_cache" / "revenue_lane_mapping",
            batch_size=args.llm_batch_size,
            workers=args.llm_workers,
            limit=args.llm_limit,
            cache_only=getattr(args, "cache_only_llm", False),
        )
        product_mappings, verifier_results, verifier_summary = verify_revenue_lane_llm_promotions(
            product_mappings_classifier,
            product_mappings_pre_llm,
            revenue_lanes,
            output_dir / "llm_cache" / "revenue_lane_verification",
            batch_size=args.llm_batch_size,
            workers=args.llm_workers,
            cache_only=getattr(args, "cache_only_llm", False),
        )

    product_mappings = apply_allocation_coverage_policy(product_mappings, _read_optional_frame(paths["allocation_coverage_policy"]))
    quarterly_total_history, quarterly_conflicts = build_company_total_rolling_ttm_anchors(quarterly_total)
    annual_total_cross_source_validation = build_annual_total_cross_source_validation(
        official_annual_totals, quarterly_total_history
    )
    company_total_history, company_totals = merge_company_total_histories(
        quarterly_total_history, official_annual_totals
    )
    lane_anchors = build_strict_revenue_lane_anchors(revenue_lanes, company_totals, company_total_history)
    allocation_scenarios = build_constrained_product_revenue_estimates(
        product_mappings,
        lane_anchors,
        company_totals,
        external_market_data,
        direct_product_evidence=direct_product_evidence,
    )
    allocation_scenarios = _validate_estimate_rows(allocation_scenarios)
    core_product_revenue = _build_core_product_revenue_display(allocation_scenarios)

    company_forecasts, backtest_metrics, forecast_eligibility = build_company_revenue_forecasts(
        quarterly_total, forecast_horizon=args.forecast_horizon
    )
    product_forecast_scenarios = build_product_revenue_forecasts(allocation_scenarios, company_forecasts)
    safe_estimate_ids = set(core_product_revenue.loc[core_product_revenue["safe_for_core_product_revenue_display"].eq("yes"), "estimate_id"])
    product_forecasts = product_forecast_scenarios[
        product_forecast_scenarios.get("estimate_id", pd.Series(dtype=str)).isin(safe_estimate_ids)
    ].copy()
    review_queue = build_exception_review_queue(product_mappings, lane_anchors, identity_audit)
    machine_research_queue = build_machine_research_queue(product_mappings, lane_anchors, review_queue)

    after_hashes = snapshot_hashes(protected_paths)
    audit, audit_issues, audit_summary = run_quality_audit(
        canonical_companies=canonical_companies,
        verified_products=verified_products,
        product_mappings=product_mappings,
        company_totals=company_totals,
        lane_anchors=lane_anchors,
        product_estimates=allocation_scenarios,
        core_product_revenue=core_product_revenue,
        company_forecasts=company_forecasts,
        product_forecasts=product_forecasts,
        backtest_metrics=backtest_metrics,
        before_hashes=before_hashes,
        after_hashes=after_hashes,
        annual_total_anchors=official_annual_totals,
        direct_product_evidence=direct_product_evidence,
        annual_total_cross_source_validation=annual_total_cross_source_validation,
        official_lane_backfills=official_lane_backfills,
        quarterly_total_anchors=official_quarterly_totals,
    )

    frames = {
        "canonical_company_universe.csv": canonical_companies,
        "company_identity_resolution_audit.csv": identity_audit,
        "reported_revenue_lanes.csv": revenue_lanes,
        "verified_product_revenue_lane_mapping_pre_llm.csv": product_mappings_pre_llm,
        "verified_product_revenue_lane_mapping_classifier.csv": product_mappings_classifier,
        "verified_product_revenue_lane_mapping.csv": product_mappings,
        "llm_revenue_lane_verification_results.csv": verifier_results,
        "company_total_revenue_ttm_anchors.csv": company_totals,
        "company_total_revenue_rolling_ttm_history.csv": company_total_history,
        "quarterly_total_dedup_conflicts.csv": quarterly_conflicts,
        "official_annual_company_total_anchors.csv": official_annual_totals,
        "official_dimensional_revenue_facts.csv": official_dimensional_facts,
        "official_direct_product_revenue_evidence.csv": direct_product_evidence,
        "official_numeric_extraction_issues.csv": official_extraction_issues,
        "official_quarterly_company_total_anchors.csv": official_quarterly_totals,
        "official_quarterly_dimensional_revenue_facts.csv": official_quarterly_facts,
        "official_quarterly_direct_product_revenue_evidence.csv": quarterly_direct_product_evidence,
        "official_quarterly_numeric_extraction_issues.csv": official_quarterly_issues,
        "official_annual_total_cross_source_validation.csv": annual_total_cross_source_validation,
        "official_revenue_lane_backfills.csv": official_lane_backfills,
        "strict_revenue_lane_anchors.csv": lane_anchors,
        "product_revenue_estimates.csv": core_product_revenue,
        "product_revenue_allocation_scenarios.csv": allocation_scenarios,
        "company_revenue_forecasts.csv": company_forecasts,
        "product_revenue_forecasts.csv": product_forecasts,
        "product_revenue_forecast_scenarios.csv": product_forecast_scenarios,
        "forecast_backtest_metrics.csv": backtest_metrics,
        "forecast_eligibility.csv": forecast_eligibility,
        "human_exception_review_queue.csv": review_queue,
        "machine_research_queue.csv": machine_research_queue,
        "contract_audit.csv": audit,
        "contract_audit_issues.csv": audit_issues,
    }
    for filename, frame in frames.items():
        _write_frame(frame, output_dir / filename, parquet=filename in {"product_revenue_estimates.csv", "product_revenue_allocation_scenarios.csv", "product_revenue_forecasts.csv", "product_revenue_forecast_scenarios.csv"})

    # An additive, cached-only ledger: family/subset disclosures never overwrite
    # the stricter SKU display or become allocations to child products.
    specific_revenue_summary = build_specific_revenue_evidence(
        revenue_dir=output_dir, strict_path=paths["verified_products"], quarter_panel=paths["quarterly_total"]
    )
    if specific_revenue_summary["required_failures"]:
        raise ValueError("Specific product revenue evidence failed its required audit; see its validation_report.csv")

    baseline = _baseline_metrics(paths["baseline_estimates"])
    verified_estimates = allocation_scenarios[allocation_scenarios["row_type"].eq("verified_specific_product")]
    scenario_numeric = int(pd.to_numeric(verified_estimates["estimated_product_revenue_mid"], errors="coerce").notna().sum())
    core_numeric = int(pd.to_numeric(core_product_revenue["estimated_product_revenue_mid"], errors="coerce").notna().sum())
    post_llm_auto_count = int(product_mappings["automation_decision"].str.startswith("auto_accepted").sum())
    improvement = {
        "baseline": baseline,
        "v2_shadow": {
            "verified_specific_product_rows": len(verified_estimates),
            "numeric_verified_product_rows": core_numeric,
            "allocation_scenario_numeric_rows": scenario_numeric,
            "validation_fail_rows": int(allocation_scenarios["validation_status"].eq("fail").sum()),
            "company_lane_partitions_above_105pct_total": int(
                audit.loc[audit["check_name"].eq("coherent_lane_partition_below_company_total"), "observed"].iloc[0]
            ),
            "specific_product_truth_enforced": True,
            "unallocated_residual_enforced": True,
            "pre_llm_auto_mapped_products": pre_llm_auto_count,
            "post_llm_auto_mapped_products": post_llm_auto_count,
            "llm_net_auto_mapping_gain": post_llm_auto_count - pre_llm_auto_count,
        },
        "interpretation": (
            "The baseline contains broader family-level rows, so row counts are not directly comparable. "
            "v2 prioritizes verified named products, source traceability, non-overlap, and explicit residuals over artificial numeric coverage."
        ),
    }
    _write_json(improvement, output_dir / "improvement_comparison.json")
    _write_json(llm_summary, output_dir / "llm_revenue_lane_mapping_summary.json")
    _write_json(verifier_summary, output_dir / "llm_revenue_lane_verification_summary.json")
    _write_json(official_extraction_summary, output_dir / "official_numeric_extraction_summary.json")
    _write_json(official_quarterly_summary, output_dir / "official_quarterly_numeric_extraction_summary.json")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pipeline_version": "product_revenue_intelligence_v2_shadow",
        "scope": "eight completed technology subsectors; quarterly forecasts use the existing four-hardware-subsector panel",
        "canonical_company_count": int(canonical_companies["ticker"].nunique()),
        "verified_product_count": len(verified_products),
        "verified_product_company_count": int(verified_products["ticker"].nunique()),
        "pre_llm_auto_mapped_product_count": pre_llm_auto_count,
        "post_llm_auto_mapped_product_count": post_llm_auto_count,
        "llm_mapping": llm_summary,
        "llm_verification": verifier_summary,
        "company_total_ttm_anchor_count": len(company_totals),
        "official_numeric_extraction": official_extraction_summary,
        "official_quarterly_numeric_extraction": official_quarterly_summary,
        "official_annual_total_anchor_count": len(official_annual_totals),
        "official_dimensional_revenue_fact_count": len(official_dimensional_facts),
        "official_quarterly_total_anchor_count": len(official_quarterly_totals),
        "official_quarterly_dimensional_revenue_fact_count": len(official_quarterly_facts),
        "official_direct_product_revenue_count": len(direct_product_evidence),
        "official_revenue_lane_backfill_count": len(official_lane_backfills),
        "selected_strict_revenue_lane_count": int(lane_anchors["anchor_selected_for_allocation"].eq("yes").sum()),
        "numeric_verified_product_estimate_count": core_numeric,
        "allocation_scenario_numeric_count": scenario_numeric,
        "unallocated_residual_count": int(allocation_scenarios["row_type"].eq("unallocated_revenue_residual").sum()),
        "forecast_company_count": int(company_forecasts["ticker"].nunique()) if not company_forecasts.empty else 0,
        "company_forecast_row_count": len(company_forecasts),
        "product_forecast_row_count": len(product_forecasts),
        "product_forecast_scenario_row_count": len(product_forecast_scenarios),
        "human_exception_review_count": len(review_queue),
        "machine_research_queue_count": len(machine_research_queue),
        **audit_summary,
        "protected_input_hashes": after_hashes,
        "production_database_mutated": False,
        "specific_product_revenue_evidence": specific_revenue_summary,
    }
    _write_json(summary, output_dir / "run_summary.json")
    (output_dir / "README.md").write_text(_readme_text(summary), encoding="utf-8")
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the accuracy-first product revenue intelligence v2 shadow layer.")
    parser.add_argument(
        "--universe",
        default=str(PROJECT_ROOT / "technology/outputs/current_release_20260609/02_final_all_data_by_subsector/all_8_technology_subsectors_final_all_data_888_rows.csv"),
    )
    parser.add_argument(
        "--verified-products",
        default=str(PROJECT_ROOT / "technology/outputs/continuous_intelligence_v2_shadow/verified_specific_product_registry_llm_guarded.csv"),
    )
    parser.add_argument(
        "--coverage",
        default=str(PROJECT_ROOT / "technology/outputs/continuous_intelligence_v2_shadow/specific_product_coverage_by_company.csv"),
    )
    parser.add_argument(
        "--quarterly-total",
        default=str(PROJECT_ROOT / "technology/forecasting/technology_hardware_revenue_tables_for_teammates_20260521/tables/continuous_quarterly/technology_hardware_5y_quarterly_total_revenue_continuous.csv"),
    )
    parser.add_argument(
        "--baseline-estimates",
        default=str(PROJECT_ROOT / "product_revenue_pipeline/data/output/product_revenue_estimates.csv"),
    )
    parser.add_argument(
        "--external-market-data",
        default=str(PROJECT_ROOT / "product_revenue_pipeline/data/input/external_market_data.csv"),
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--allocation-coverage-policy", default=str(PROJECT_ROOT / "product_revenue_pipeline/data/input/allocation_scenario_coverage_policy.csv"), help="Explicit directional-scenario assumptions; catalog discovery cannot change these automatically.")
    parser.add_argument("--cache-only-llm", action="store_true", help="Reuse valid LLM caches; leave new judgments pending without network requests.")
    parser.add_argument("--skip-llm", action="store_true")
    parser.add_argument("--llm-limit", type=int, default=0)
    parser.add_argument("--llm-batch-size", type=int, default=8)
    parser.add_argument("--llm-workers", type=int, default=4)
    parser.add_argument("--forecast-horizon", type=int, default=4)
    parser.add_argument("--filing-root", default=str(DEFAULT_FILING_ROOT))
    parser.add_argument(
        "--processed-shadow-status",
        default=str(DEFAULT_PROCESSED_SHADOW_STATUS),
        help="Shadow-only registry of newly downloaded official filings used for incremental annual and quarterly extraction.",
    )
    parser.add_argument(
        "--official-extraction-ticker-limit",
        type=int,
        default=0,
        help="Debug limit for cached annual Inline XBRL extraction; zero processes the full canonical universe.",
    )
    return parser


def main() -> None:
    summary = run_pipeline(build_parser().parse_args())
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
