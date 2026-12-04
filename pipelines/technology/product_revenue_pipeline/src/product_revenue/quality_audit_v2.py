from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_hashes(paths: list[Path]) -> dict[str, str]:
    return {str(path): sha256_file(path) for path in paths if path.exists()}


def _check(rows: list[dict[str, Any]], name: str, kind: str, passed: bool, observed: Any, expected: str, note: str) -> None:
    rows.append(
        {
            "check_name": name,
            "check_type": kind,
            "status": "pass" if passed else "fail" if kind == "required" else "gap",
            "observed": observed,
            "expected": expected,
            "note": note,
        }
    )


def run_quality_audit(
    *,
    canonical_companies: pd.DataFrame,
    verified_products: pd.DataFrame,
    product_mappings: pd.DataFrame,
    company_totals: pd.DataFrame,
    lane_anchors: pd.DataFrame,
    product_estimates: pd.DataFrame,
    core_product_revenue: pd.DataFrame,
    company_forecasts: pd.DataFrame,
    product_forecasts: pd.DataFrame,
    backtest_metrics: pd.DataFrame,
    before_hashes: dict[str, str],
    after_hashes: dict[str, str],
    annual_total_anchors: pd.DataFrame | None = None,
    direct_product_evidence: pd.DataFrame | None = None,
    annual_total_cross_source_validation: pd.DataFrame | None = None,
    official_lane_backfills: pd.DataFrame | None = None,
    quarterly_total_anchors: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []

    duplicate_companies = int(canonical_companies.duplicated("ticker").sum())
    _check(checks, "canonical_company_ticker_unique", "required", duplicate_companies == 0, duplicate_companies, "0", "One company identity per ticker.")
    duplicate_products = int(verified_products.duplicated("verified_product_id").sum())
    _check(checks, "verified_product_id_unique", "required", duplicate_products == 0, duplicate_products, "0", "Official product truth IDs must remain unique.")
    _check(
        checks,
        "verified_product_row_preservation",
        "required",
        len(product_mappings) == len(verified_products),
        len(product_mappings),
        str(len(verified_products)),
        "Every verified product must survive the mapping stage.",
    )
    single_pass_accepts = int(product_mappings.get("automation_decision", pd.Series(dtype=str)).eq("auto_accepted_llm_guarded").sum())
    _check(
        checks,
        "llm_single_pass_cannot_reach_numeric_layer",
        "required",
        single_pass_accepts == 0,
        single_pass_accepts,
        "0",
        "A new LLM mapping must pass both classifier and independent verifier before numeric use.",
    )
    llm_auto = product_mappings[
        product_mappings.get("automation_decision", pd.Series(dtype=str)).eq("auto_accepted_llm_dual_pass_guarded")
    ]
    if not llm_auto.empty:
        llm_lane_source_confidence = llm_auto.get(
            "lane_source_confidence", pd.Series("", index=llm_auto.index)
        )
        llm_lane_extraction_method = llm_auto.get(
            "lane_extraction_method", pd.Series("", index=llm_auto.index)
        )
        unverified_lane_source = llm_auto[
            llm_lane_source_confidence.astype(str).str.lower().isin(["", "low"])
            | llm_lane_extraction_method.astype(str).str.contains("heuristic|fallback", case=False, na=False)
        ]
    else:
        unverified_lane_source = pd.DataFrame()
    _check(
        checks,
        "llm_auto_mapping_requires_source_verified_revenue_lane",
        "required",
        unverified_lane_source.empty,
        len(unverified_lane_source),
        "0",
        "A dual-pass LLM agreement cannot promote a heuristic, fallback, or low-confidence revenue lane.",
    )
    if {"llm_lane_rank", "llm_lane_confidence", "llm_verifier_decision", "llm_verifier_confidence"}.issubset(product_mappings.columns):
        known = product_mappings[product_mappings.get("mapping_method", "").eq("official_existing_revenue_source")].copy()
        classifier_conf = pd.to_numeric(known["llm_lane_confidence"], errors="coerce")
        verifier_conf = pd.to_numeric(known["llm_verifier_confidence"], errors="coerce")
        guarded = known[
            classifier_conf.ge(0.85)
            & known.get("llm_lane_evidence_supported", "").eq("yes")
            & known["llm_verifier_decision"].eq("confirm")
            & verifier_conf.ge(0.85)
            & known.get("llm_verifier_evidence_supported", "").eq("yes")
        ].copy()
        agreement = pd.to_numeric(guarded.get("llm_lane_rank"), errors="coerce").eq(
            pd.to_numeric(guarded.get("mapped_revenue_lane_rank"), errors="coerce")
        )
        guarded_precision = float(agreement.mean()) if len(guarded) else 0.0
        _check(
            checks,
            "llm_dual_pass_guarded_holdout_precision",
            "required",
            len(guarded) >= 5 and guarded_precision >= 0.95,
            f"{int(agreement.sum())}/{len(guarded)}={guarded_precision:.4f}",
            ">=5 guarded holdouts and >=0.95 precision",
            "Only high-confidence mappings that pass both LLM stages are evaluated against known official mappings.",
        )
    duplicate_estimates = int(product_estimates.duplicated("estimate_id").sum()) if not product_estimates.empty else 0
    _check(checks, "estimate_id_unique", "required", duplicate_estimates == 0, duplicate_estimates, "0", "Estimate identifiers must be unique.")
    core_mid = pd.to_numeric(core_product_revenue.get("estimated_product_revenue_mid"), errors="coerce")
    unsafe_core_numeric = core_product_revenue[
        core_mid.notna() & ~core_product_revenue.get("safe_for_core_product_revenue_display", "").eq("yes")
    ]
    core_method_fail = core_product_revenue[
        core_mid.notna()
        & ~core_product_revenue.get("method", "").isin(
            ["direct_reported_product_revenue", "market_share_x_market_size", "unit_x_asp"]
        )
    ]
    _check(checks, "core_display_blocks_directional_allocation_numbers", "required", unsafe_core_numeric.empty, len(unsafe_core_numeric), "0", "Directional segment-allocation scenarios cannot appear as core product revenue.")
    _check(checks, "core_numeric_methods_are_source_qualified", "required", core_method_fail.empty, len(core_method_fail), "0", "Core numeric product revenue is limited to direct, market-size/share, or units-times-ASP methods.")

    annual_total_anchors = annual_total_anchors if annual_total_anchors is not None else pd.DataFrame()
    annual_duplicate_count = int(annual_total_anchors.duplicated(["ticker", "period_end"]).sum()) if not annual_total_anchors.empty else 0
    annual_total_values = pd.to_numeric(annual_total_anchors.get("total_revenue"), errors="coerce") if not annual_total_anchors.empty else pd.Series(dtype=float)
    annual_total_invalid = int((annual_total_values.isna() | annual_total_values.le(0)).sum()) if len(annual_total_values) else 0
    if not annual_total_anchors.empty and {"duration_days", "period_normalization_status"}.issubset(annual_total_anchors.columns):
        annual_duration = pd.to_numeric(annual_total_anchors["duration_days"], errors="coerce")
        expected_standard = annual_duration.between(330, 400)
        labeled_standard = annual_total_anchors["period_normalization_status"].eq("standard_annual_330_400_days")
        annual_period_label_invalid = expected_standard.ne(labeled_standard) | ~annual_duration.between(250, 450)
    else:
        annual_period_label_invalid = pd.Series(dtype=bool)
    _check(checks, "official_annual_total_ticker_period_unique", "required", annual_duplicate_count == 0, annual_duplicate_count, "0", "One official annual company-total anchor per ticker and period.")
    _check(checks, "official_annual_total_values_positive", "required", annual_total_invalid == 0, annual_total_invalid, "0", "Official annual totals must be positive USD facts.")
    _check(checks, "official_annual_period_normalization_labeled", "required", not bool(annual_period_label_invalid.any()), int(annual_period_label_invalid.sum()), "0", "Nonstandard annual durations stay visible and cannot silently enter 12-month anchors.")
    quarterly_total_anchors = quarterly_total_anchors if quarterly_total_anchors is not None else pd.DataFrame()
    quarterly_duplicate_count = int(quarterly_total_anchors.duplicated(["ticker", "period_end"]).sum()) if not quarterly_total_anchors.empty else 0
    if not quarterly_total_anchors.empty:
        quarterly_values = pd.to_numeric(quarterly_total_anchors["total_revenue"], errors="coerce")
        quarterly_duration = pd.to_numeric(quarterly_total_anchors["duration_days"], errors="coerce")
        quarterly_source_valid = quarterly_total_anchors["source_url"].fillna("").astype(str).str.startswith("https://www.sec.gov/Archives/")
        quarterly_invalid = quarterly_values.isna() | quarterly_values.le(0) | ~quarterly_duration.between(60, 130) | ~quarterly_source_valid
    else:
        quarterly_invalid = pd.Series(dtype=bool)
    _check(checks, "official_quarterly_total_ticker_period_unique", "required", quarterly_duplicate_count == 0, quarterly_duplicate_count, "0", "At most one latest official quarter fact per ticker and period.")
    _check(checks, "official_quarterly_totals_are_period_and_source_valid", "required", not bool(quarterly_invalid.any()), int(quarterly_invalid.sum()), "0", "Quarterly totals must be positive 60-130 day USD facts from an official SEC filing.")
    annual_total_cross_source_validation = (
        annual_total_cross_source_validation
        if annual_total_cross_source_validation is not None
        else pd.DataFrame()
    )
    if not annual_total_cross_source_validation.empty:
        cross_diff = pd.to_numeric(annual_total_cross_source_validation["relative_difference"], errors="coerce")
        unlabeled_conflicts = annual_total_cross_source_validation[
            cross_diff.gt(0.02)
            & ~annual_total_cross_source_validation["validation_status"].astype(str).str.startswith("conflict_")
        ]
    else:
        unlabeled_conflicts = pd.DataFrame()
    _check(checks, "annual_total_cross_source_conflicts_labeled", "required", unlabeled_conflicts.empty, len(unlabeled_conflicts), "0", "Material annual-versus-quarterly differences must remain visible with a remediation status.")
    official_lane_backfills = official_lane_backfills if official_lane_backfills is not None else pd.DataFrame()
    if not official_lane_backfills.empty:
        lane_score = pd.to_numeric(official_lane_backfills["lane_match_score"], errors="coerce")
        lane_amount = pd.to_numeric(official_lane_backfills["revenue_amount"], errors="coerce")
        lane_total = pd.to_numeric(official_lane_backfills["company_total_revenue"], errors="coerce")
        lane_invalid = (
            lane_score.lt(0.88)
            | lane_amount.isna()
            | lane_amount.le(0)
            | lane_total.isna()
            | lane_amount.gt(lane_total * 1.02)
            | ~official_lane_backfills["partition_reconciliation_status"].isin(
                ["high_reconciles_98_102pct", "usable_reconciles_90_110pct"]
            )
            | ~official_lane_backfills["source_url"].fillna("").astype(str).str.startswith("https://www.sec.gov/Archives/")
        )
    else:
        lane_invalid = pd.Series(dtype=bool)
    _check(checks, "official_revenue_lane_backfills_pass_strict_match_and_reconciliation", "required", not bool(lane_invalid.any()), int(lane_invalid.sum()), "0", "Official lane backfills require >=0.88 name match, a reconciled XBRL partition, and an SEC source URL.")

    direct_product_evidence = direct_product_evidence if direct_product_evidence is not None else pd.DataFrame()
    direct_duplicate_count = int(direct_product_evidence.duplicated("verified_product_id").sum()) if not direct_product_evidence.empty else 0
    if not direct_product_evidence.empty:
        direct_amount = pd.to_numeric(direct_product_evidence["direct_product_revenue"], errors="coerce")
        direct_total = pd.to_numeric(direct_product_evidence["company_total_revenue"], errors="coerce")
        direct_score = pd.to_numeric(direct_product_evidence["direct_product_match_score"], errors="coerce")
        direct_invalid = (
            direct_amount.isna()
            | direct_amount.le(0)
            | direct_total.isna()
            | direct_amount.gt(direct_total * 1.02)
            | direct_score.lt(0.92)
            | ~direct_product_evidence["partition_reconciliation_status"].isin(
                ["high_reconciles_98_102pct", "usable_reconciles_90_110pct"]
            )
        )
        direct_source_invalid = ~direct_product_evidence["numeric_source_url"].fillna("").astype(str).str.startswith("https://www.sec.gov/Archives/")
    else:
        direct_invalid = pd.Series(dtype=bool)
        direct_source_invalid = pd.Series(dtype=bool)
    _check(checks, "direct_product_evidence_id_unique", "required", direct_duplicate_count == 0, direct_duplicate_count, "0", "One official direct-revenue fact per verified product.")
    _check(checks, "direct_product_evidence_value_and_match_valid", "required", not bool(direct_invalid.any()), int(direct_invalid.sum()), "0", "Direct product revenue must be positive, below company total, name-matched at >=0.92, and part of a 90%-110% reconciled disclosure partition.")
    _check(checks, "direct_product_evidence_uses_official_sec_url", "required", not bool(direct_source_invalid.any()), int(direct_source_invalid.sum()), "0", "Direct product revenue must trace to an official SEC filing.")

    estimate_numeric = pd.to_numeric(product_estimates.get("estimated_product_revenue_mid"), errors="coerce")
    numeric_rows = product_estimates[estimate_numeric.notna()].copy()
    missing_numeric_source = numeric_rows[
        ~numeric_rows.get("numeric_source_url", "").fillna("").astype(str).str.startswith("https://")
    ]
    _check(
        checks,
        "numeric_estimates_have_source_url",
        "required",
        missing_numeric_source.empty,
        len(missing_numeric_source),
        "0",
        "A numeric product estimate must trace to an official numeric source URL.",
    )
    for row in missing_numeric_source.to_dict("records"):
        issues.append({"issue_type": "numeric_estimate_missing_source_url", **row})

    textual = product_estimates[product_estimates.get("method", "").astype(str).str.contains("text", case=False, na=False)]
    textual_numeric = pd.to_numeric(textual.get("estimated_product_revenue_mid"), errors="coerce").notna().sum()
    _check(checks, "text_only_never_creates_numeric_revenue", "required", textual_numeric == 0, int(textual_numeric), "0", "Text may map taxonomy but cannot create money.")

    low = pd.to_numeric(product_estimates.get("estimated_product_revenue_low"), errors="coerce")
    mid = pd.to_numeric(product_estimates.get("estimated_product_revenue_mid"), errors="coerce")
    high = pd.to_numeric(product_estimates.get("estimated_product_revenue_high"), errors="coerce")
    ordered = ~(low.notna() & mid.notna() & high.notna() & ((low > mid) | (mid > high)))
    negative = pd.concat([low, mid, high], axis=1).lt(0).any(axis=1)
    _check(checks, "estimate_intervals_ordered", "required", bool(ordered.all()), int((~ordered).sum()), "0", "Require low <= mid <= high.")
    _check(checks, "estimate_values_nonnegative", "required", not bool(negative.any()), int(negative.sum()), "0", "Revenue cannot be negative.")

    selected = lane_anchors[lane_anchors.get("anchor_selected_for_allocation", "").eq("yes")].copy()
    reconciliation_failures = 0
    for anchor in selected.to_dict("records"):
        ticker = str(anchor.get("ticker", ""))
        rank = int(anchor.get("lane_rank", 0))
        amount = float(anchor.get("lane_revenue_amount"))
        matching = product_estimates[
            product_estimates["ticker"].eq(ticker)
            & pd.to_numeric(product_estimates["mapped_revenue_lane_rank"], errors="coerce").eq(rank)
            & product_estimates.get("reconciliation_scope", "").eq("selected_revenue_lane")
        ]
        estimate_sum = float(pd.to_numeric(matching["estimated_product_revenue_mid"], errors="coerce").fillna(0.0).sum())
        relative_gap = abs(estimate_sum - amount) / amount if amount else 0.0
        if relative_gap > 1e-8:
            reconciliation_failures += 1
            issues.append(
                {
                    "issue_type": "lane_mid_case_reconciliation_failure",
                    "ticker": ticker,
                    "mapped_revenue_lane_rank": rank,
                    "mapped_revenue_lane_name": anchor.get("lane_name", ""),
                    "reported_lane_revenue": amount,
                    "estimated_lane_sum": estimate_sum,
                    "relative_gap": relative_gap,
                }
            )
    _check(checks, "selected_lane_mid_case_reconciles", "required", reconciliation_failures == 0, reconciliation_failures, "0", "Product estimates plus residual must exactly reconcile to each selected lane.")

    company_cap_failures = 0
    if not selected.empty:
        selected["_amount"] = pd.to_numeric(selected["lane_revenue_amount"], errors="coerce")
        selected["_total"] = pd.to_numeric(selected["company_total_revenue"], errors="coerce")
        for ticker, group in selected.groupby("ticker"):
            total = group["_total"].dropna()
            if not total.empty and group["_amount"].sum() > float(total.iloc[0]) * 1.05:
                company_cap_failures += 1
    _check(checks, "coherent_lane_partition_below_company_total", "required", company_cap_failures == 0, company_cap_failures, "0", "Selected overlapping lanes cannot exceed company revenue by more than 5%.")
    selected_with_total = selected[pd.to_numeric(selected.get("company_total_revenue"), errors="coerce").notna()].copy()
    if not selected_with_total.empty:
        selected_with_total["_anchor_period_end"] = pd.to_datetime(selected_with_total["period_end"], errors="coerce")
        selected_with_total["_filing_date"] = pd.to_datetime(selected_with_total["annual_filing_date"], errors="coerce")
        period_gap = (selected_with_total["_filing_date"] - selected_with_total["_anchor_period_end"]).dt.days
        period_mismatch = period_gap.lt(0) | period_gap.gt(180) | period_gap.isna()
    else:
        period_mismatch = pd.Series(dtype=bool)
    _check(
        checks,
        "revenue_lane_total_period_aligned_to_filing",
        "required",
        not bool(period_mismatch.any()),
        int(period_mismatch.sum()),
        "0",
        "Revenue-lane amounts must reconcile to an annual or four-quarter total ending before and near the source filing date.",
    )

    if not company_forecasts.empty:
        forecast_end = pd.to_datetime(company_forecasts["forecast_period_end"], errors="coerce")
        training_end = pd.to_datetime(company_forecasts["training_period_end"], errors="coerce")
        leakage = ~(forecast_end > training_end)
        forecast_low = pd.to_numeric(company_forecasts["forecast_revenue_low"], errors="coerce")
        forecast_mid = pd.to_numeric(company_forecasts["forecast_revenue_mid"], errors="coerce")
        forecast_high = pd.to_numeric(company_forecasts["forecast_revenue_high"], errors="coerce")
        forecast_interval_fail = (forecast_low > forecast_mid) | (forecast_mid > forecast_high) | forecast_low.lt(0)
    else:
        leakage = pd.Series(dtype=bool)
        forecast_interval_fail = pd.Series(dtype=bool)
    _check(checks, "forecast_has_no_temporal_leakage", "required", not bool(leakage.any()), int(leakage.sum()), "0", "Forecast dates must be after the training cutoff.")
    _check(checks, "forecast_intervals_ordered", "required", not bool(forecast_interval_fail.any()), int(forecast_interval_fail.sum()), "0", "Forecast low/mid/high must be valid and nonnegative.")

    forecast_company_count = company_forecasts["ticker"].nunique() if not company_forecasts.empty else 0
    forecast_tickers = set(company_forecasts["ticker"].astype(str)) if not company_forecasts.empty else set()
    eligible_metrics = backtest_metrics[backtest_metrics.get("ticker", pd.Series(dtype=str)).astype(str).isin(forecast_tickers)] if not backtest_metrics.empty else backtest_metrics
    selected_model_counts = eligible_metrics.get("selected_model", pd.Series(dtype=str)).eq("yes").sum() if not eligible_metrics.empty else 0
    _check(checks, "one_backtested_model_per_forecast_company", "required", int(selected_model_counts) == int(forecast_company_count), int(selected_model_counts), str(forecast_company_count), "Each forecast company must select exactly one model via rolling-origin backtesting.")

    changed = [path for path, digest in before_hashes.items() if after_hashes.get(path) != digest]
    _check(checks, "protected_legacy_outputs_unchanged", "required", not changed, len(changed), "0", "The v2 shadow run must not mutate stable legacy outputs.")
    for path in changed:
        issues.append({"issue_type": "protected_legacy_output_changed", "path": path})

    official_mapping_rate = product_mappings.get("automation_decision", pd.Series(dtype=str)).str.startswith("auto_accepted").mean() if len(product_mappings) else 0.0
    numeric_product_rate = pd.to_numeric(
        product_estimates[product_estimates.get("row_type", "").eq("verified_specific_product")].get("estimated_product_revenue_mid"),
        errors="coerce",
    ).notna().mean() if not product_estimates.empty else 0.0
    source_url_rate = numeric_rows.get("numeric_source_url", pd.Series(dtype=str)).fillna("").astype(str).str.startswith("https://").mean() if len(numeric_rows) else 0.0
    _check(checks, "auto_accepted_product_lane_mapping_rate", "target", official_mapping_rate >= 0.75, round(float(official_mapping_rate), 4), ">=0.75", "A target gap is allowed and does not invalidate truthful rows.")
    _check(checks, "verified_product_numeric_estimate_rate", "target", numeric_product_rate >= 0.60, round(float(numeric_product_rate), 4), ">=0.60", "Coverage depends on official numeric anchors and catalog completeness.")
    annual_total_coverage = annual_total_anchors["ticker"].nunique() / canonical_companies["ticker"].nunique() if len(canonical_companies) else 0.0
    _check(checks, "official_annual_total_company_coverage", "target", annual_total_coverage >= 0.85, round(float(annual_total_coverage), 4), ">=0.85", "Coverage is limited to cached SEC filers with a USD no-dimension annual revenue fact.")
    _check(checks, "numeric_source_url_coverage_rate", "target", source_url_rate >= 0.90, round(float(source_url_rate), 4), ">=0.90", "All numeric output should be traceable; required check already guards row-level misses.")
    selected_forecast_metrics = eligible_metrics[eligible_metrics.get("selected_model", pd.Series(dtype=str)).eq("yes")] if not eligible_metrics.empty else eligible_metrics
    median_wape = pd.to_numeric(selected_forecast_metrics.get("wape"), errors="coerce").median() if not selected_forecast_metrics.empty else np.nan
    p90_wape = pd.to_numeric(selected_forecast_metrics.get("wape"), errors="coerce").quantile(0.90) if not selected_forecast_metrics.empty else np.nan
    interval_coverage = pd.to_numeric(selected_forecast_metrics.get("empirical_interval_coverage"), errors="coerce").mean() if not selected_forecast_metrics.empty else np.nan
    _check(checks, "forecast_selected_model_median_wape", "target", pd.notna(median_wape) and median_wape <= 0.25, round(float(median_wape), 4) if pd.notna(median_wape) else "", "<=0.25", "Only rolling-origin-selected models that pass the 50% company-level guard produce forecasts.")
    _check(checks, "forecast_selected_model_p90_wape", "target", pd.notna(p90_wape) and p90_wape <= 0.50, round(float(p90_wape), 4) if pd.notna(p90_wape) else "", "<=0.50", "The p90 target measures forecast quality across eligible companies.")
    _check(checks, "forecast_backtest_interval_coverage", "target", pd.notna(interval_coverage) and interval_coverage >= 0.80, round(float(interval_coverage), 4) if pd.notna(interval_coverage) else "", ">=0.80", "Coverage uses rolling-origin residuals and is not an in-sample fitted-value metric.")

    audit = pd.DataFrame(checks)
    required_failures = int(((audit["check_type"] == "required") & (audit["status"] == "fail")).sum())
    target_gaps = int(((audit["check_type"] == "target") & (audit["status"] == "gap")).sum())
    summary = {
        "required_checks": int((audit["check_type"] == "required").sum()),
        "required_failures": required_failures,
        "target_checks": int((audit["check_type"] == "target").sum()),
        "target_gaps": target_gaps,
        "contract_status": "pass" if required_failures == 0 else "fail",
        "important_interpretation": "Required failures must be zero. Target gaps remain explicit coverage opportunities and are not relabeled as accurate data.",
    }
    return audit, pd.DataFrame(issues), summary


def build_exception_review_queue(
    product_mappings: pd.DataFrame,
    lane_anchors: pd.DataFrame,
    identity_audit: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    selected_anchor_keys = {
        (str(row.get("ticker", "")), int(row.get("lane_rank", 0)))
        for row in lane_anchors.to_dict("records")
        if row.get("anchor_selected_for_allocation") == "yes"
    }
    mapping_issues = product_mappings[
        product_mappings.get("human_review_required", "").eq("yes")
        & pd.to_numeric(product_mappings.get("review_priority_score"), errors="coerce").ge(0.65)
    ].copy()
    mapping_issues["_selected_numeric_anchor"] = [
        (str(ticker), int(float(rank))) in selected_anchor_keys if str(rank) else False
        for ticker, rank in zip(mapping_issues["ticker"], mapping_issues["mapped_revenue_lane_rank"])
    ]
    mapping_issues = mapping_issues[mapping_issues["_selected_numeric_anchor"]].sort_values(
        "review_priority_score", ascending=False
    )
    for row in mapping_issues.to_dict("records"):
        rows.append(
            {
                "review_type": "high_materiality_product_lane_mapping",
                "review_priority_score": row.get("review_priority_score", ""),
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "subsector_code": row.get("canonical_subsector_code", ""),
                "verified_product_id": row.get("verified_product_id", ""),
                "product_name": row.get("product_name", ""),
                "candidate_revenue_lane": row.get("mapped_revenue_lane_name", ""),
                "mapping_score": row.get("mapping_score", ""),
                "numeric_value": "",
                "source_url": row.get("product_source_url", ""),
                "review_question": "Does the verified product primarily belong to the proposed reported revenue lane?",
                "suggested_action": "Choose one supplied lane or mark no reliable mapping; do not enter revenue unless supported by a numeric source.",
            }
        )
    identity_issues = identity_audit[identity_audit.get("identity_review_status", "").eq("review_multiple_primary_rows")]
    for row in identity_issues.to_dict("records"):
        rows.append(
            {
                "review_type": "company_identity_primary_scope_conflict",
                "review_priority_score": 1.0,
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "subsector_code": row.get("selected_subsector_code", ""),
                "verified_product_id": "",
                "product_name": "",
                "candidate_revenue_lane": "",
                "mapping_score": "",
                "numeric_value": "",
                "source_url": "",
                "review_question": "Which primary ICB subsector should own this ticker?",
                "suggested_action": "Select one primary subsector; preserve other product relationships as cross-subsector mappings.",
            }
        )
    return pd.DataFrame(rows).sort_values(["review_priority_score", "ticker"], ascending=[False, True], kind="stable") if rows else pd.DataFrame()


def build_machine_research_queue(
    product_mappings: pd.DataFrame,
    lane_anchors: pd.DataFrame,
    human_review_queue: pd.DataFrame,
) -> pd.DataFrame:
    human_product_ids = set(human_review_queue.get("verified_product_id", pd.Series(dtype=str)).astype(str))
    rows: list[dict[str, Any]] = []
    mapping_backlog = product_mappings[
        product_mappings.get("human_review_required", "").eq("yes")
        & ~product_mappings["verified_product_id"].astype(str).isin(human_product_ids)
    ]
    for row in mapping_backlog.to_dict("records"):
        rows.append(
            {
                "machine_task_type": "recheck_product_lane_after_new_filing_or_product_evidence",
                "priority_score": row.get("review_priority_score", ""),
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "subsector_code": row.get("canonical_subsector_code", ""),
                "verified_product_id": row.get("verified_product_id", ""),
                "product_name": row.get("product_name", ""),
                "revenue_lane_name": row.get("mapped_revenue_lane_name", ""),
                "current_status": "not_numeric_eligible",
                "next_machine_action": "Refresh official filing/product evidence, rerun closed-set classifier and independent verifier.",
                "human_escalation_rule": "Escalate only if the mapping affects a selected numeric lane and priority_score becomes >=0.65.",
            }
        )
    anchor_backlog = lane_anchors[
        lane_anchors.get("anchor_selection_reason", "").isin(
            ["no_coherent_non_overlapping_partition", "no_strict_numeric_lane_anchor"]
        )
    ]
    for row in anchor_backlog.to_dict("records"):
        rows.append(
            {
                "machine_task_type": "numeric_anchor_source_backfill_or_table_hierarchy_recheck",
                "priority_score": 0.90 if row.get("lane_rank") == 1 else 0.65,
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "subsector_code": row.get("canonical_subsector_code", ""),
                "verified_product_id": "",
                "product_name": "",
                "revenue_lane_name": row.get("lane_name", ""),
                "current_status": row.get("anchor_selection_reason", ""),
                "next_machine_action": "Search SEC/IR numeric tables, classify disclosure hierarchy, and rerun total reconciliation.",
                "human_escalation_rule": "Escalate only after official-source search is exhausted and the lane is material to mapped verified products.",
            }
        )
    return pd.DataFrame(rows).sort_values(["priority_score", "ticker"], ascending=[False, True], kind="stable") if rows else pd.DataFrame()
